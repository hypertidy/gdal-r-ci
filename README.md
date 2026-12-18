# gdal-r-ci

CI infrastructure for R (and Python) geospatial packages against bleeding-edge GDAL.

GDAL, PROJ, and GEOS are built from source on plain `ubuntu:26.04` with standard
symbols — no internal PROJ, no dual-library setup. This means full `R CMD check`
including `--as-cran` and PDF manual rendering works for all packages including
sf and terra, with no `--no-test-load` workarounds. The same chain produces a
single working environment for R-and-Python interop where reticulate, rasterio,
sf, terra, gdalraster, vapour, and the osgeo Python bindings all link the same
GDAL, the same PROJ, the same GEOS, and the same numpy ABI.

## Images

Nine images are published to GHCR. The first four publish `:latest` (release)
and `:dev` (GDAL HEAD) variants; the others publish `:latest` only.

| Image | Contents | Use for |
|-------|----------|---------|
| `ghcr.io/hypertidy/gdal-system` | GDAL + PROJ + GEOS + drivers + uv venv with numpy 2.x | Base for custom images |
| `ghcr.io/hypertidy/gdal-r` | + R + dev tooling + tinytex | R package development |
| `ghcr.io/hypertidy/gdal-r-full` | + gdalraster, sf, terra, vapour, gdalcubes | Package CI |
| `ghcr.io/hypertidy/gdal-r-python` | + rasterio, fiona, xarray, zarr, kerchunk, virtualizarr… | R/Python interop |
| `ghcr.io/hypertidy/gdal-r-python-extras` | + R kitchen sink (hypertidy stack, arrow, targets, dev tooling) | Workbench / interactive |
| `ghcr.io/hypertidy/gdal-r-python-extras-rust` | + Rust 1.86.0 (clippy, rustfmt, rust-analyzer, lld, cargo-nextest) | Rust + geospatial dev |
| `ghcr.io/hypertidy/gdal-r-esmf` | gdal-r-python-extras-rust + ESMF 8.9.1 (ESMF_RegridWeightGen), ESMPy, xESMF, TempestRemap | Regridding oracles |
| `ghcr.io/hypertidy/gdal-r-mesh` | gdal-r-full + wk (surface types), wkpool, cdtr, laridae, decido, RTriangle, SFCGAL + sfcgal, rgl, silicate, quadmesh, polymer | Meshes and triangulation |
| `ghcr.io/hypertidy/gdal-r-rstudio` | gdal-r-python-extras + RStudio Server on port 8787 | Browser IDE, local or on a LAN |
| `ghcr.io/hypertidy/gdal-r-icechunk` | gdal-r-python:dev + icechunk-r, tabularberg, pizzarr (IcechunkStore), zarr, with GDAL master's Icechunk driver (`:dev` only) | Icechunk from R, Python and GDAL |

```
gdal-system  →  gdal-r  →  gdal-r-full  →  gdal-r-python  →  gdal-r-python-extras  →  gdal-r-python-extras-rust
```

`gdal-r-mesh` is a side branch off `gdal-r-full:latest`; `gdal-r-esmf` is a
leaf off `gdal-r-python-extras-rust:latest`; `gdal-r-rstudio` is a leaf off
`gdal-r-python-extras:latest`; `gdal-r-icechunk` is a dev-only leaf off
`gdal-r-python:dev`.

The `:dev` variants track GDAL HEAD + latest released PROJ/GEOS, rebuilt daily —
these are the canary. The `:latest` variants track the latest releases of all
three, rebuilt weekly. `gdal-r-python-extras` and `gdal-r-python-extras-rust`
have no `:dev` variants by design; for bleeding-edge work, base on
`gdal-r-python:dev` directly and overlay packages via a writable `R_LIBS_USER`
mount at runtime.

### gdal-system

The base layer. Builds GEOS, PROJ, and GDAL from source against a single
`/usr/local`. Also creates the uv-managed Python venv at `/opt/gdal-py` with
numpy 2.x, *before* GDAL builds — so GDAL's Python bindings link against the
venv's numpy ABI from the start. This means every downstream layer inherits a
single, internally-consistent numpy 2.x environment with the osgeo bindings
correctly bound. The venv lives at every subsequent layer; downstream layers
just install packages into it.

### gdal-r-python

R-and-Python, not Python-only — the new name reflects that (renamed from
`gdal-python`). The venv inherited from `gdal-system` already contains numpy
and the osgeo bindings. This layer adds Python geospatial packages on top:
source-built and linking the system GDAL/PROJ/GEOS:
`rasterio`, `fiona`, `pyogrio`, `shapely`, `pyproj`, `geopandas`, `odc-geo`,
`rioxarray`. Everything else takes wheels. reticulate is installed and pinned
to `/opt/gdal-py/bin/python` via `RETICULATE_PYTHON`; `py_require()` calls
augment the existing venv rather than spawning ephemeral environments.

### gdal-r-python-extras

Adds the everyday-R kitchen sink on top of `gdal-r-python` via
[`scripts/install-extras.R`](scripts/install-extras.R). Spatial and hypertidy
CRAN packages are source-built; everything else takes Posit Public Package
Manager binaries. The set is curated rather than exhaustive — anything WIP or
rarely reached for stays out and is installed on demand into a writable overlay.

It also adds [xclim](https://xclim.readthedocs.io/) (climate indices on
xarray) to the `/opt/gdal-py` venv, with the numpy, xarray, dask and pyarrow
from `gdal-r-python` left as they are.

### gdal-r-python-extras-rust

Extends `gdal-r-python-extras` with a pinned Rust dev toolchain
([`docker/Dockerfile.extras-rust`](docker/Dockerfile.extras-rust)):

- Rust 1.86.0 via rustup, with `clippy`, `rustfmt`, and `rust-analyzer` components
- `lld` as the default linker (wired into `CARGO_HOME/config.toml`) — cuts
  incremental link times noticeably on large crates
- `cargo-nextest` for a faster, more informative test runner

The critical reason to extend `-extras` rather than a lighter base: GDAL, PROJ,
and GEOS are already present at `/usr/local` as the single source of truth.
Rust crates like `proj-sys` and `gdal-sys` will link against those via
`pkg-config` instead of doing their own bundled cmake builds — which means
`cargo build` skips a 10-minute compile step and, more importantly, rwarp's
PROJ is byte-for-byte the same PROJ that `gdalwarp` uses as an oracle.

Commit a `rust-toolchain.toml` pinning `1.86.0` in any project that consumes
this image. The image pre-caches the toolchain; the toml is the repo-side pin.
Drift becomes a `git diff`.

### gdal-r-esmf

A leaf off `gdal-r-python-extras-rust:latest` with the reference regridders
([`docker/Dockerfile.gdal-r-esmf`](docker/Dockerfile.gdal-r-esmf)), so one
container can build a Rust regridder, run `gdalwarp`, and compute the weights
both are compared against:

- ESMF 8.9.1, built from the release tarball (serial `mpiuni`, gfortran,
  NetCDF from apt) into `/opt/esmf`, with `ESMF_RegridWeightGen` and the other
  ESMF apps on `PATH` and `ESMFMKFILE=/opt/esmf/lib/esmf.mk`
- ESMPy from the same tarball, and xESMF 0.9.2, in the `/opt/gdal-py` venv
- TempestRemap 2.2.0 (`GenerateRLLMesh`, `GenerateOverlapMesh`,
  `GenerateOfflineMap`, ...) in `/usr/local/bin`

Every version is a build arg with a checksum. The build runs
[`scripts/smoke-esmf.py`](scripts/smoke-esmf.py): a small global
conservative map from xESMF, `ESMF_RegridWeightGen` and TempestRemap, each
of which must preserve a constant field.

```bash
docker run --rm -ti ghcr.io/hypertidy/gdal-r-esmf:latest
```

### gdal-r-mesh

A leaf off `gdal-r-full:latest` for mesh and triangulation work
([`docker/Dockerfile.gdal-r-mesh`](docker/Dockerfile.gdal-r-mesh)), with
the packages in [`config/r-packages-mesh.txt`](config/r-packages-mesh.txt):

- `wk` from the `read-surface-types` branch, which reads the simple features
  TIN, TRIANGLE and POLYHEDRALSURFACE types
  ([paleolimbot/wk#236](https://github.com/paleolimbot/wk/issues/236))
- `wkpool` from the `sf-surfaces` branch, with the TIN round-trip article
- `cdtr` (CDT), `laridae` (CGAL, via RcppCGAL headers), `decido` (earcut)
  and `RTriangle` (Triangle)
- the SFCGAL 2.3 C library, built from source into `/usr/local` because
  Ubuntu does not package 2.3, and its R binding
  [`sfcgal`](https://gitlab.com/dickoa/sfcgal) from GitLab; it needs
  sf >= 1.1.4, so this image replaces gdal-r-full's CRAN sf with sf from
  GitHub (built against the same GDAL, PROJ and GEOS) until 1.1-4 reaches
  CRAN
- `rgl`, with `RGL_USE_NULL=TRUE` set since containers have no display;
  save scenes with `htmlwidgets::saveWidget(rgl::rglwidget(), ...)`
- the mesh models `silicate`, `quadmesh` and `polymer`, and, if they
  install, `anglr` and `meshcore` (entries marked `?` in the package list are
  optional: a failure is logged in the build summary and the build goes on)

The R `geos` package is left out on purpose: it bundles its own GEOS
(libgeos), which would put a second GEOS beside the one in `/usr/local`.

Several entries are development branches, so the image tracks work in
progress; pin a digest when you need it fixed. The build runs
[`scripts/smoke-mesh.R`](scripts/smoke-mesh.R): a TIN read by wk in sfc,
WKB and WKT form, merged on a vertex pool, the four engines on a square
with a hole, an SFCGAL tessellation read back through wk into a pool, an
rgl scene on the null device, and the mesh models loading.

```bash
docker run --rm -ti ghcr.io/hypertidy/gdal-r-mesh:latest
```

### gdal-r-rstudio

A leaf off `gdal-r-python-extras:latest` that adds
[RStudio Server](https://posit.co/products/open-source/rstudio-server/)
([`docker/Dockerfile.gdal-r-rstudio`](docker/Dockerfile.gdal-r-rstudio)). It
is the workbench in a browser: the same R, Python venv and GDAL/PROJ/GEOS as
the image below it, with nothing changed in the chain. Everything runs inside
the container, so it works offline once the image is pulled.

```bash
docker run --rm -d --name rstudio \
    -p 127.0.0.1:8787:8787 \
    -e PASSWORD=choose-one \
    -v ~/work:/home/rstudio/work \
    ghcr.io/hypertidy/gdal-r-rstudio:latest
# then open http://localhost:8787 and sign in as rstudio
docker stop rstudio
```

- Sign in as `rstudio` with `PASSWORD`. Without `PASSWORD` a random one is
  generated and printed by `docker logs rstudio`. `-e DISABLE_AUTH=true`
  skips the sign-in page; only use it with the port bound to `127.0.0.1`.
- The login user has uid 1000, which is the first user on most Linux hosts
  and in WSL, so files written to a bind mount belong to you. Set
  `USERID`/`GROUPID` to match another uid, and `USER` for another name.
  `-e ROOT=true` gives the user passwordless sudo (for `apt-get`).
- The image's environment (`PATH` with the `/opt/gdal-py` venv and TinyTeX,
  `RETICULATE_PYTHON`, ...) and anything passed with `-e` is written into
  `Renviron.site` at start, so R sessions and the RStudio terminal see what a
  `docker run -ti ... bash` shell sees.
- Packages installed from RStudio go to the user's library in its home
  directory and are lost with the container. Mount a volume and set
  `R_LIBS_USER` to keep them (as the Compose `rstudio` service does, see
  [Docker Compose](#docker-compose)).
- `docker run --rm -ti ghcr.io/hypertidy/gdal-r-rstudio:latest bash` is a
  root shell as in the other images; the server only starts with the default
  command.

RStudio Server comes from Posit's `.deb` (the newest stable release at build
time; the weekly rebuild picks up new ones). It is not installed with
rocker's `install_rstudio.sh`, because those scripts bring the s6 init system
and expect R under `/usr/local/lib/R`, while this chain has the Debian layout
of the CRAN apt repo. To put RStudio Server on another image of the chain,
build the same Dockerfile with a different base:

```bash
docker build -f docker/Dockerfile.gdal-r-rstudio \
    --build-arg BASE_IMAGE=ghcr.io/hypertidy/gdal-r-full:latest \
    -t gdal-r-full-rstudio .
```

#### Serving others on a local network

RStudio Server is multi-user: each person signs in with their own account
and gets their own R session. Publish the port on all interfaces with
`-p 8787:8787` instead of `-p 127.0.0.1:8787:8787`, and add accounts in the
running container:

```bash
docker exec rstudio bash -c 'useradd -m -s /bin/bash -G staff alice && echo alice:her-password | chpasswd'
```

Accounts added this way go with the container; put the `useradd` lines in a
small script to recreate them. Each session is a full R process, so a laptop
serves a handful of people at most.

On Windows with Docker Engine inside WSL2, a published port is reachable at
`localhost` from Windows, but by default not from other machines, because
WSL2 sits behind NAT. Either turn on mirrored networking (`networkingMode=mirrored`
under `[wsl2]` in `%UserProfile%\.wslconfig`, then `wsl --shutdown`) or
forward the port with `netsh interface portproxy`, and allow TCP 8787 inbound
in the Windows firewall. A managed laptop may block one or more of these.
RStudio Server here speaks plain HTTP, so keep it to a trusted network.

### gdal-r-icechunk

A dev-only leaf off `gdal-r-python:dev` for [Icechunk](https://icechunk.io)
work ([`docker/Dockerfile.gdal-r-icechunk`](docker/Dockerfile.gdal-r-icechunk)).
It is on the GDAL master side because GDAL's read-only Icechunk driver
(`ICECHUNK:` prefix, multidimensional and classic raster) is new in 3.14.
The packages are in [`config/r-packages-icechunk.txt`](config/r-packages-icechunk.txt):

- `icechunk` (icechunk-r), the R package in the Icechunk repository
  (earth-mover/icechunk, `icechunk-r/` subdirectory)
- `tabularberg`: Icechunk as tables (DBI), byte references, virtual chunks
- `pizzarr` with `IcechunkStore`, built with `PIZZARR_FEATURES=s3,gcs,icechunk`
- `zarr`, the R-native Zarr reader

From the base it already has gdalraster (firelab/gdalraster main, with the
multidimensional API), reticulate, and Python `icechunk` and `zarr` in
`/opt/gdal-py`, so the same repository can be opened from R, GDAL and
Python in one container.

Several entries are development branches. The image follows the `:dev`
cascade and also rebuilds daily on the current `gdal-r-python:dev`. The build
workflow resolves each branch to a commit and passes the list in as a build
arg, so a daily build reinstalls the packages only when the base image or a
branch has moved. The list is kept in the image at
`/opt/gdal-r-icechunk-refs.txt`; pin a digest when you need it fixed.

The build runs [`scripts/smoke-icechunk.R`](scripts/smoke-icechunk.R): a
repository written by icechunk-r (branch `main`, tag `v1`) and by tabularberg
(branch `tb`), read back by icechunk-r, tabularberg, pizzarr's
`IcechunkStore`, GDAL (`gdalraster::mdim_read()`) and Python icechunk, each
of which must return the array that was written. `icechunk` and `pizzarr`
both export a class named `IcechunkStore`, so attach at most one of them or
use `::`.

```bash
docker run --rm -ti ghcr.io/hypertidy/gdal-r-icechunk:dev
```

## gdal-conda

The conda-forge counterpart to the chain, defined as a pixi workspace in
[`conda/`](conda/) and published as `ghcr.io/hypertidy/gdal-conda`:

| Tag | Environment | GDAL | R GDAL packages |
|-----|-------------|------|-----------------|
| `:latest` | `release` | conda-forge `libgdal` + plugins | conda-forge binaries (`r-sf`, `r-terra`, `r-gdalraster`); vapour from source |
| `:dev` | `dev` | `gdal-master` channel (GDAL's CI rebuilds the conda-forge recipe from master) | gdalraster, sf, terra, vapour from GitHub source |

Use it without Docker (Linux x86_64 and macOS arm64):

```bash
cd conda
pixi install -e release            # exact builds from pixi.lock
pixi run -e release install-r      # source-built R packages for that env
pixi run -e release smoke          # versions + one libgdal/libproj/libgeos_c
pixi shell -e release              # interactive
```

or the image:

```bash
docker run --rm -ti ghcr.io/hypertidy/gdal-conda:latest
```

Notes:

- R is 4.5 in the conda environments: conda-forge has r-base 4.6, but its R
  4.6 package migration has not run yet. The Docker chain uses R 4.6 from CRAN.
- The dev environment holds no conda-forge binaries that link GDAL. Those
  are pinned to the GDAL release they were built against; they load against
  master today only because master has not bumped the libgdal soname yet.
- Activation (GDAL_DATA, PROJ_DATA, UDUNITS2_XML_PATH, compiler variables,
  ...) is baked into the image: sourced via `BASH_ENV` for non-interactive
  bash such as GitHub Actions container steps, `/etc/bash.bashrc` for
  interactive shells, and the entrypoint for `docker run`.
- The canary ([`scheduled-canary.yml`](.github/workflows/scheduled-canary.yml))
  runs the same package/source/variant cells in both `gdal-r-full` and
  `gdal-conda`, and the conda cells again after every gdal-conda build. The
  image report includes both conda tags.

## Site

<https://hypertidy.github.io/gdal-r-ci/> is the landing page for what is built
here: the images (with how to start each one as a shell, JupyterLab, marimo or
RStudio Server), the image report, and cross-language reports that run in the
images and record their results over time:

| Page | What it is | Source |
|------|------------|--------|
| [Image report](https://hypertidy.github.io/gdal-r-ci/images/) | what is in each image, sizes, census, canary | [`report/`](report/) |
| [Icechunk readers, R and Python](https://hypertidy.github.io/gdal-r-ci/reports/icechunk/icechunk-readers.html) | one region read from two public Icechunk repositories through every R and Python route, checked and timed per run | [`icechunk-report/`](icechunk-report/) |

A report is a folder with its rendered pages in `published/` and its recorded
runs in `results/<run id>/`; [`report/build-site.py`](report/build-site.py)
lists the reports and copies both into the site.

### Image report

The [image report](https://hypertidy.github.io/gdal-r-ci/images/) shows, for every
image and tag: versions, compressed and on-disk size, where the bytes are, a
strip check, a shared-library census (one file per library family in a process
that loads the R and Python stacks together), the GDAL driver set, a
compressed-size history recovered from GHCR, and the latest canary results.
It is built by [`.github/workflows/report.yml`](.github/workflows/report.yml)
from the scripts in [`report/`](report/) after each cascade, weekly, and on
demand; history accumulates on the `report-data` branch.

## GDAL version tags

Besides the moving `:latest` and `:dev`, every image is tagged for the GDAL
release it contains:

| Tag | Points at |
|-----|-----------|
| `:gdal-X.Y.Z` | the newest build of that image with GDAL X.Y.Z |
| `:gdal-X.Y` | the newest build of that image with any GDAL X.Y.x |

```bash
# the last gdal-r-full built on GDAL 3.12 (3.12.4, May 2026)
docker run --rm -ti ghcr.io/hypertidy/gdal-r-full:gdal-3.12
```

Release builds are rebuilt weekly, so these tags keep moving while that GDAL
release is current. They pick up new R packages, apt updates and PROJ/GEOS
releases along the way. When the next GDAL release ships, release builds stop
containing the old one and its tags freeze. So `:gdal-3.12` *is* the final
3.12 build: no separate "final" marker is needed. `:dev` (GDAL master) gets no
version tag.

The version comes from the image itself. For the Docker chain that is the
`GDAL_VERSION` build arg in the image history, which every image built on
`gdal-system` inherits. For `gdal-conda` it is `libgdal-core` in
`conda/pixi.lock` at the image's revision, because the release environment
installs that lock exactly. Images that are rebuilt less often, such as
`gdal-r-python-extras-rust` and `gdal-r-esmf`, only carry tags for the GDAL
releases they were actually built on.

[`build-scripts/gdal-tags.py`](build-scripts/gdal-tags.py) reconciles the tags
against the whole registry. It lists every package version, including untagged
ones back to the first push, finds the newest build for each release and
re-points only the tags that differ. [`gdal-tags.yml`](.github/workflows/gdal-tags.yml)
runs it after every successful build and weekly. A manual run without `write`
only prints the plan table, with each tag marked `current` or `final`. Because
every run starts from the registry, a missed or failed run is repaired by the
next one, and the same job backfilled the history.

## Quick start

```bash
# Interactive R session with latest stable GDAL
docker run --rm -ti ghcr.io/hypertidy/gdal-r-full:latest

# Interactive R + Python (reticulate works out of the box)
docker run --rm -ti ghcr.io/hypertidy/gdal-r-python:latest

# Full workbench (R kitchen sink + Python)
docker run --rm -ti ghcr.io/hypertidy/gdal-r-python-extras:latest

# Check version alignment
docker run --rm ghcr.io/hypertidy/gdal-r-full:latest \
    Rscript /opt/scripts/check-r-versions.R

# Run R CMD check on a local package
docker run --rm -v $(pwd):/pkg ghcr.io/hypertidy/gdal-r-full:latest \
    Rscript -e 'rcmdcheck::rcmdcheck("/pkg", args = "--as-cran")'
```

All images use `CMD ["bash"]` so `docker run -ti` lands you in a shell with the
full toolchain on `PATH`. R, Python, and CLI tools are all available
interactively without picking a host language up front. A short banner prints
on entry showing the GDAL/PROJ/GEOS/R/Python versions baked into that specific
image; the banner links back to the relevant section of this README.

See [docs/rcmd-check-notes.md](docs/rcmd-check-notes.md) for check args and
per-package notes (extra deps needed for sf, terra, etc).

## Docker Compose

[`compose.yaml`](compose.yaml) is the `docker run` invocations above written
down as a file: image, mounts, environment and ports in one place. Nothing in
the images needs Compose; it saves retyping the flags and gives a project a
setup that anyone can reproduce. Copy the file into a project directory and
run from there:

```bash
# Interactive shell (R, Python, GDAL CLI) with the directory mounted at /work
docker compose run --rm gdal

# One-off command
docker compose run --rm gdal Rscript -e 'sf::sf_extSoftVersion()'

# JupyterLab on http://127.0.0.1:8888 (the URL with its token is in the log)
docker compose up jupyter

# RStudio Server on http://127.0.0.1:8787 (user rstudio; password from
# RSTUDIO_PASSWORD, or printed in the log if unset)
docker compose up rstudio

# Refresh the image
docker compose pull
```

The shell is started with `run`, not `up`. Compose is built around
long-running services, and these images have none of their own (their command
is `bash`), so `run --rm` gives a container for one session that is removed on
exit. The `gdal` service carries a profile so that a bare `docker compose up`
starts only JupyterLab and `docker compose down` stops it again.

The default image is `gdal-r-python-extras:latest`. Set `GDAL_IMAGE` and
`GDAL_TAG` in the environment, or in a `.env` file next to `compose.yaml`, to
use another:

```bash
GDAL_IMAGE=gdal-r-full GDAL_TAG=gdal-3.12 docker compose run --rm gdal
```

What the file sets up:

- The project directory is bind-mounted at `/work`, which is also the working
  directory.
- A named volume `r-overlay` is mounted at `/opt/r-overlay` and set as
  `R_LIBS_USER`, so R packages installed at runtime persist across runs (see
  [Overlaying packages at runtime](#overlaying-packages-at-runtime)). Volumes
  are per project: Compose prefixes the name with the directory name.
- Containers run as root, so files written to `/work` are root-owned on the
  host. Uncomment `user:` in the file to write as yourself; see
  [File ownership](#file-ownership).
- JupyterLab is published on the Docker host's loopback interface only. Set
  `JUPYTER_PORT` to move it off 8888. To reach it from another machine, tunnel
  with `ssh -L 8888:localhost:8888 <host>`.

### Notebooks and IDEs

JupyterLab, JupyterHub and marimo are installed in `gdal-r-python` and every
image built on it (`gdal-r-python-extras`, `gdal-r-python-extras-rust`,
`gdal-r-esmf`). The only Jupyter kernel is Python; there is no R kernel
(IRkernel is not installed). `gdal-system`, `gdal-r`, `gdal-r-full`,
`gdal-r-mesh` and `gdal-conda` have no notebook server, so the `jupyter`
service fails to start with those.

RStudio Server is in `gdal-r-rstudio` only (see
[gdal-r-rstudio](#gdal-r-rstudio)); use the Compose `rstudio` service for it.
`jupyter-rsession-proxy` is installed in the Jupyter images, but it only
launches an RStudio Server that is already present, so it does nothing in
them.

## Reusable workflow for package CI

Add to your package's `.github/workflows/`:

```yaml
name: Check against GDAL latest

on:
  schedule:
    - cron: '0 3 * * 0'
  workflow_dispatch:

jobs:
  gdal-check:
    uses: hypertidy/gdal-r-ci/.github/workflows/check-gdal-release.yml@main
```

This runs `R CMD check` against both `:latest` and `:dev` images. A failure in
`:dev` only means an upstream GDAL API change that hasn't reached a release yet —
file it upstream, not against your package.

## Scheduled canary checks

Core packages are tested fortnightly against both release and dev images:

- [gdalraster](https://github.com/firelab/gdalraster) — primary test target
- [sf](https://github.com/r-spatial/sf)
- [terra](https://github.com/rspatial/terra)
- [vapour](https://github.com/hypertidy/vapour)
- [gdalcubes](https://github.com/appelmar/gdalcubes)

Failures open issues automatically in this repo.

## GDAL CI watch

A separate read-only watcher follows OSGeo/gdal's own master CI every 3 hours.
When a job there goes red, it opens an issue in this repo with the error
sites, the package versions that changed since the last green run, where
GDAL's CI installs those packages, and any open GDAL PRs that may already
fix it. It writes nothing to OSGeo/gdal and mentions no one there. Details in
[docs/gdal-ci-watch.md](docs/gdal-ci-watch.md).

A companion script, run by hand, looks back over GDAL's pull request CI and
measures what each job catches: how many failures a pull request inherits
from master, and how much a reduced set of jobs would still catch. Method and
results in [docs/gdal-ci-history.md](docs/gdal-ci-history.md).

## Package lists

Package contents are explicit — no kitchen sink in the CI-contractual layers.

- [`config/r-packages-base.txt`](config/r-packages-base.txt) — base R dev tooling in `gdal-r`
- [`config/r-packages-required.txt`](config/r-packages-required.txt) — required geo packages in `gdal-r-full` (build fails if these fail, for `:latest` only)
- [`config/r-packages-optional.txt`](config/r-packages-optional.txt) — optional geo packages in `gdal-r-full` (failures logged, build continues)
- [`scripts/install-extras.R`](scripts/install-extras.R) — full curated R set installed in `gdal-r-python-extras` (CRAN spatial, hypertidy stack, AAD pipelines, arrow/duckdb/targets, dev tooling)

For `:dev`, failures in required packages are logged but don't fail the build —
gdalraster failing against GDAL master is canary information worth publishing
as an image, not a reason to withhold the optional packages too.

## Why build from source?

The `osgeo/gdal` images build PROJ with renamed symbols (`-DPROJ_RENAME_SYMBOLS`)
so GDAL can use a bleeding-edge internal PROJ without disturbing the system PROJ.
This creates two PROJs in one container. R packages that link PROJ directly (sf,
terra) use the system PROJ; packages that go through GDAL's headers (gdalraster,
vapour) report GDAL's internal PROJ version. When objects cross the boundary the
process crashes — this is
[GDAL issue #13777](https://github.com/OSGeo/gdal/issues/13777).

We build GDAL ourselves against a single system PROJ at `/usr/local`, so there is
one `libproj.so` and everything links it. Full `R CMD check` works for all packages.

Spatialite is also built from source — the apt package is compiled against the
system GEOS (3.14.1 on 26.04), and its headers at `/usr/include/geos_c.h` conflict
with our `/usr/local/include/geos_c.h`. Building spatialite against our GEOS
keeps the entire stack at one consistent version.

See [docs/library-alignment.md](docs/library-alignment.md) for full details.

### Base image and build args

The chain is based on Ubuntu 26.04 (resolute), which brings current format
libraries (HDF5 1.14, netCDF 4.9.3, poppler 26), Python 3.14, gcc 15 and
CMake 4. Two build args on `gdal-system` exist for rollback and fallback:

- `UBUNTU_VERSION` (default `26.04`): `24.04` rebuilds the chain on noble.
- `ARROW_SOURCE` (default `apache`): the Apache Arrow apt repo. `ubuntu` uses
  the distro's own Arrow packages instead (23.x on 26.04).
  `gdal-r-python`'s pyarrow pin follows `pkg-config`, so either works.

`scripts/install-extras.R` picks the Posit Package Manager binary repo from
the image's codename and falls back to PPM's source mirror if there is no
binary index for it (override with `PPM_URL`).

## One library, one ABI

Three classes of duplicate-library bug have surfaced and been closed in this
chain. They have different specifics but share a structure:

| Bug | Cause | Fix |
|-----|-------|-----|
| Dual PROJ | osgeo/gdal images embed PROJ with renamed symbols | Single `/usr/local` PROJ; build GDAL against it |
| Dual GDAL | pak's `pkg_install()` resolves R packages' GDAL sysreq via apt | `options(pkg.sysreqs = FALSE)` — apt is forbidden, /usr/local satisfies |
| Dual numpy | apt's python3-numpy is 1.x; venv installs 2.x; osgeo bindings linked against 1.x | Venv created in gdal-system; numpy 2.x installed *before* GDAL bindings build |

Each had the same structural shape: two libraries claiming to be the same
library, in one process, with code linked against either one randomly.
The solution is always the same in shape — pick one source of truth, rebuild
everything against it, eliminate the alternatives. Whether it's `/usr/local`
for system libs, `pkg.sysreqs=FALSE` for pak, or the up-front venv for numpy,
the principle is identity-not-shadowing.

## GEOS version capping

The release build caps GEOS to a version known to work with the resolved GDAL
release. GDAL 3.12.x was tested against GEOS ≤ 3.13.x; using GEOS 3.14.x with
GDAL 3.12.x introduces undefined symbols at runtime. `build-scripts/get-versions.sh`
handles this automatically — see the comments in that file for the cap table.

For `:dev`, GDAL is always `master` but PROJ and GEOS use the latest releases
(not their `main` branches). We're testing GDAL API changes, not PROJ/GEOS dev,
and keeping PROJ/GEOS at releases ensures R packages can actually build.

## Build hygiene

A few patterns make rebuilds fast and image sizes manageable:

- **Single-numpy-ABI from layer 1.** The Python venv at `/opt/gdal-py` is
  created in `gdal-system` with numpy 2.x installed *before* GDAL builds. GDAL's
  Python bindings link against this numpy from the start. Every downstream layer
  inherits the same venv; no `--system-site-packages`, no post-hoc rebuilds, no
  ABI ambiguity.
- **uv with BuildKit cache mounts.** `--mount=type=cache,target=/root/.cache/uv`
  keeps wheels out of image layers entirely. Cold builds populate the cache;
  warm rebuilds finish in minutes. uv is the only pip-shaped tool in the chain
  — no apt python3-pip, no `--break-system-packages` shenanigans.
- **`PYTHONDONTWRITEBYTECODE=1`** plus a `__pycache__` sweep at the end of every
  install RUN. Avoids hundreds of MB of `.pyc` accumulation across layers.
- **Source vs binary policy is explicit.** Spatial Python packages that link
  GDAL/PROJ/GEOS are `--no-binary`; everything else takes wheels. Spatial R
  packages and hypertidy CRAN are installed via `pak::pkg_install("...?source")`
  with `pkg.sysreqs = FALSE`; everything else takes PPM binaries.
- **CMake unity build** for GDAL halves compile time on the cmake step.
- **Strip in the same layer that installs.** C/C++ libraries are installed with
  `cmake --install --strip` / `make install-strip`, and R package shared objects
  are stripped by [`scripts/strip-r-libs.sh`](scripts/strip-r-libs.sh) at the end
  of the same `RUN` that installed them. A strip in a later `RUN` would copy
  every touched file up into a new layer and make the image bigger, not smaller.
- **Minimal Rust profile** in gdal-system (rustc, cargo, rust-std only).

## Local development

For iterating on Dockerfile or build-script changes without burning CI minutes,
[`test/local-test.sh`](test/local-test.sh) builds `gdal-system` locally and runs
sanity checks on the result. Cache-friendly: subsequent runs reuse layers up to
the first changed line. On a 32-core machine the first build is around 15
minutes; warm rebuilds for changes near the bottom of the Dockerfile are
seconds.

```bash
bash test/local-test.sh                  # release variant
bash test/local-test.sh dev              # dev variant
NCPUS=16 bash test/local-test.sh         # cap parallelism
```

To debug a failing build interactively, comment out the failing RUN step
temporarily, build to that point, then drop in:

```bash
docker run -ti --rm -v $(pwd)/build-scripts:/build-scripts \
    gdal-system:local bash
```

The `-v` mount lets you edit the build scripts on the host while iterating
inside the container.

## Ongoing maintenance

The infrastructure is designed to run itself:

- `build-gdal-system.yml` runs weekly for release, daily for dev
- Each image only rebuilds if its upstream digest changed, using
  `repository_dispatch` to cascade through
  `gdal-system → gdal-r → gdal-r-full → gdal-r-python → gdal-r-python-extras
  → gdal-r-python-extras-rust → gdal-r-esmf`
- The cascade from `gdal-r-python-extras` on only fires for the release
  variant, since those images have no `:dev` tag
- `scheduled-canary.yml` runs fortnightly, opens issues on failure
- `gdal-tags.yml` keeps the `:gdal-X.Y[.Z]` tags in step with the registry
  after every build (see [GDAL version tags](#gdal-version-tags))

When something needs human attention:

- **`:dev` fails, `:latest` passes** — upstream GDAL API change. File issue
  against the package (e.g. terra's `gdal_algs.cpp` on `CSLConstList` type
  changes; gdalcubes's parallel signature changes).
- **`:latest` fails** — regression in a released GDAL. Rare and urgent. Check
  the canary logs to identify whether it's a package, GDAL, or our build
  infrastructure.
- **Both fail** — probably our infrastructure. Check the build logs for the
  system layer, run `no_cache: true` rebuild if needed.
- **Version alignment warning** — should never happen on `:latest` (build-time
  check is strict). On `:dev` it's logged and expected during upstream
  transitions. Note: GDAL on `:dev` may report a version label like `3.13.0dev`
  via `gdal-config` and `3.13.0beta2` via `GDALVersionInfo` — the alignment
  script normalises both to `3.13.0` so cosmetic suffix differences don't
  trigger false alarms.
- **Suggests-related test or example failures** in canary results that don't
  match a GDAL story — these are real bugs in the canaried packages, surfaced
  by the deliberately-Suggests-minimal canary environment. File upstream.
  The canary's narrowness is itself a feature; see
  [`docs/r-cmd-check-suggests-and-ordering.md`](docs/r-cmd-check-suggests-and-ordering.md).

### Forcing a full rebuild

If something looks stale, trigger `build-gdal-system.yml` manually with
`no_cache: true, variant: both`. The `CACHE_DATE` ARG guarantees cache busting
for the system layer; downstream GHA caches fall through automatically since
their base image digest will have changed.

### Overlaying packages at runtime

`gdal-r-python-extras` is curated, not exhaustive. For packages that aren't
baked — anything WIP, or just one-off experiments — install into a writable
library at runtime instead of rebuilding the image:

```bash
docker run --rm -ti \
  -v $HOME/R-overlay:/opt/r-overlay \
  -e R_LIBS_USER=/opt/r-overlay \
  ghcr.io/hypertidy/gdal-r-python-extras:latest
```

Inside, `pak::pkg_install("hypertidy/zaro", lib = "/opt/r-overlay")` installs to
the bind-mounted directory, which persists across container runs. The same
pattern works on Singularity without bind-mounts because `$HOME` is writable
by default. Use the writable-overlay path for hypertidy WIP packages
(`zaro`, `shearwater`, `cloudcache`, `ndr`, `gdalcheck`) where rebuild cadence
matters more than discoverability.

For Python packages, `uv pip install --python /opt/gdal-py/bin/python <pkg>`
adds to the inherited venv. Inside R, `reticulate::py_require("<pkg>")` does
the same via reticulate's bridge — `RETICULATE_PYTHON` is pinned so additions
land in `/opt/gdal-py`, not in an ephemeral venv.

## Host VM + container workflow for Rust projects

The recommended pattern for interactive Rust development against this image is
a clean split: the **host VM** is the pantry (credentials, raad conventions,
data acquisition, anything that touches the outside world); the **container** is
the clean room (build, warp, validate, produce artefacts). The host filesystem
enters the container as a bind mount; nothing else crosses the boundary
unintentionally.

### Basic invocation

From your project directory on the host VM:

```bash
cd ~/rwarp-reentry
docker run --rm -ti \
  -v "$(pwd)":/work -w /work \
  ghcr.io/hypertidy/gdal-r-python-extras-rust:latest
```

The project source is live-edited on the host; `cargo build`, `cargo nextest
run`, and `gdalwarp` cross-checks run inside the container against the
image's GDAL/PROJ/GEOS stack.

### Persisting the build cache

With `--rm`, anything not bind-mounted evaporates on exit — including
`target/` and the crates.io registry. Named volumes fix this without
touching the host:

```bash
docker run --rm -ti \
  -v "$(pwd)":/work -w /work \
  -v rwarp-target:/work/target \
  -v cargo-cache:/opt/cargo/registry \
  ghcr.io/hypertidy/gdal-r-python-extras-rust:latest
```

`rwarp-target` overlays on top of the bind mount at `/work/target`, so
incremental builds survive `--rm` without ever appearing on the host.
Host builds (if any) and container builds can never contaminate each
other's fingerprints — `CARGO_TARGET_DIR` on the host is irrelevant
inside the container, and the volumes are container-local by definition.

### File ownership

Docker runs as root by default. Anything written to `/work` lands on
your VM owned by root. Two options — pick one early, retrofitting is
tedious:

1. Add `-u $(id -u):$(id -g)` to run as your UID. You may need to
   `docker run --rm -u 0 -v rwarp-target:/work/target <image> chown -R
   <uid>:<gid> /work/target` once to fix the named volume ownership.
2. Accept root-in-container and keep outputs in a dedicated `out/`
   directory that you `chown -R` on the host as needed.

### Pinning the image by digest

For work that produces figures or artefacts you want to be reproducible
months later, pin the image digest rather than `:latest`:

```bash
# get the current digest
docker inspect --format='{{index .RepoDigests 0}}' \
  ghcr.io/hypertidy/gdal-r-python-extras-rust:latest

# use in Makefile / justfile
IMAGE := ghcr.io/hypertidy/gdal-r-python-extras-rust@sha256:<digest>
```

A discipline worth adopting from day one: have artefact-producing
`make`/`just` recipes echo the image digest plus the full command line
into a sidecar `.txt` next to each output. "Which GDAL and which rwarp
made this figure" then has a mechanical answer.

## Related

- [firelab/gdalraster](https://github.com/firelab/gdalraster) — primary test target
- [r-spatial/sf](https://github.com/r-spatial/sf)
- [rspatial/terra](https://github.com/rspatial/terra)
- [hypertidy/vapour](https://github.com/hypertidy/vapour)
- [appelmar/gdalcubes](https://github.com/appelmar/gdalcubes)
- [mdsumner/gdalcheck](https://github.com/mdsumner/gdalcheck) — reverse dependency checking built on these images

## License

MIT
