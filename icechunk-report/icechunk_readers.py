import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium", app_title="Icechunk readers from Python")


@app.cell
def _():
    import datetime
    import json
    import os
    import platform
    import time

    import icechunk
    import marimo as mo
    import numpy as np
    import pandas as pd
    import xarray as xr
    import zarr
    from osgeo import gdal

    gdal.UseExceptions()
    gdal.SetConfigOption("AWS_NO_SIGN_REQUEST", "YES")
    gdal.SetConfigOption("AWS_REGION", "us-east-1")
    return datetime, gdal, icechunk, json, mo, np, os, pd, platform, time, xr, zarr


@app.cell
def _(mo):
    mo.md(r"""
    # Icechunk readers from Python

    The Python companion to `icechunk-readers.qmd`. It reads the same box (the
    Bering Sea snow crab grounds, 57 to 61 N, 165 to 173 W, at 12Z on 15 July of
    each year from 1994 to 2015) from the same two public Icechunk repositories:

    - **HYCOM GOFS 3.1 reanalysis**: virtual chunks, uncompressed levels inside
      NetCDF files on AWS, served over HTTPS
    - **ERA5 WeatherBench2**: native chunks, one zstd-compressed global field each

    Routes: Python icechunk + zarr, xarray on the icechunk store, and GDAL's
    Icechunk driver through the osgeo bindings. The results are written in the
    same format as the R report's, under the same run id when run by
    `render.sh`, so the R report's run history shows both languages and checks
    that they returned the same values.

    This is a [marimo](https://marimo.io) notebook: a plain Python file whose
    cells re-run when their inputs change. Open it with `marimo edit
    icechunk_readers.py`, run it top to bottom with `python icechunk_readers.py`,
    or export it with `marimo export html`. From a gdal-r-ci checkout,
    `GDAL_IMAGE=gdal-r-icechunk GDAL_TAG=dev docker compose up marimo` serves
    marimo at http://127.0.0.1:2718 (the URL with its access token is in the log).
    """)
    return


@app.cell
def _(datetime, os):
    ## run id and where results go; render.sh sets these for a recorded run
    digest = os.environ.get("ICECHUNK_REPORT_DIGEST", "")
    run_id = os.environ.get("ICECHUNK_REPORT_RUN_ID") or (
        datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        + "-" + (digest.split("sha256:")[-1][:12] if digest else "local"))
    results_dir = os.environ.get("ICECHUNK_REPORT_RESULTS", "results")
    save_results = bool(digest) or os.environ.get("ICECHUNK_REPORT_SAVE") == "true"
    host = os.environ.get("ICECHUNK_REPORT_HOST", "local")   # where the run happened
    years = list(range(1994, 2016))
    n_check = 5   # steps every route reads; the checksum covers these
    return digest, host, n_check, results_dir, run_id, save_results, years


@app.cell
def _(host, n_check, np, pd, run_id, time):
    def run_series(f, its):
        t0 = time.time()
        data = [f(it) for it in its]
        return {"sec": time.time() - t0, "steps": len(its), "data": data}

    def same(a, b):
        return all(np.array_equal(x, y, equal_nan=True) for x, y in zip(a, b))

    def summarise(res, store):
        ref = next(iter(res.values()))["data"]
        rows = []
        for route, r in res.items():
            first = np.stack(r["data"][:n_check]).astype("float64")
            rows.append({
                "store": store, "route": route, "language": "Python",
                "steps_run": r["steps"],
                "seconds_22_steps": round(r["sec"] / r["steps"] * 22, 1),
                "seconds_per_step": round(r["sec"] / r["steps"], 2),
                "same_as_first": same(r["data"], ref[:r["steps"]]),
                "checksum": float(np.nansum(first)),
                "n_missing": int(np.isnan(first).sum()),
                "run_id": run_id, "host": host,
            })
        return pd.DataFrame(rows)
    return run_series, summarise


@app.cell
def _(mo):
    mo.md(r"""
    ## HYCOM: virtual, uncompressed chunks
    """)
    return


@app.cell
def _(icechunk, np, years, zarr):
    hy_url = "https://data.source.coop/ocean-icechunks/hycom/hycom-gofs-3pt1-reanalysis"
    hy_container = "https://hycom-gofs-3pt1-reanalysis.s3.us-west-2.amazonaws.com/"
    hy_repo = icechunk.Repository.open(
        icechunk.http_storage(hy_url),
        authorize_virtual_chunk_access={hy_container: icechunk.credentials.HttpAccess},
    )
    hy_store = hy_repo.readonly_session(tag="v1").store

    def _coord(name):
        return zarr.open_array(hy_store, path=name, mode="r")[:]

    hy_lat, hy_lon = _coord("lat"), _coord("lon")
    _time, _tau = _coord("time"), _coord("tau")       # hours since 2000-01-01
    _analyses = np.where(~np.isnan(_tau) & (_tau == 0))[0]
    _hours = lambda y: (np.datetime64(f"{y}-07-15T12") - np.datetime64("2000-01-01T00")) / np.timedelta64(1, "h")
    hy_its = [int(_analyses[np.argmin(np.abs(_time[_analyses] - _hours(y)))]) for y in years]  # 0-based
    hy_iy = np.where((hy_lat >= 57) & (hy_lat <= 61))[0]
    hy_ix = np.where((hy_lon >= -173) & (hy_lon <= -165))[0]
    (len(hy_iy), len(hy_ix), len(hy_its))
    return hy_its, hy_ix, hy_iy, hy_store, hy_url


@app.cell
def _(gdal, hy_its, hy_ix, hy_iy, hy_store, hy_url, np, xr, zarr):
    _y = slice(int(hy_iy[0]), int(hy_iy[-1]) + 1)
    _x = slice(int(hy_ix[0]), int(hy_ix[-1]) + 1)

    def _fill(a):
        a = np.asarray(a, dtype="float64").reshape(len(hy_iy), len(hy_ix))
        a[a == -30000] = np.nan
        return a

    _z = zarr.open_array(hy_store, path="water_temp_bottom", mode="r")
    _da = xr.open_zarr(hy_store, consolidated=False, mask_and_scale=False,
                       decode_times=False, chunks=None)["water_temp_bottom"]

    ## GDAL: does this build accept the virtual chunk timestamps as-is?
    _plain = f"ICECHUNK:/vsicurl/{hy_url}/repo?tag=v1"
    def _gdal_array(dsn):
        ds = gdal.OpenEx(dsn, gdal.OF_MULTIDIM_RASTER)
        return ds, ds.GetRootGroup().OpenMDArrayFromFullname("/water_temp_bottom")
    _ds, _garr = _gdal_array(_plain)
    def _gdal_read(it):
        return _garr.ReadAsArray(array_start_idx=[it, int(hy_iy[0]), int(hy_ix[0])],
                                 count=[1, len(hy_iy), len(hy_ix)])
    try:
        _gdal_read(hy_its[16])
        hy_gdal_ts_ok = True
    except RuntimeError:
        hy_gdal_ts_ok = False
        _ds, _garr = _gdal_array(_plain + "&ignore-timestamp-etag=yes")

    hy_readers = {
        "Python icechunk + zarr": lambda it: _fill(_z[it, _y, _x]),
        "Python xarray": lambda it: _fill(_da.isel(time=it, lat=_y, lon=_x).values),
        "Python GDAL (osgeo, persistent handle)": lambda it: _fill(_gdal_read(it)),
    }
    hy_gdal_ts_ok
    return hy_gdal_ts_ok, hy_readers


@app.cell
def _(hy_its, hy_readers, run_series, summarise):
    ## GDAL is slow on this store: first 5 years only, scaled to 22 in the table
    hy_res = {name: run_series(f, hy_its[:5] if "GDAL" in name else hy_its)
              for name, f in hy_readers.items()}
    hy_tab = summarise(hy_res, "HYCOM")
    hy_tab
    return (hy_tab,)


@app.cell
def _(mo):
    mo.md(r"""
    ## ERA5 WeatherBench2: native, compressed chunks
    """)
    return


@app.cell
def _(icechunk, np, years, zarr):
    era_prefix = "v1/era5_weatherbench2"
    era_path = "1x721x1440/2m_temperature"
    era_store = icechunk.Repository.open(icechunk.s3_storage(
        bucket="icechunk-public-data", prefix=era_prefix, region="us-east-1", anonymous=True,
    )).readonly_session(branch="main").store

    era_lat = zarr.open_array(era_store, path="1x721x1440/latitude", mode="r")[:]
    era_lon = zarr.open_array(era_store, path="1x721x1440/longitude", mode="r")[:]
    ## hourly from 1959-01-01: the 0-based index is the number of hours
    era_its = [int((np.datetime64(f"{y}-07-15T12") - np.datetime64("1959-01-01T00")) / np.timedelta64(1, "h"))
               for y in years]
    _time = zarr.open_array(era_store, path="1x721x1440/time", mode="r")
    assert [int(_time[i]) for i in (era_its[0], era_its[-1])] == [era_its[0], era_its[-1]]
    era_iy = np.where((era_lat >= 57) & (era_lat <= 61))[0]
    era_ix = np.where((era_lon >= 187) & (era_lon <= 195))[0]
    (len(era_iy), len(era_ix))
    return era_its, era_ix, era_iy, era_path, era_prefix, era_store


@app.cell
def _(era_its, era_ix, era_iy, era_path, era_prefix, era_store, gdal, np, run_series, summarise, xr, zarr):
    _y = slice(int(era_iy[0]), int(era_iy[-1]) + 1)
    _x = slice(int(era_ix[0]), int(era_ix[-1]) + 1)
    _as = lambda a: np.asarray(a, dtype="float64").reshape(len(era_iy), len(era_ix))

    _z = zarr.open_array(era_store, path=era_path, mode="r")
    _da = xr.open_zarr(era_store, group="1x721x1440", consolidated=False,
                       decode_times=False, chunks=None)["2m_temperature"]
    _ds = gdal.OpenEx(f"ICECHUNK:/vsis3/icechunk-public-data/{era_prefix}/repo?branch=main",
                      gdal.OF_MULTIDIM_RASTER)
    _garr = _ds.GetRootGroup().OpenMDArrayFromFullname("/" + era_path)

    era_readers = {
        "Python icechunk + zarr": lambda it: _as(_z[it, _y, _x]),
        "Python xarray": lambda it: _as(_da.isel(time=it, latitude=_y, longitude=_x).values),
        "Python GDAL (osgeo, persistent handle)": lambda it: _as(_garr.ReadAsArray(
            array_start_idx=[it, int(era_iy[0]), int(era_ix[0])], count=[1, len(era_iy), len(era_ix)])),
    }
    era_res = {name: run_series(f, era_its) for name, f in era_readers.items()}
    era_tab = summarise(era_res, "ERA5")
    era_tab
    return (era_tab,)


@app.cell
def _(era_tab, hy_tab, pd):
    timings = pd.concat([hy_tab, era_tab], ignore_index=True)
    timings
    return (timings,)


@app.cell
def _(digest, gdal, host, hy_gdal_ts_ok, icechunk, json, np, os, platform, results_dir, run_id, save_results, timings, xr, zarr):
    import marimo as _mo
    provenance = {
        "run_id": run_id, "host": host, "language": "Python", "digest": digest,
        "python": platform.python_version(), "icechunk": icechunk.__version__,
        "zarr": zarr.__version__, "xarray": xr.__version__, "numpy": np.__version__,
        "gdal": gdal.VersionInfo("--version"), "marimo": _mo.__version__,
        "gdal_accepts_hycom_timestamps": hy_gdal_ts_ok,
    }
    if save_results:
        _dir = os.path.join(results_dir, run_id)
        os.makedirs(_dir, exist_ok=True)
        timings.to_csv(os.path.join(_dir, "timings-python.csv"), index=False)
        with open(os.path.join(_dir, "provenance-python.json"), "w") as _f:
            json.dump(provenance, _f, indent=2)
        saved = f"saved to {_dir}"
    else:
        saved = "not saved (set ICECHUNK_REPORT_SAVE=true, or run through render.sh)"
    _mo.md(f"**Run** `{run_id}`: {saved}.\n\n```\n{json.dumps(provenance, indent=2)}\n```")
    return


if __name__ == "__main__":
    app.run()
