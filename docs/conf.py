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
# autodoc2 always writes api/index.rst, even with the myst render plugin
source_suffix = {".md": "markdown", ".rst": "restructuredtext"}

myst_heading_anchors = 4
myst_enable_extensions = [
    "attrs_inline",
    "colon_fence",
    "strikethrough",
    "deflist",
    "fieldlist",
    "tasklist",
    "dollarmath",
    "linkify",
]
# Bare ```mermaid fences render in both Sphinx and editor Markdown previews
myst_fence_as_directive = ["mermaid"]

suppress_warnings = [
    "myst.strikethrough",  # only relevant if building non-html docs
]

# API reference is generated into docs/api/ by static analysis of the source.
autodoc2_packages = [
    {
        "path": "../src/sxn_tools",
        "exclude_files": ["_version.py"],
    },
]
autodoc2_output_dir = "api"
autodoc2_render_plugin = "myst"
autodoc2_hidden_objects = {"private", "dunder", "inherited"}
python_maximum_signature_line_length = 88

intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
}

html_theme = "pydata_sphinx_theme"
html_title = "sxn-tools"
html_theme_options = {
    "github_url": "https://github.com/NSLS2/sxn-tools",
}
