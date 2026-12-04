"""Test helper for importing numbered entry-point scripts."""
import importlib.util
from pathlib import Path


def load_script(path, module_name):
    spec = importlib.util.spec_from_file_location(module_name, Path(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
