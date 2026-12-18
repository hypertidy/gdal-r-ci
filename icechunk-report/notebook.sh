#!/usr/bin/env bash
# notebook.sh
#
# Write icechunk-readers.ipynb, a Jupyter notebook version of the R report
# that runs on the image's R kernel ("ir"), for people who work in
# JupyterLab:
#
#   ./notebook.sh
#   GDAL_IMAGE=gdal-r-icechunk GDAL_TAG=dev docker compose up jupyter   # from the repo root
#
# `quarto convert` only splits a document into code cells when it targets a
# Jupyter kernel, and the report itself is rendered with knitr, so the
# kernel is added to a temporary copy rather than to the .qmd. The notebook
# is not tracked; the .qmd stays the source. Inline `{r}` expressions in the
# prose are not evaluated in Jupyter and show as text.
set -euo pipefail

IMAGE=${IMAGE:-ghcr.io/hypertidy/gdal-r-icechunk:dev}
here=$(cd "$(dirname "$0")" && pwd)

docker run --rm \
    --user "$(id -u):$(id -g)" -e HOME=/tmp \
    -v "$here":/report -w /report \
    "$IMAGE" \
    bash -c '
        set -e
        tmp=$(mktemp -d)
        sed "0,/^title:/s//jupyter: ir\ntitle:/" icechunk-readers.qmd > "$tmp/icechunk-readers.qmd"
        quarto convert "$tmp/icechunk-readers.qmd" -o icechunk-readers.ipynb
        rm -rf "$tmp"
    '
echo "notebook: $here/icechunk-readers.ipynb (R kernel)"
