"""Results-blind, fixed-roster pilot. Never fits an age model or freezes rules."""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import logging
from pathlib import Path
import sys
import time

import mne
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from eeg_sleep.staging import annotations_to_epochs, lights_off_seconds, choose_window, SLEEP, TARGET
from eeg_sleep.qc import get_epoch_data, add_qc_scores
from eeg_sleep.spectral import spectrum_features, epoch_psd
from eeg_sleep.aggregate import summarize_epochs


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def save_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, default=str, allow_nan=False) + '\n')


def safe_paths(row, root):
    paths = [(root / str(row[c])).resolve() for c in ['psg_relpath', 'hyp_relpath']]
    if any(not p.is_relative_to(root) for p in paths):
        raise ValueError('Raw path escapes data root')
    return paths


def plot_night(stages, epochs, diag, record, folder):
    levels = {'W':0, 'REM':1, 'S1':2, 'N2':3, 'S3':4, 'S4':5, 'MOVEMENT':6, 'UNKNOWN':7}
    fig, axes = plt.subplots(3, 1, figsize=(13, 8), constrained_layout=True)
    axes[0].step(stages.onset / 3600, stages.stage.map(levels), where='post', lw=.8)
    axes[0].set_yticks(list(levels.values()), list(levels)); axes[0].invert_yaxis()
    axes[0].axvspan(diag['main_start_s']/3600, diag['main_end_s']/3600, color='green', alpha=.15)
    for x in [diag['lights_off_seconds'], diag['candidate_end_s']]:
        axes[0].axvline(x/3600, color='red', ls='--')
    axes[0].set(title=f'{record}: full hypnogram; red=12 h candidate; green=main window', xlabel='Hours from PSG start')
    for channel, group in epochs.groupby('channel'):
        target = group[group.stage.isin(TARGET)]
        axes[1].plot(target.onset/3600, target.log_swa, '.', ms=2, label=channel)
        reject = target[~target.qc_pass]
        axes[1].plot(reject.onset/3600, reject.log_swa, 'rx', ms=4)
        axes[2].hist(target.qc_score.dropna(), bins=60, alpha=.45, label=channel)
    axes[1].set(xlabel='Hours from PSG start', ylabel='log10 SWA (uV^2)'); axes[1].legend()
    axes[2].set(xlabel='Upper raw-MAD score of log10 peak-to-peak', ylabel='Target epochs')
    for k in [4,6,8]: axes[2].axvline(k, ls='--', color='black', lw=.6)
    axes[2].legend(); fig.savefig(folder / 'overview.png', dpi=130); plt.close(fig)


def make_review(raw, epochs, record, folder, seed, n_accepted):
    """All k=6 target rejects plus 20 accepted per channel; deterministic pages."""
    chosen = []
    for channel, group in epochs[epochs.stage.isin(TARGET)].groupby('channel', sort=True):
        rejected = group.loc[~group.qc_pass].copy(); rejected['selection_reason'] = 'all_rejected_target'
        accepted = group.loc[group.qc_pass]
        derived_seed = seed + int(hashlib.sha256((record+channel).encode()).hexdigest()[:8],16)
        rng = np.random.default_rng(derived_seed)
        indices = rng.choice(accepted.index.to_numpy(), size=min(n_accepted,len(accepted)), replace=False)
        sampled = accepted.loc[sorted(indices)].copy(); sampled['selection_reason'] = 'fixed_random_accepted'
        chosen.extend([rejected, sampled])
    review = pd.concat(chosen).sort_values(['selection_reason','channel','onset']).reset_index(drop=True)
    review['review_status'] = 'PENDING_USER_REVIEW'
    review['reviewer'] = ''; review['review_comment'] = ''
    review['page'] = [f'review_{i//8+1:03d}.png' for i in range(len(review))]
    review['row_in_page'] = [i%8+1 for i in range(len(review))]
    for page, group in review.groupby('page', sort=True):
        fig, axes = plt.subplots(len(group), 2, figsize=(16, 2.0*len(group)), squeeze=False, constrained_layout=True)
        for (_, row), ax in zip(group.iterrows(), axes):
            volts = get_epoch_data(raw, row.channel, row.onset)
            ax[0].plot(np.arange(3000)/100, volts*1e6, lw=.45)
            ax[0].set(xlim=(0,30), ylabel='uV')
            score = f'{row.qc_score:.2f}' if np.isfinite(row.qc_score) else 'NA'
            ax[0].set_title(f'{record} {row.channel} onset={row.onset:.0f}s {row.stage} | {row.qc_reason} score={score}',fontsize=8)
            if row.hard_pass:
                f,p=epoch_psd(volts); ax[1].semilogy(f, np.maximum(p,1e-12),lw=.8)
            ax[1].axvspan(.75,4.5,color='orange',alpha=.25)
            ax[1].set(xlim=(0,40), xlabel='Hz', ylabel='uV^2/Hz')
            ax[1].set_title(row.selection_reason,fontsize=8)
        axes[-1,0].set_xlabel('Seconds within epoch')
        fig.savefig(folder/page,dpi=110); plt.close(fig)
    review.to_csv(folder/'review.csv',index=False)
    return review


def process(row, root, cfg, out):
    key = row.record_key
    folder = out / key; folder.mkdir()
    paths = safe_paths(row,root)
    started = time.perf_counter()
    input_hashes = {p.name:sha(p) for p in paths}
    raw = mne.io.read_raw_edf(paths[0], include=cfg['channels'], preload=True, verbose='ERROR')
    try:
        if raw.info['sfreq'] != 100 or set(raw.ch_names) != set(cfg['channels']) or raw.first_samp != 0:
            raise ValueError('Unexpected sample rate, channels or time origin')
        # EDF stores local wall-clock time without a timezone. Compare raw file
        # clock fields directly, not a local-time conversion of MNE UTC wrappers.
        with paths[0].open('rb') as stream: header=stream.read(256)
        with paths[1].open('rb') as stream: hyp_header=stream.read(256)
        psg_clock=header[168:184].decode('ascii'); hyp_clock=hyp_header[168:184].decode('ascii')
        if psg_clock != hyp_clock:
            raise ValueError('PSG/hypnogram EDF header start mismatch')
        ann=mne.read_annotations(paths[1])
        duration=raw.n_times/100
        stages=annotations_to_epochs(ann,recording_duration=duration)
        stages.to_csv(folder/'stages.csv',index=False)
        off=lights_off_seconds(row.lights_off_time,raw.info['meas_date'])
        main,diag=choose_window(stages,off,duration,cfg['window_hours'])
        diag.update(record_key=key, psg_hyp_header_clock_match=True, psg_start_clock=psg_clock,
                    recording_duration_s=duration, annotation_orig_time=str(ann.orig_time),
                    time_alignment='relative annotations, matching EDF header clocks',
                    original_units=raw._orig_units, highpass_hz=float(raw.info['highpass']), lowpass_hz=float(raw.info['lowpass']))
        # Retain nonprimary window diagnostics without fitting any outcome model.
        window_comparison=[]
        for hours in [10,12,14]:
            try:
                candidate,wd=choose_window(stages,off,duration,hours)
                window_comparison.append(dict(hours=hours, sleep_minutes=candidate.stage.isin(SLEEP).sum()/2,
                                               target_minutes=candidate.stage.isin(TARGET).sum()/2,**wd))
            except ValueError as exc:
                window_comparison.append(dict(hours=hours,error=str(exc)))
        save_json(folder/'window_diagnostics.json',dict(primary=diag,candidates=window_comparison))
        rows=[]
        for index,stage in main.iterrows():
            for channel in cfg['channels']:
                volts=get_epoch_data(raw,channel,stage.onset)
                rows.append(dict(record_key=key,subject_id=row.subject_id,night=int(row.night),
                                 epoch_index=index,onset=stage.onset,stage=stage.stage,original_label=stage.original_label,
                                 channel=channel,n_samples=len(volts),**spectrum_features(volts)))
        epochs=add_qc_scores(pd.DataFrame(rows),cfg['qc_k'],cfg['qc_min_epochs'])
        for col in ['ptp_uv','swa_uv2','log_swa']:
            if col not in epochs: epochs[col]=np.nan
        epochs.to_csv(folder/'epochs.csv',index=False)
        summaries=[]
        for channel in cfg['channels']:
            for k in cfg['candidate_qc_k']:
                for minimum in cfg['candidate_min_nrem_minutes']:
                    summaries.append(dict(record_key=key,subject_id=row.subject_id,night=int(row.night),
                                          **summarize_epochs(epochs,channel,k,minimum)))
        plot_night(stages,epochs,diag,key,folder)
        review=make_review(raw,epochs,key,folder,cfg['seed'],cfg['accepted_review_per_night_per_channel'])
        # A reproducible one-epoch smoke artifact precedes cohort interpretation.
        first=epochs.loc[epochs.hard_pass & epochs.stage.isin(TARGET)].iloc[0]
        save_json(folder/'first_epoch_check.json',dict(channel=first.channel,onset_s=float(first.onset),
                  n_samples=int(first.n_samples),swa_uv2=float(first.swa_uv2),log_swa=float(first.log_swa)))
        save_json(folder/'provenance.json',dict(input_sha256=input_hashes,seconds=time.perf_counter()-started,
                  epoch_channel_rows=len(epochs),review_rows=len(review),rejected_target_rows=int((review.selection_reason=='all_rejected_target').sum())))
        return summaries,diag,len(review)
    finally:
        raw.close()


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--data-root',type=Path,required=True)
    p.add_argument('--manifest',type=Path,default=Path('outputs/stage2_pilot/pilot_manifest.csv'))
    p.add_argument('--selection',type=Path,default=Path('outputs/stage2_pilot/selection.json'))
    p.add_argument('--config',type=Path,default=Path('configs/pilot.json'))
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--records',nargs='*',help='Ordered subset for progressive smoke runs; never changes roster')
    args=p.parse_args(); root=args.data_root.resolve(); out=args.output.resolve()
    if out.is_relative_to(root): p.error('Output must not be inside raw data')
    if out.exists(): p.error('Use a new output directory; existing runs are immutable')
    cfg=json.loads(args.config.read_text()); selection=json.loads(args.selection.read_text())
    if sha(args.manifest)!=selection['pilot_manifest_sha256']: p.error('Roster hash changed')
    if cfg['frozen'] or cfg['pilot_reviewed']: p.error('This entry point is only for unfrozen pilot work')
    df=pd.read_csv(args.manifest,dtype={'subject_id':str})
    if set(df.record_key)!=set(selection['records']) or len(df)!=len(selection['records']): p.error('Roster mismatch')
    if 'age' in df or 'sex' in df: p.error('Use selection-stage blinded manifest')
    if args.records:
        if not set(args.records).issubset(set(df.record_key)): p.error('Record outside fixed pilot')
        df=df.set_index('record_key').loc[args.records].reset_index()
    out.mkdir(parents=True)
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s',
                        handlers=[logging.FileHandler(out/'run.log'),logging.StreamHandler()])
    started=time.perf_counter(); all_summaries=[]; diagnostics=[]; status=[]
    provenance=dict(started_utc=datetime.now(timezone.utc).isoformat(),command=sys.argv,
                    pilot_manifest_sha256=sha(args.manifest),selection_sha256=sha(args.selection),
                    config_sha256=sha(args.config),configuration=cfg,major_age_results_computed=False,
                    versions={n:importlib.metadata.version(n) for n in ['mne','numpy','scipy','pandas','matplotlib']},
                    source_sha256={str(f):sha(f) for f in sorted(Path('src/eeg_sleep').glob('*.py'))},
                    entrypoint_sha256=sha(__file__))
    save_json(out/'provenance.json',provenance)
    for _,row in df.iterrows():
        logging.info('START %s',row.record_key)
        try:
            summaries,diag,reviews=process(row,root,cfg,out)
            all_summaries.extend(summaries); diagnostics.append(diag)
            status.append(dict(record_key=row.record_key,status='PROCESSED_PENDING_REVIEW',review_rows=reviews,error=''))
            logging.info('DONE %s review_rows=%d boundary_left=%s boundary_right=%s',row.record_key,reviews,
                         diag['sleep_at_left_boundary'],diag['sleep_at_right_boundary'])
        except (OSError,ValueError) as exc:
            logging.exception('FAIL %s',row.record_key)
            status.append(dict(record_key=row.record_key,status='FAIL',error=str(exc)))
        pd.DataFrame(status).to_csv(out/'status.csv',index=False)
        pd.DataFrame(all_summaries).to_csv(out/'candidate_metrics.csv',index=False)
        pd.DataFrame(diagnostics).to_csv(out/'window_summary.csv',index=False)
    provenance.update(finished_utc=datetime.now(timezone.utc).isoformat(),seconds=time.perf_counter()-started,
                      status_counts=pd.DataFrame(status).status.value_counts().to_dict())
    save_json(out/'provenance.json',provenance)
    logging.info('FINISHED %s',provenance['status_counts'])
    if any(r['status']=='FAIL' for r in status): raise SystemExit(1)


if __name__=='__main__':
    main()
