from .loader import load_and_normalize_config, InternalConfig
from .pipeline import run_docstyler

__version__ = "0.1.0"

__all__ = [
    "InternalConfig",
    "load_and_normalize_config",
    "run_docstyler",
]
