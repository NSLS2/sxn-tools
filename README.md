<<<<<<< before updating
# sxn-tools

Tools for the NSLS-II SXN (29-ID-1) beamline: ophyd-async devices, Bluesky plans and
the beamline collection profile.

[![CI](https://github.com/NSLS2/sxn-tools/actions/workflows/ci.yml/badge.svg)](https://github.com/NSLS2/sxn-tools/actions/workflows/ci.yml)
[![Docs](https://github.com/NSLS2/sxn-tools/actions/workflows/docs.yml/badge.svg)](https://nsls2.github.io/sxn-tools/)
=======
# sxn_tools [![CI](https://github.com/NSLS2/sxn-tools/actions/workflows/ci.yml/badge.svg)](https://github.com/NSLS2/sxn-tools/actions/workflows/ci.yml) [![Docs](https://github.com/NSLS2/sxn-tools/actions/workflows/docs.yml/badge.svg)](https://nsls2.github.io/sxn-tools/)

Tools for NSLS-II SXN Beamline
>>>>>>> after updating

**Documentation:** <https://nsls2.github.io/sxn-tools/>

## Repository layout

| Path | Contents |
<<<<<<< before updating
| --------------------------------- | ---------------------------------------------- |
| `src/sxn_tools/devices/` | ophyd-async devices |
| `src/sxn_tools/plans/` | Bluesky plans |
| `src/sxn_tools/profiles/` | Bluesky profiles (e.g. `collection.py`) |
| `tests/` | Unit tests |
| `docs/` | Sphinx documentation sources |
=======
| --- | --- |
| `src/sxn_tools/devices/` | ophyd-async devices |
| `src/sxn_tools/plans/` | Bluesky plans |
| `src/sxn_tools/utils.py` | Shared helpers used by devices and plans |
| `src/sxn_tools/profiles/` | Bluesky profiles (e.g. `collection.py`) |
| `tests/` | Unit tests |
| `docs/` | Sphinx documentation sources (Markdown) |
>>>>>>> after updating

## Getting started

The environment is managed with [pixi](https://pixi.sh). Install it, clone the
repository and list the available tasks:

```bash
git clone https://github.com/NSLS2/sxn-tools.git
cd sxn-tools
pixi task list
```

### Start the collection profile

```bash
BS_PROFILE=collection pixi run start
```

Add `--mock` to run with simulated devices and metadata (no beamline access needed):

```bash
BS_PROFILE=collection pixi run start --mock
```

<<<<<<< before updating
`BEAMLINE_ACRONYM` (`SXN`), `REDIS_HOST` and `REDIS_PORT` are preset in `pixi.toml`;
see the [profile documentation](https://nsls2.github.io/sxn-tools/profile.html) for
details.
=======
The profile reads the beamline acronym from `ENDSTATION_ACRONYM` or
`BEAMLINE_ACRONYM`; set one in the `start` task's `env` table in `pixi.toml`.
>>>>>>> after updating

### Queueserver

```bash
pixi run -e qs qs-backend   # RE Manager using the collection profile
pixi run -e qs qs-server    # HTTP server on localhost:60610
<<<<<<< before updating
pixi run -e qs queue-monitor  # Graphical queue client
```

The RE Manager needs a Redis server without TLS on `localhost:6379`. Set `BS_MOCK=1`
to run the queue with simulated devices; see the
[profile documentation](https://nsls2.github.io/sxn-tools/profile.html#queue-server).

## Development

| Task | Description |
| -------------------------- | -------------------------------------------- |
=======
```

## Development

| Task | Description |
| --- | --- |
>>>>>>> after updating
| `pixi run tests` | Run the unit tests with coverage |
| `pixi run lint` | Run all pre-commit checks |
| `pixi run docs` | Build the HTML docs into `docs/_build/html` |
| `pixi run docs-live` | Serve the docs with live reload |
| `pixi run update-template` | Update from the copier template |

### Documentation

<<<<<<< before updating
The docs are built with Sphinx and published to GitHub Pages by the `Docs` workflow
on every push to `main`. Pull requests build the docs (warnings are errors) and
upload the result as a `docs-html` artifact for inspection.

### Running CI locally

The GitHub Actions workflows can be run with [act](https://github.com/nektos/act)
(install it separately, e.g. `brew install act`). The tasks run jobs directly on your
machine (`-P ubuntu-latest=-self-hosted`) because the Linux container images crash in `setup-pixi` on Apple
Silicon; `setup-pixi` is pointed at a temporary directory so your `~/.pixi` is left
untouched. Steps that need GitHub services (artifact upload, Pages deployment, PyPI
publishing, lockfile PR creation) are skipped under act.

| Task | Description |
| --------------------- | ----------------------------------------------------- |
| `pixi run act-lint` | Run the CI lint job |
| `pixi run act-tests` | Run the CI unit test jobs (Python 3.11, 3.12, 3.13) |
| `pixi run act-docs` | Run the docs build job (use `pixi run docs` for HTML) |
| `pixi run act-all` | Run all of the above |
=======
Add Markdown pages under `docs/` and list them in the `docs/index.md` toctree.
These pages belong to this project. `api/index` links to the API reference built
from `src/sxn_tools/`; edit source docstrings rather than files under `docs/api/`.

The docs are built with Sphinx and published to GitHub Pages by the `Docs` workflow on
every push to `main`; set the repository's Pages source to "GitHub Actions". Pull
requests build the docs (warnings are errors) and upload the result as a
`github-pages` artifact for inspection.
>>>>>>> after updating

## License

BSD-3-Clause, see [LICENSE](LICENSE).
