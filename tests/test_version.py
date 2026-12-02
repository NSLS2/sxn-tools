from importlib.metadata import version

import sxn_tools
from sxn_tools._version import __version__


def test_package_imports():
    assert sxn_tools.__name__ == "sxn_tools"


def test_version_matches_installed_metadata():
    assert __version__ == version("sxn-tools")
