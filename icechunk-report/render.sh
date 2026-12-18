#!/usr/bin/env bash
# render.sh
#
# Render icechunk-readers.qmd inside the gdal-r-icechunk image and record the
# run under results/<run id>/ (timings, GDAL network counts, provenance).
#
#   ./render.sh                         # pull ghcr.io/hypertidy/gdal-r-icechunk:dev, render
#   IMAGE=gdal-r-icechunk:dev-local PULL=false ./render.sh
#
# The HTML goes to _output/ (not tracked). Commit results/<run id>/ to add the
# run to the history; the first recorded run is the baseline.
set -euo pipefail

IMAGE=${IMAGE:-ghcr.io/hypertidy/gdal-r-icechunk:dev}
PULL=${PULL:-true}
here=$(cd "$(dirname "$0")" && pwd)

if [ "$PULL" = "true" ]; then
    docker pull -q "$IMAGE"
fi
# registry digest when the image came from a registry, otherwise the image id
DIGEST=$(docker inspect "$IMAGE" \
    --format '{{if .RepoDigests}}{{index .RepoDigests 0}}{{else}}{{.Id}}{{end}}')
echo "image:  $IMAGE"
echo "digest: $DIGEST"

docker run --rm \
    --user "$(id -u):$(id -g)" -e HOME=/tmp \
    -e ICECHUNK_REPORT_IMAGE="$IMAGE" \
    -e ICECHUNK_REPORT_DIGEST="$DIGEST" \
    -v "$here":/report -w /report \
    "$IMAGE" \
    quarto render icechunk-readers.qmd --output-dir _output

echo "results: $(ls -1d "$here"/results/*/ | tail -1)"
