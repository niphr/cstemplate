"""Tests for two steps of r-package.yml: the functions that the documentation
names, and the pkgdown configuration.

Usage: python3 check_docs.py
It extracts the first step from the YAML and runs it on a small package. It
clones the package SIBLING from GitHub. For the second step it runs
pkgdown::check_pkgdown(), the last line of that step, with the installed
pkgdown. Exit status 1 means that a case failed.
"""
import os, subprocess, sys, tempfile, yaml

HERE = os.path.dirname(os.path.abspath(__file__))
WORKFLOW = os.path.join(HERE, "../../.github/workflows/r-package.yml")
steps = yaml.safe_load(open(WORKFLOW))["jobs"]["static-checks"]["steps"]
body = {s.get("name"): s.get("run") for s in steps}
DOCS = body["Check the functions that the documentation names"]
SITE = body["Check the pkgdown configuration"].strip().split("\n")[-1]
assert SITE == 'pkgdown::check_pkgdown(".")'

# A package of the family, an export, a dataset (or None) and a deleted function.
SIBLING, EXPORT, DATASET, GONE = "cstime", "date_to_isoyear_c", "dates_by_isoyearweek", "isoyear_n"

# step, name, README line, code, topics in the reference index, text that the
# output MUST hold (None: the step MUST pass)
CASES = [
    (DOCS, "own export", "`csdemo::f()`", "", "f", None),
    (DOCS, "a name that ends a sentence", "Use csdemo::f.", "", "f", None),
    (DOCS, "a prefix without a name", "Each call has the prefix csdemo::.", "", "f", None),
    (DOCS, "own dataset", "`csdemo::shapes`", "", "f", None),
    (DOCS, "sibling export", f"`{SIBLING}::{EXPORT}()`", "", "f", None),
    (DOCS, "sibling dataset", f"`{SIBLING}::{DATASET or EXPORT}`", "", "f", None),
    (DOCS, "another package", "`csv::read()`", "", "f", None),
    (DOCS, "an internal function with :::", "`csdemo:::hidden()`", "", "f", None),
    (DOCS, "deleted own function", "`csdemo::gone()`", "", "f", "README.md:1  csdemo::gone"),
    (DOCS, "deleted sibling function", f"`{SIBLING}::{GONE}()`", "", "f", f"{SIBLING}::{GONE}"),
    (DOCS, "in a comment", "", "# csdemo::gone()\n", "f", "R/a.R:1  csdemo::gone"),
    (DOCS, "in a string", "", 'g <- "\ncsdemo::gone()"\n', "f", "R/a.R:2  csdemo::gone"),
    (SITE, "complete index", "", "", "f", None),
    (SITE, "topic not in the index", "", "", "other", "missing from index"),
]

failed = 0
for step, name, readme, code, topic, want in CASES:
    with tempfile.TemporaryDirectory() as t:
        d = f"{t}/csdemo"
        for sub in ("R", "man", "data"):
            os.makedirs(f"{d}/{sub}")
        rd = "\\name{%s}\\alias{%s}\\title{T}\\description{D}\n"
        files = {
            "DESCRIPTION": "Package: csdemo\nTitle: Demo\nVersion: 1.0\nDescription: Demo.\nLicense: MIT\nURL: https://example.org\n",
            "NAMESPACE": "export(f)\n",
            "README.md": readme + "\n",
            "R/a.R": code + "f <- function() return(1)\n",
            "data/shapes.rda": "",
            "man/f.Rd": rd % ("f", "f"),
            "_pkgdown.yml": f"url: https://example.org\nreference:\n- title: All\n  contents: [{topic}]\n",
            "code-files.txt": "R/a.R\n",
            "step.R": step,
        }
        if topic == "other":
            files["man/other.Rd"] = rd % ("other", "other")
        for f, x in files.items():
            open(f"{d}/{f}", "w").write(x)
        env = dict(os.environ, CODE_FILES="code-files.txt", GIT_TERMINAL_PROMPT="0")
        r = subprocess.run(["Rscript", "step.R"], cwd=d, env=env, capture_output=True, text=True)
    out = r.stdout + r.stderr
    ok = r.returncode == 0 if want is None else (r.returncode != 0 and want in out)
    failed += not ok
    print("ok  " if ok else "FAIL", name)
    if not ok:
        print(out)
print(f"{len(CASES) - failed} of {len(CASES)} passed")
sys.exit(failed > 0)
