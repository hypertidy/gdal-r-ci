#!/usr/bin/env python3
"""build-site.py MEASURE_DIR DATA_DIR SITE_DIR -- assemble the Pages site.

MEASURE_DIR  per-image JSON from inspect-image.py (this run)
DATA_DIR     persistent data branch checkout: history.jsonl is appended here;
             ghcr.json (backfill.py) and canary.json are read if present
SITE_DIR     output: index.html + data/*.json

The page is one self-contained HTML file (no external scripts or fonts);
the data is embedded, and also published alongside as JSON.
"""

import datetime
import glob
import html as html_lib
import json
import os
import shutil
import sys

ORDER = ["gdal-system", "gdal-r", "gdal-r-full", "gdal-r-python",
         "gdal-r-python-extras", "gdal-r-python-extras-rust", "gdal-r-mesh",
         "gdal-r-icechunk", "gdal-conda"]


def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def dup_families(census_side):
    if not census_side:
        return None
    fams = census_side.get("families") or {}
    return {k: v for k, v in fams.items() if len(v) > 1}


def compact(doc, run_meta):
    rep = doc.get("report") or {}
    cen = rep.get("census") or {}
    return {
        "date": doc.get("measured_at"),
        "run_id": run_meta.get("run_id"),
        "image": doc["image"],
        "tag": doc["tag"],
        "digest": doc.get("digest"),
        "size_bytes": doc.get("size_bytes"),
        "compressed_bytes": doc.get("compressed_bytes"),
        "layer_count": doc.get("layer_count"),
        "versions": rep.get("versions"),
        "du": rep.get("du"),
        "dup_py": sorted((dup_families(cen.get("python")) or {}).keys()),
        "dup_r": sorted((dup_families(cen.get("r")) or {}).keys()),
    }


def main(measure_dir, data_dir, site_dir):
    run_meta = {
        "run_id": os.environ.get("GITHUB_RUN_ID"),
        "run_url": "%s/%s/actions/runs/%s" % (
            os.environ.get("GITHUB_SERVER_URL", "https://github.com"),
            os.environ.get("GITHUB_REPOSITORY", "hypertidy/gdal-r-ci"),
            os.environ.get("GITHUB_RUN_ID", "")),
        "repo": os.environ.get("GITHUB_REPOSITORY", "hypertidy/gdal-r-ci"),
        "generated": datetime.datetime.now(datetime.timezone.utc)
                     .isoformat(timespec="seconds"),
    }

    docs = []
    for path in sorted(glob.glob(os.path.join(measure_dir, "*.json"))):
        d = load_json(path, None)
        if d and "image" in d:
            docs.append(d)
    docs.sort(key=lambda d: (ORDER.index(d["image"]) if d["image"] in ORDER
                             else 99, d["tag"] != "latest"))

    os.makedirs(data_dir, exist_ok=True)
    hist_path = os.path.join(data_dir, "history.jsonl")
    with open(hist_path, "a") as f:
        for d in docs:
            f.write(json.dumps(compact(d, run_meta), sort_keys=True) + "\n")
    history = []
    with open(hist_path) as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    history.append(json.loads(line))
                except ValueError:
                    pass

    ghcr = load_json(os.path.join(data_dir, "ghcr.json"), {})
    canary = load_json(os.path.join(data_dir, "canary.json"), {})

    os.makedirs(os.path.join(site_dir, "data"), exist_ok=True)
    for name, obj in (("latest.json", docs), ("ghcr.json", ghcr),
                      ("canary.json", canary)):
        with open(os.path.join(site_dir, "data", name), "w") as f:
            json.dump(obj, f, indent=1)
    shutil.copy(hist_path, os.path.join(site_dir, "data", "history.jsonl"))

    payload = {"meta": run_meta, "images": docs, "ghcr": ghcr,
               "history": history, "canary": canary, "order": ORDER}
    blob = json.dumps(payload, separators=(",", ":")).replace("</", "<\\/")
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "template.html")) as f:
        html = f.read()
    html = html.replace("/*__DATA__*/null", blob)
    os.makedirs(os.path.join(site_dir, "images"), exist_ok=True)
    with open(os.path.join(site_dir, "images", "index.html"), "w") as f:
        f.write(html)

    reports = copy_reports(site_dir)
    with open(os.path.join(HERE, "landing.html")) as f:
        landing = f.read()
    for key, value in (("__META__", landing_meta(run_meta)),
                       ("__IMAGES__", landing_images(docs)),
                       ("__REPORTS__", landing_reports(reports, run_meta["repo"])),
                       ("__DOCS__", landing_docs(run_meta["repo"])),
                       ("__REPO__", html_lib.escape(run_meta["repo"]))):
        landing = landing.replace(key, value)
    with open(os.path.join(site_dir, "index.html"), "w") as f:
        f.write(landing)
    print("site: %d images, %d history rows, %d ghcr series, %d report runs" % (
        len(docs), len(history), len(ghcr),
        sum(len(r["runs"]) for r in reports)))


# -- landing page ---------------------------------------------------------------

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# Reports published on the site: a folder of the repository with rendered,
# self-contained HTML in published/ and recorded runs in results/<run id>/.
REPORTS = [
    {
        "slug": "icechunk",
        "dir": "icechunk-report",
        "title": "Icechunk readers, R and Python",
        "blurb": ("The same region read from two public Icechunk repositories "
                  "(HYCOM, virtual chunks; ERA5, native chunks) through "
                  "tabularberg, icechunk-r, pizzarr, Python icechunk, zarr, "
                  "xarray and GDAL's Icechunk driver: do they agree, and how "
                  "long does each take?"),
        "pages": [("icechunk-readers.html", "R report (Quarto)"),
                  ("icechunk-readers-python.html", "Python notebook (marimo)")],
        "image": "gdal-r-icechunk:dev",
    },
]


def copy_reports(site_dir):
    """Copy each report's published pages and results; summarise its runs."""
    out = []
    for rep in REPORTS:
        src = os.path.join(ROOT, rep["dir"])
        dst = os.path.join(site_dir, "reports", rep["slug"])
        os.makedirs(dst, exist_ok=True)
        pages = []
        for name, label in rep["pages"]:
            path = os.path.join(src, "published", name)
            if os.path.exists(path):
                shutil.copy(path, os.path.join(dst, name))
                pages.append((name, label))
        runs = []
        results = os.path.join(src, "results")
        if os.path.isdir(results):
            shutil.copytree(results, os.path.join(dst, "results"), dirs_exist_ok=True)
            for run_id in sorted(os.listdir(results)):
                prov = load_json(os.path.join(results, run_id, "provenance.json"), None)
                if prov:
                    runs.append({"run_id": run_id, "gdal": prov.get("gdal"),
                                 "python": os.path.exists(os.path.join(
                                     results, run_id, "timings-python.csv"))})
        out.append(dict(rep, pages=pages, runs=runs))
    return out


def landing_meta(run_meta):
    s = "Generated %s" % html_lib.escape(run_meta["generated"] or "")
    if run_meta.get("run_id"):
        s += ' by <a href="%s">run %s</a>' % (html_lib.escape(run_meta["run_url"]),
                                              html_lib.escape(run_meta["run_id"]))
    return s + ' &middot; <a href="https://github.com/%s">%s</a>' % (
        html_lib.escape(run_meta["repo"]), html_lib.escape(run_meta["repo"]))


def landing_images(docs):
    if not docs:
        return '<p class="small">No images measured in this run.</p>'
    rows = []
    for d in docs:
        v = (d.get("report") or {}).get("versions") or {}
        size = d.get("compressed_bytes")
        rows.append("<tr><td>%s:%s</td><td>%s</td><td>%s</td><td>%s</td><td class=\"num\">%s</td></tr>" % (
            html_lib.escape(d["image"]), html_lib.escape(d["tag"]),
            html_lib.escape(str(v.get("gdal") or "")), html_lib.escape(str(v.get("r") or "")),
            html_lib.escape(str(v.get("python") or "")),
            "%.1f GB" % (size / 1e9) if size else ""))
    return ('<div class="scroll"><table><tr><th>image</th><th>GDAL</th><th>R</th>'
            '<th>Python</th><th class="num">download</th></tr>%s</table></div>' % "".join(rows))


def landing_reports(reports, repo):
    parts = []
    for rep in reports:
        links = " ".join('<a href="reports/%s/%s">%s</a>' % (
            rep["slug"], html_lib.escape(name), html_lib.escape(label))
            for name, label in rep["pages"])
        runs = rep["runs"]
        if runs:
            status = ('<span class="pill">%d recorded run%s</span> baseline <code>%s</code>, '
                      'latest <code>%s</code> (%s%s)' % (
                          len(runs), "" if len(runs) == 1 else "s",
                          html_lib.escape(runs[0]["run_id"]), html_lib.escape(runs[-1]["run_id"]),
                          html_lib.escape(runs[-1]["gdal"] or ""),
                          ", with Python" if runs[-1]["python"] else ""))
        else:
            status = "No runs recorded yet."
        parts.append(
            '<h3 style="margin: 12px 0 4px">%s</h3><p>%s</p><p class="links">%s'
            ' <a href="https://github.com/%s/tree/main/%s/results">results</a>'
            ' <a href="https://github.com/%s/tree/main/%s">source</a></p>'
            '<p class="small">%s Runs in <code>%s</code>.</p>' % (
                html_lib.escape(rep["title"]), html_lib.escape(rep["blurb"]),
                links or '<span class="small">not rendered yet</span>',
                html_lib.escape(repo), rep["dir"], html_lib.escape(repo), rep["dir"],
                status, html_lib.escape(rep["image"])))
    return "".join(parts)


def landing_docs(repo):
    items = []
    for path in sorted(glob.glob(os.path.join(ROOT, "docs", "*.md"))):
        title = os.path.basename(path)
        with open(path) as f:
            for line in f:
                if line.startswith("# "):
                    title = line[2:].strip()
                    break
        items.append('<li><a href="https://github.com/%s/blob/main/docs/%s">%s</a></li>' % (
            html_lib.escape(repo), html_lib.escape(os.path.basename(path)),
            html_lib.escape(title)))
    return "<ul>%s</ul>" % "".join(items) if items else '<p class="small">None yet.</p>'


if __name__ == "__main__":
    main(*sys.argv[1:4])
