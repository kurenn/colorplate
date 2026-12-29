"""colorplate -- SVG/PNG to layered multicolor STL plates."""
from importlib.metadata import PackageNotFoundError as _PackageNotFoundError, version as _version

from .config import Color, PlateConfig
from .pipeline import PlatePipeline, PlateResult

try:
    __version__ = _version("colorplate")
except _PackageNotFoundError:
    __version__ = "0+unknown"
__all__ = ["Color", "PlateConfig", "PlatePipeline", "PlateResult"]
