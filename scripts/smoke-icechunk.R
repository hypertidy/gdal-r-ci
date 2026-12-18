#!/usr/bin/env Rscript
# smoke-icechunk.R
#
# Quick functional check for gdal-r-icechunk: one small repository, written
# by two different R bindings, read back through every route in the image.
#
#   writers: icechunk-r + pizzarr (branch main, tag v1)
#            tabularberg + pizzarr (branch tb)
#   readers: icechunk-r, tabularberg, pizzarr's zarrs IcechunkStore,
#            GDAL's Icechunk driver (gdalraster::mdim_read), and Python
#            icechunk + zarr through reticulate
#
# Every reader must return exactly the array that was written. Packages are
# not attached: icechunk and pizzarr both export a class named IcechunkStore.

msg <- function(...) message("-- ", ...)

stopifnot(
  "GDAL has the Icechunk driver" =
    "Icechunk" %in% gdalraster::gdal_formats()$short_name,
  "pizzarr was built with the icechunk feature" =
    "icechunk" %in% pizzarr::pizzarr_compiled_features()
)

x <- array(as.double(1:24), dim = c(2, 3, 4))
y <- x * 10
dir <- file.path(tempfile("smoke"), "smoke.icechunk")
dir.create(dirname(dir), recursive = TRUE)

check <- function(got, want, what) {
  if (!identical(dim(got), dim(want)) || !isTRUE(all(got == want))) {
    stop("gdal-r-icechunk smoke: ", what, " did not return the written array",
         call. = FALSE)
  }
  msg("ok  ", what)
}

add_array <- function(store, name, data) {
  root <- pizzarr::zarr_open_group(store, mode = "a", zarr_format = 3L)
  root$create_dataset(name, data = data, shape = dim(data),
                      chunks = c(1L, 3L, 4L), dtype = "<f8",
                      dimension_names = c("time", "lat", "lon"))
  invisible()
}
read_pz <- function(store, name) {
  pizzarr::zarr_open_array(store, path = name, mode = "r")$get_item("...")$data
}
# mdim_read() returns the values in GDAL order, fastest dimension first
# (gis$dim is c(lon, lat, time)); reverse to the Zarr order of the array
read_gdal <- function(query, name) {
  v <- gdalraster::mdim_read(paste0("ICECHUNK:", dir, "?", query), name)
  d <- attr(v, "gis")$dim
  aperm(array(as.vector(v), dim = d), rev(seq_along(d)))
}

# -- write with icechunk-r ----------------------------------------------------
repo <- icechunk::create_repository(icechunk::local_filesystem_storage(dir))
s <- repo$writable_session("main")
add_array(icechunk::as_pizzarr_store(s), "temp", x)
snap <- s$commit("smoke: temp, written by icechunk-r")
repo$create_tag("v1", snap)
msg("icechunk-r wrote main / v1 (", snap, ")")

# -- write with tabularberg, on a branch from v1 -----------------------------
tb <- tabularberg::ic_repo_open(dir)
tabularberg::ic_branch_create(tb, "tb", snap)
ts <- tabularberg::ic_session_writable(tb, "tb")
add_array(tabularberg::ic_pizzarr_store(ts), "temp10", y)
snap_tb <- tabularberg::ic_commit(ts, "smoke: temp10, written by tabularberg")
msg("tabularberg wrote branch tb (", snap_tb, ")")

# -- read everything back -----------------------------------------------------
check(read_pz(icechunk::as_pizzarr_store(repo$readonly_session(tag = "v1")), "temp"),
      x, "icechunk-r       reads v1/temp")
check(read_pz(icechunk::as_pizzarr_store(repo$readonly_session(branch = "tb")), "temp10"),
      y, "icechunk-r       reads tb/temp10")

check(read_pz(tabularberg::ic_pizzarr_store(tabularberg::ic_session_readonly(tb, tag = "v1")), "temp"),
      x, "tabularberg      reads v1/temp")

check(read_pz(pizzarr::IcechunkStore$new(dir, tag = "v1"), "temp"),
      x, "pizzarr (zarrs)  reads v1/temp")
check(read_pz(pizzarr::IcechunkStore$new(dir, branch = "tb"), "temp10"),
      y, "pizzarr (zarrs)  reads tb/temp10")

check(read_gdal("tag=v1", "temp"), x, "GDAL Icechunk    reads v1/temp")
check(read_gdal("branch=tb", "temp10"), y, "GDAL Icechunk    reads tb/temp10")

ic <- reticulate::import("icechunk")
zr <- reticulate::import("zarr")
np <- reticulate::import("numpy", convert = FALSE)
py_read <- function(session, name) {
  a <- zr$open_array(session$store, path = name, mode = "r")
  reticulate::py_to_r(np$asarray(a))
}
prepo <- ic$Repository$open(ic$local_filesystem_storage(dir))
check(py_read(prepo$readonly_session(tag = "v1"), "temp"),
      x, "Python icechunk  reads v1/temp")
check(py_read(prepo$readonly_session(branch = "tb"), "temp10"),
      y, "Python icechunk  reads tb/temp10")

msg("versions: icechunk-r ", utils::packageVersion("icechunk"),
    ", tabularberg ", utils::packageVersion("tabularberg"),
    ", pizzarr ", utils::packageVersion("pizzarr"),
    ", gdalraster ", utils::packageVersion("gdalraster"),
    ", Python icechunk ", ic$`__version__`,
    ", ", gdalraster::gdal_version()[1])
message("\ngdal-r-icechunk smoke test passed")
