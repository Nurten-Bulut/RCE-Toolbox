"""RCE Toolbox: recursive cluster elimination for two-class gene expression data."""
from .params import (PARAMS, PRESETS, PRESET_NOTES, SECTIONS, default_config,
                     parse_schedule, validate, visible)
from .core import load_table, prepare_xy, run_experiment

__version__ = "0.3.0"
__all__ = ["PARAMS", "PRESETS", "PRESET_NOTES", "SECTIONS", "default_config",
           "parse_schedule", "validate", "visible", "load_table", "prepare_xy",
           "run_experiment", "__version__"]
