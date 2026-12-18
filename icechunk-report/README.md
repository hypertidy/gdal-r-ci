# icechunk-report

`icechunk-readers.qmd` reads the same region from two public Icechunk
repositories through every route available from R, checks that they agree,
and times them:

- HYCOM GOFS 3.1 reanalysis (source.coop): virtual, uncompressed chunks in
  NetCDF files over HTTPS
- ERA5 WeatherBench2 (icechunk-public-data): native, zstd-compressed chunks

Routes: tabularberg (raw bytes, and as a pizzarr store), icechunk-r (raw
bytes, and as a pizzarr store), pizzarr's zarrs `IcechunkStore`, and GDAL's
Icechunk driver through gdalraster. GDAL's own network counts are taken
with the Python osgeo bindings in a separate process.

## Running

```bash
./render.sh
```

This pulls `ghcr.io/hypertidy/gdal-r-icechunk:dev`, renders the report in
it (HTML in `_output/`, not tracked), and writes the run to
`results/<run id>/`:

| File | Contents |
|------|----------|
| `timings.csv` | seconds per step for each store and route, and whether the route returned the same values as the first route |
| `gdal-network.csv` | GDAL requests and bytes per step, by kind of object |
| `provenance.json` | image and digest, the package commits recorded in the image, package versions, GDAL, Python icechunk |

The run id is the UTC time of the render and the first 12 characters of the
image digest. Commit the new `results/<run id>/` to add it to the history;
the report's "Run history" section reads every run in `results/` and
compares them, and the first run is the baseline.

A render outside the image (plain `quarto render`) does not save results
unless `ICECHUNK_REPORT_SAVE=true` is set. Timings depend on the network
between the machine and AWS us-east-1 / us-west-2, so compare runs made from
the same place.
