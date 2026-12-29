import importlib.metadata
import runpy
from unittest.mock import patch

import pytest

import colorplate


def test_version_matches_installed_distribution():
    assert colorplate.__version__ == importlib.metadata.version("colorplate")


def test_version_queries_metadata_for_future_release():
    with patch("importlib.metadata.version", return_value="9.8.7") as version:
        module = runpy.run_module("colorplate.__init__", run_name="colorplate")

    version.assert_called_once_with("colorplate")
    assert module["__version__"] == "9.8.7"


def test_missing_metadata_uses_unknown_and_preserves_public_exports():
    with patch("importlib.metadata.version", side_effect=importlib.metadata.PackageNotFoundError):
        module = runpy.run_module("colorplate.__init__", run_name="colorplate")

    assert module["__version__"] == "0+unknown"
    assert module["__all__"] == ["Color", "PlateConfig", "PlatePipeline", "PlateResult"]
    for name in module["__all__"]:
        assert module[name] is getattr(colorplate, name)


def test_unrelated_metadata_errors_propagate():
    with patch("importlib.metadata.version", side_effect=ImportError("metadata error")):
        with pytest.raises(ImportError, match="metadata error"):
            runpy.run_module("colorplate.__init__", run_name="colorplate")
