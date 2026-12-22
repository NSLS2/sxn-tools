# sxn_tools [![CI](https://github.com/NSLS2/sxn-tools/actions/workflows/ci.yml/badge.svg)](https://github.com/NSLS2/sxn-tools/actions/workflows/ci.yml) [![Docs](https://github.com/NSLS2/sxn-tools/actions/workflows/docs.yml/badge.svg)](https://nsls2.github.io/sxn-tools/)

Tools for NSLS-II SXN Beamline

**Documentation:** <https://nsls2.github.io/sxn-tools/>

## Repository layout

| Path | Contents |
| --- | --- |
| `src/sxn_tools/devices/` | ophyd-async devices |
| `src/sxn_tools/plans/` | Bluesky plans |
| `src/sxn_tools/utils.py` | Shared helpers used by devices and plans |
| `src/sxn_tools/profiles/` | Bluesky profiles (e.g. `collection.py`) |
| `tests/` | Unit tests |
| `docs/` | Sphinx documentation sources (Markdown) |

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

`BEAMLINE_ACRONYM` (`SXN`), `REDIS_HOST` and `REDIS_PORT` are preset in `pixi.toml`;
see the [profile documentation](https://nsls2.github.io/sxn-tools/profile.html) for
details.

### Queueserver

```bash
pixi run -e qs qs-backend   # RE Manager using the collection profile
pixi run -e qs qs-server    # HTTP server on localhost:60610
```

## Development

| Task | Description |
| --- | --- |
| `pixi run tests` | Run the unit tests with coverage |
| `pixi run lint` | Run all pre-commit checks |
| `pixi run docs` | Build the HTML docs into `docs/_build/html` |
| `pixi run docs-live` | Serve the docs with live reload |
| `pixi run update-template` | Update from the copier template |

### Documentation

See the [development guide](docs/development.md) for local CI and template updates.

Add Markdown pages under `docs/` and list them in the `docs/index.md` toctree.
These pages belong to this project. `api/index` links to the API reference built
from `src/sxn_tools/`; edit source docstrings rather than files under `docs/api/`.

The docs are built with Sphinx and published to GitHub Pages by the `Docs` workflow on
every push to `main`; set the repository's Pages source to "GitHub Actions". Pull
requests build the docs (warnings are errors) and upload the result as a
`github-pages` artifact for inspection.

The GitHub Actions workflows can be run with [act](https://github.com/nektos/act).
The tasks below run jobs directly on the host. Put Node.js 24 on `PATH` for
`setup-pixi`, and use a version of `act` or `gh act` that supports `node24`
actions (for example, standalone `act` v0.2.99). Docker is only needed if jobs
or steps run in containers. Pixi does not provide `act`; install one of the
following:

```bash
brew install act                                       # macOS (Homebrew)
gh extension install https://github.com/nektos/gh-act  # macOS/Linux, runs as `gh act`
```

On Linux, download a tagged release from
<https://github.com/nektos/act/releases>, verify the archive against the release's
`checksums.txt` (`sha256sum --ignore-missing -c checksums.txt`), and put the `act`
binary on your `PATH`.

The tasks below use `act` if it is on `PATH` and fall back to `gh act`
(`scripts/act.sh`). Jobs run directly on your machine (`-P ubuntu-latest=-self-hosted`)
because the Linux container images crash in `setup-pixi` on Apple Silicon; `setup-pixi`
is pointed at a temporary directory so your `~/.pixi` is left untouched. Steps that
need GitHub services (artifact upload, Pages deployment, PyPI publishing, lockfile PR
creation) are skipped under act.

| Task | Description |
| --------------------- | ----------------------------------------------------- |
| `pixi run act-lint` | Run the CI lint job |
| `pixi run act-tests` | Run the CI unit test jobs (Python 3.11, 3.12, 3.13) |
| `pixi run act-docs` | Run the docs build job (use `pixi run docs` for HTML) |
| `pixi run act-all` | Run all of the above |

## License

BSD-3-Clause, see [LICENSE](LICENSE).
