# icechunk-report

Reads the same region (the Bering Sea snow crab box, 12Z mid-July 1994 to
2015) from two public Icechunk repositories through every route available
from R and Python, checks that they agree, and times them:

- HYCOM GOFS 3.1 reanalysis (source.coop): virtual, uncompressed chunks in
  NetCDF files over HTTPS
- ERA5 WeatherBench2 (icechunk-public-data): native, zstd-compressed chunks

| File | Language | Routes |
|------|----------|--------|
| `icechunk-readers.qmd` | R (Quarto) | tabularberg (raw bytes, and as a pizzarr store), icechunk-r (raw bytes, and as a pizzarr store), pizzarr's zarrs `IcechunkStore`, GDAL's Icechunk driver through gdalraster |
| `icechunk_readers.py` | Python (marimo) | icechunk + zarr, xarray, GDAL's Icechunk driver through the osgeo bindings |

The R report also reads the Python results, checks that every route in both
languages returned the same values, and shows the run history. Published at
<https://hypertidy.github.io/gdal-r-ci/reports/icechunk/icechunk-readers.html>.

## Coming from Python notebooks

A `.qmd` is a notebook in plain text: Markdown with code cells, without stored
outputs. Run cells interactively in Positron, VS Code or RStudio, or render
the whole document (`quarto render`, the equivalent of "restart and run
all"). `icechunk_readers.py` is a [marimo](https://marimo.io) notebook, also
a plain text file, whose cells re-run when their inputs change.

| To | Run |
|----|-----|
| render both, recording a run | `./render.sh` |
| open the Python notebook in marimo | `GDAL_IMAGE=gdal-r-icechunk GDAL_TAG=dev docker compose up marimo` (repo root), then open `icechunk-report/icechunk_readers.py` |
| open the R report in JupyterLab | `./notebook.sh`, then `GDAL_IMAGE=gdal-r-icechunk GDAL_TAG=dev docker compose up jupyter` and open `icechunk-report/icechunk-readers.ipynb` (R kernel) |

`notebook.sh` writes the notebook with `quarto convert`; it is not tracked,
and the `.qmd` stays the source.

## Recording runs

`./render.sh` pulls `ghcr.io/hypertidy/gdal-r-icechunk:dev` and, under one
run id, runs the marimo notebook and then renders the R report, both as
self-contained HTML in `published/`. Results go to `results/<run id>/`:

| File | Contents |
|------|----------|
| `timings.csv`, `timings-python.csv` | seconds per step for each store and route, whether it agreed with the first route of its language, and a checksum and missing-value count over the first 5 steps (compared across languages) |
| `gdal-network.csv` | GDAL requests and bytes per step, by kind of object |
| `provenance.json`, `provenance-python.json` | image and digest, package commits recorded in the image, package versions, GDAL, Python icechunk / zarr / xarray |

The run id is the UTC time of the render and the first 12 characters of the
image digest. The first recorded run is the baseline.

### Automatically, after each image build

[`render-icechunk-report.yml`](../.github/workflows/render-icechunk-report.yml)
runs `render.sh` after each successful build of `gdal-r-icechunk`, commits
`results/<run id>/` and `published/` to `main`, and starts `report.yml` to
rebuild the site. The image workflow runs daily whether or not anything
changed, so a digest that already has a recorded run is skipped; run the
workflow by hand with `force` to record another run of the same image.

### By hand

`./render.sh`, then commit `results/<run id>/` and `published/`.

### Where a run happened

Timings depend on the network between the machine and AWS us-east-1 /
us-west-2, so they are only comparable between runs made from one place.
Each run records a `host`: `github-actions` for the workflow, and the value
of `ICECHUNK_REPORT_HOST` for `render.sh` by hand (default `local`). The run
history shows the host of each run.

A render or notebook run outside the image does not save results unless
`ICECHUNK_REPORT_SAVE=true` is set.
