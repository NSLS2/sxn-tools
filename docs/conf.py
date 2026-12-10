"""Sphinx configuration for sxn-tools."""

from importlib.metadata import version as _version

project = "sxn-tools"
copyright = "2026, Brookhaven National Laboratory"
author = "Brookhaven National Laboratory"
release = _version("sxn-tools")
version = ".".join(release.split(".")[:2])

extensions = [
    "myst_parser",
    "autodoc2",
    "sphinx.ext.intersphinx",
    "sphinx_copybutton",
    "sphinx_design",
    "sphinxcontrib.mermaid",
]

exclude_patterns = ["_build", "Thumbs.db", ".DS_Store"]
source_suffix = {".md": "markdown", ".rst": "restructuredtext"}

myst_enable_extensions = ["colon_fence", "deflist"]

# Static analysis of the source; the profiles need a live beamline environment
# and are intentionally not documented.
autodoc2_packages = [
    {
        "path": "../src/sxn_tools",
        "exclude_files": ["_version.py"],
    },
]
autodoc2_render_plugin = "myst"
autodoc2_docstring_parser_regexes = [(r".*", "autodoc2.docstring_parsers.numpydoc")]

intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
}

html_theme = "pydata_sphinx_theme"
html_title = "sxn-tools"
html_theme_options = {
    "github_url": "https://github.com/NSLS2/sxn-tools",
    "navigation_with_keys": False,
}
