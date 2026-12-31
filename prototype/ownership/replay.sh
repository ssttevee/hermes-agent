#!/usr/bin/env bash
# Run from a disposable Hermes dev environment with its pytest dependencies.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
screen=12d6ac231d416ad5fb808dd2a4f3f2d81329556e
handoff=e5dd00cd4d856f7b5aa6c255ba7381aad09af384
out=$(mktemp -d "${TMPDIR:-/tmp}/joint-lease.XXXXXXXX")
trap 'rm -rf -- "$out"' EXIT
git -C "$repo" archive "$screen" | tar -C "$out" -xf -
git -C "$repo" archive "$handoff" browser/handoff.py | tar -C "$out" -xf -
cd "$out"
export PYTHONDONTWRITEBYTECODE=1
case ${1:-baseline} in
  baseline) ;;
  candidate) git apply --no-index "$here/screen.patch" "$here/handoff.patch" ;;
  *) echo 'usage: replay.sh [baseline|candidate]' >&2; exit 2 ;;
esac
python "$here/joint.py" "$out" -v
