#!/bin/sh
# Run a workflow job locally with act (standalone binary or the `gh act` extension).
# Usage: scripts/act.sh <workflow-file> [act args...]
# Jobs run on the host: the linux/amd64 container images crash in setup-pixi on
# Apple Silicon, and act ignores host-mode platforms in a project .actrc.
set -eu

if [ -z "${1:-}" ]; then
    echo "Usage: $0 <workflow-file> [act args...]" >&2
    exit 2
fi

if command -v act >/dev/null 2>&1; then
    ACT="act"
elif command -v gh >/dev/null 2>&1 && gh act --version >/dev/null 2>&1; then
    ACT="gh act"
else
    echo "act not found. Install it (brew install act) or the gh extension" \
        "(gh extension install https://github.com/nektos/gh-act)." >&2
    exit 127
fi

workflow="$1"
shift
# shellcheck disable=SC2086
exec $ACT -P ubuntu-latest=-self-hosted pull_request \
    -W ".github/workflows/$workflow" "$@"
