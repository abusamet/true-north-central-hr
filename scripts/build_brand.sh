#!/bin/sh
# Rebuild tokens.css and the contrast table from the brand colours. Needs only Python.
set -e
cd "$(dirname "$0")/.."
for step in gen emit contrast_md audit cvd; do python3 "scripts/$step.py" > /dev/null; done
rm -f tokens.json fixes.json contrast.json
git diff --stat -- static/css/tokens.css docs/brand/CONTRAST.md
