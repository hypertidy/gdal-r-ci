#!/usr/bin/env bash
# render.sh
#
# Run the Icechunk readers comparison inside the gdal-r-icechunk image, in
# both languages, under one run id:
#
#   1. icechunk_readers.py (marimo, Python routes) -> results/<run id>/timings-python.csv
#   2. icechunk-readers.qmd (Quarto, R routes)     -> results/<run id>/timings.csv
#      (the R report also reads the Python results and the run history)
#
#   ./render.sh                         # pull ghcr.io/hypertidy/gdal-r-icechunk:dev, render
#   IMAGE=gdal-r-icechunk:dev-local PULL=false ./render.sh
#   ICECHUNK_REPORT_HOST=github-actions ./render.sh   # label where the run happened (default "local")
#
# Both pages are written as self-contained HTML to published/, which the
# gdal-r-ci Pages site serves. Commit results/<run id>/ and published/ to add
# the run to the history; the first recorded run is the baseline.
set -euo pipefail

IMAGE=${IMAGE:-ghcr.io/hypertidy/gdal-r-icechunk:dev}
PULL=${PULL:-true}
# where the run happened; timings are only comparable between runs from one place
HOST=${ICECHUNK_REPORT_HOST:-local}
here=$(cd "$(dirname "$0")" && pwd)

if [ "$PULL" = "true" ]; then
    docker pull -q "$IMAGE"
fi
# registry digest when the image came from a registry, otherwise the image id
DIGEST=$(docker inspect "$IMAGE" \
    --format '{{if .RepoDigests}}{{index .RepoDigests 0}}{{else}}{{.Id}}{{end}}')
RUN_ID="$(date -u +%Y%m%dT%H%M%SZ)-$(printf '%s' "${DIGEST##*sha256:}" | cut -c1-12)"
echo "image:  $IMAGE"
echo "digest: $DIGEST"
echo "run id: $RUN_ID"

mkdir -p "$here/published"
docker run --rm \
    --user "$(id -u):$(id -g)" -e HOME=/tmp \
    -e ICECHUNK_REPORT_IMAGE="$IMAGE" \
    -e ICECHUNK_REPORT_DIGEST="$DIGEST" \
    -e ICECHUNK_REPORT_RUN_ID="$RUN_ID" \
    -e ICECHUNK_REPORT_HOST="$HOST" \
    -v "$here":/report -w /report \
    "$IMAGE" \
    bash -c '
        set -e
        # quarto render --output-dir clears the directory, so the marimo page
        # is exported to a temporary file and copied in after the render
        py_html=$(mktemp --suffix=.html)
        marimo export html icechunk_readers.py -o "$py_html" -f
        quarto render icechunk-readers.qmd -M embed-resources:true --output-dir published
        cp "$py_html" published/icechunk-readers-python.html
        chmod 644 published/icechunk-readers-python.html   # mktemp makes it 0600
        rm -f "$py_html"
    '

echo "results:   $here/results/$RUN_ID/"
echo "published: $here/published/"
