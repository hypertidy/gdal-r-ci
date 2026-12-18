#!/usr/bin/env Rscript
# install-icechunk.R
#
# Icechunk packages installed on top of gdal-r-python:dev to produce
# gdal-r-icechunk. Reads /tmp/r-packages-icechunk.txt in order; see that
# file for the entry forms. Entries prefixed with "?" are optional.
#
# GitHub entries are installed with remotes and upgrade = "never", so the
# GDAL-linked packages already in the base image (gdalraster, sf, terra, ...)
# are kept. A GitHub ref is always installed even if a CRAN or r-universe
# version of the same package is present (pizzarr is the case that matters:
# the base image has the r-universe build without the icechunk feature).

options(
  Ncpus = max(1L, parallel::detectCores() - 1L),
  repos = c(CRAN = Sys.getenv("CRAN_URL", "https://cloud.r-project.org"))
)

entries <- readLines("/tmp/r-packages-icechunk.txt")
entries <- trimws(entries[!grepl("^#", entries) & nchar(trimws(entries)) > 0])

optional <- startsWith(entries, "?")
entries <- sub("^\\?", "", entries)

# "pkg=spec" names the package explicitly; otherwise it is the last path
# component of the spec without its ref
has_name <- grepl("^[A-Za-z][A-Za-z0-9.]*=", entries)
specs <- ifelse(has_name, sub("^[^=]*=", "", entries), entries)
names <- ifelse(has_name, sub("=.*$", "", entries),
                sub("@.*$", "", sub("^.*/", "", specs)))

install_one <- function(spec, name) {
  if (grepl("/", spec)) {
    remotes::install_github(spec, upgrade = "never", build_vignettes = FALSE,
                            force = TRUE)
  } else {
    install.packages(spec, type = "source")
  }
  requireNamespace(name, quietly = TRUE)
}

ok <- logical(length(specs))
for (i in seq_along(specs)) {
  message(strrep("=", 60))
  message("ICECHUNK: ", names[i], " <- ", specs[i], if (optional[i]) " (optional)")
  message(strrep("=", 60))
  ok[i] <- tryCatch(install_one(specs[i], names[i]), error = function(e) {
    message("FAILED: ", conditionMessage(e))
    FALSE
  })
  if (!ok[i] && !optional[i]) {
    stop("gdal-r-icechunk: ", specs[i], " did not install", call. = FALSE)
  }
}

message()
message(strrep("=", 60))
message("Icechunk package summary:")
for (i in seq_along(specs)) {
  if (!ok[i]) {
    message(sprintf("  %-12s FAILED (optional)", names[i]))
    next
  }
  d <- utils::packageDescription(names[i])
  ref <- if (!is.null(d$RemoteSha)) {
    sprintf("%s@%s", d$RemoteRef %||% "HEAD", substr(d$RemoteSha, 1, 7))
  } else {
    "CRAN"
  }
  message(sprintf("  %-12s %-12s %s", names[i], d$Version, ref))
}
