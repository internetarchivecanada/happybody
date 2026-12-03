#!/bin/bash
# Run on the studio, inside /opt/services/happybody (a checkout of this repo).
#   tools/studio.sh setup     make .venv
#   tools/studio.sh fetch     refresh the capture list and download new copies
#   tools/studio.sh links     find and check every linked address (Wayback, then live web)
#   tools/studio.sh build     write public/ from data/
set -euo pipefail
cd "$(dirname "$0")/.."
PY=.venv/bin/python
export HB_DATA="$PWD/data" HB_PUBLIC="$PWD/public"
case "${1:-}" in
  setup) [ -x $PY ] || /opt/homebrew/bin/python3 -m venv .venv; $PY -m pip -q install -r requirements.txt ;;
  fetch) $PY tools/fetch.py cdx && $PY tools/fetch.py fetch && $PY tools/fetch.py redirects ;;
  links) $PY tools/links.py extract && $PY tools/links.py wayback && $PY tools/links.py live && $PY tools/links.py report ;;
  build) $PY tools/links.py report && $PY tools/build.py && $PY -m pagefind --site public ;;
  *) echo "usage: $0 setup|fetch|links|build"; exit 1 ;;
esac
