# Development

Run `pixi run tests` for the unit tests and `pixi run lint` for the pre-commit
checks. To run the GitHub Actions jobs locally, install
[act](https://github.com/nektos/act) separately (`brew install act` on macOS).
The following Pixi tasks run on your host rather than in a Linux container:

| Task | Jobs |
| --- | --- |
| `pixi run act-lint` | Lint |
| `pixi run act-tests` | Tests on Python 3.11, 3.12 and 3.13 |
| `pixi run act-docs` | Documentation build, without uploading or deploying |
| `pixi run act-all` | All of the above |

## Documentation

Run `pixi run docs` to build `docs/_build/html/index.html` with warnings treated
as errors. Use `pixi run docs-live` for a browser preview that reloads when you
edit the docs or Python sources. Add hand-written pages to the toctree in
`docs/index.md`; edit source docstrings rather than generated files in `docs/api/`.

On GitHub, pull requests produce a `github-pages` artifact for inspection. Pushes
to `main` deploy it when the repository's Pages source is set to **GitHub Actions**.

## Updating the template

Start from a clean checkout and run `pixi run update-template`. To use an SSH key
instead of HTTPS credentials for the template repository only, run:

```bash
GIT_CONFIG_COUNT=1 \
GIT_CONFIG_KEY_0='url.git@github.com:NSLS2/nsls2-tools-template.insteadOf' \
GIT_CONFIG_VALUE_0='https://github.com/NSLS2/nsls2-tools-template' \
pixi run update-template
```

Review the diff before committing. If the Pixi files conflict, preserve the SXN
profile and queue tasks, merge the dependency changes in `pixi.toml`, then run
`pixi lock` starting from the project's pre-update lockfile.
