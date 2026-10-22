#!/usr/bin/env python3
"""Mutation proofs. Break one thing in the shipped step, name the fixture that goes red.

A mutation that changes no fixture verdict pins nothing, and is reported as
UNPROVEN rather than quietly dropped.

Usage: mutations2.py [--workflow FILE] [--work DIR] [--real-docs DIR]
The arguments are those of harness2.py, which this script loads from its own
directory.
"""
import importlib.util
import io
import os
import shutil
import sys
import contextlib

spec = importlib.util.spec_from_file_location(
    "h2", os.path.join(os.path.dirname(os.path.abspath(__file__)), "harness2.py"))
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)
h.configure()

BODY = h.extract_step()

RM_LINE = ("rm -f docs/CLAUDE.html docs/CLAUDE.md docs/PROJECT.html docs/PROJECT.md \\\n"
           "  docs/AGENTS.html docs/AGENTS.md\n")
TEST_LINE = 'if [ ! -f docs/CLAUDE.html ]; then\n  echo "docs/CLAUDE.html is absent. pkgdown stopped generating it, so this"\n  echo "step is no longer doing what it was added for. Check whether the"\n  echo "five other file names below are still the right ones."\n  exit 1\nfi\n'
SITEMAP_GUARD = "if [ -f docs/sitemap.xml ]; then\n  sed -i \\\n"
SITEMAP_SED_AGENTS = "    -e '\\|<url><loc>[^<]*/AGENTS\\.[^<]*</loc></url>|d' \\\n"
SITEMAP_ASSERT = """\
if [ -f docs/sitemap.xml ] && grep -qE 'CLAUDE\\.|PROJECT\\.|AGENTS\\.' docs/sitemap.xml; then
  echo "docs/sitemap.xml still lists an agent instructions page:"
  grep -nE 'CLAUDE\\.|PROJECT\\.|AGENTS\\.' docs/sitemap.xml
  exit 1
fi
"""
ASSERT_GUARD = "if [ -f docs/sitemap.xml ] && grep -qE"
SEARCH_ASSERT = """\
if [ -n "$agent_indexed" ]; then
  echo "docs/search.json still indexes an agent instructions page:"
  echo "$agent_indexed"
  exit 1
fi
"""
FIND_BLOCK = """\
# This assertion catches any further extension that pkgdown emits.
left=$(find docs \\( -name 'CLAUDE.*' -o -name 'PROJECT.*' -o -name 'AGENTS.*' \\) -print)
if [ -n "$left" ]; then
  echo "These agent instruction files survive under docs/:"
  echo "$left"
  exit 1
fi
"""
PY_WRITE = '    with open(P, "w") as fh:\n        json.dump(kept, fh)\n'
PY_PREDICATE = (
    '    url = str(entry.get("path") or "").split("?")[0].split("#")[0]\n'
    '    return bool(AGENT.match(url.rsplit("/", 1)[-1]))\n'
)
PY_EXISTS = "if os.path.exists(P):\n"
PY_REGEX = 'AGENT = re.compile(r"^(CLAUDE|PROJECT|AGENTS)\\.")\n'
PY_CLOSE = "\nPY\n)\n"

PY_START = "agent_indexed=$(python3 - <<'PY'\n"

for name, frag in [("RM_LINE", RM_LINE), ("TEST_LINE", TEST_LINE),
                   ("SITEMAP_GUARD", SITEMAP_GUARD),
                   ("SITEMAP_SED_AGENTS", SITEMAP_SED_AGENTS),
                   ("SITEMAP_ASSERT", SITEMAP_ASSERT), ("ASSERT_GUARD", ASSERT_GUARD),
                   ("SEARCH_ASSERT", SEARCH_ASSERT),
                   ("FIND_BLOCK", FIND_BLOCK), ("PY_WRITE", PY_WRITE),
                   ("PY_PREDICATE", PY_PREDICATE), ("PY_EXISTS", PY_EXISTS),
                   ("PY_REGEX", PY_REGEX),
                   ("PY_CLOSE", PY_CLOSE), ("PY_START", PY_START)]:
    assert frag in BODY, "%s not found in the shipped step body" % name

i0 = BODY.index(PY_START)
i1 = BODY.index(PY_CLOSE) + len(PY_CLOSE)
PY_WHOLE = BODY[i0:i1]

MUTATIONS = [
    ("M1  remove docs/CLAUDE.md from the rm line",
     BODY.replace(RM_LINE, RM_LINE.replace(" docs/CLAUDE.md", ""))),
    ("M2  remove docs/PROJECT.md from the rm line",
     BODY.replace(RM_LINE, RM_LINE.replace(" docs/PROJECT.md", ""))),
    ("M3  remove the `test -f docs/CLAUDE.html` canary",
     BODY.replace(TEST_LINE, "")),
    ("M4  sitemap assertion written as a bare `! grep`, mid-script",
     BODY.replace(SITEMAP_ASSERT,
                  "! grep -qE 'CLAUDE\\.|PROJECT\\.|AGENTS\\.' docs/sitemap.xml\n")),
    ("M5  remove the final find assertion",
     BODY.replace(FIND_BLOCK, "")),
    ("M6  purge computes the kept list but never writes it",
     BODY.replace(PY_WRITE, "    pass\n")),
    ("M7  predicate matches the entry TEXT instead of its path",
     BODY.replace(PY_PREDICATE,
                  '    return bool(re.search(r"(CLAUDE|PROJECT)\\.", json.dumps(entry)))\n')),
    ("M8  remove the `os.path.exists` guard on docs/search.json",
     BODY.replace(PY_EXISTS, "if True:\n")),
    ("M9  swallow the python exit status with `|| true`",
     BODY.replace(PY_CLOSE, "\nPY\n) || true\n")),
    ("M10 remove the search.json block AND its assertion",
     BODY.replace(PY_WHOLE, "").replace(SEARCH_ASSERT, "")),
    ("M11 remove docs/AGENTS.html from the rm line",
     BODY.replace(RM_LINE, RM_LINE.replace(" docs/AGENTS.html", ""))),
    ("M12 remove docs/AGENTS.md from the rm line",
     BODY.replace(RM_LINE, RM_LINE.replace(" docs/AGENTS.md", ""))),
    ("M13 remove the AGENTS address from the sitemap sed",
     BODY.replace(SITEMAP_SED_AGENTS, "")),
    ("M14 remove AGENTS from the search.json predicate",
     BODY.replace(PY_REGEX, PY_REGEX.replace("|AGENTS", ""))),
    ("M15 remove AGENTS from the final find assertion",
     BODY.replace(FIND_BLOCK, FIND_BLOCK.replace(" -o -name 'AGENTS.*'", ""))),
    ("M16 run the sitemap sed when docs/sitemap.xml is absent",
     BODY.replace(SITEMAP_GUARD, SITEMAP_GUARD.replace("[ -f docs/sitemap.xml ]", "true"))),
    ("M17 grep the sitemap when docs/sitemap.xml is absent",
     BODY.replace(ASSERT_GUARD, "if grep -qE")),
]


def verdicts(body):
    """Run every fixture quietly, return {name: (got, want, ok)}."""
    out = {}
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        name, want, checks = h.REAL_FIXTURE
        d = h.build_real(os.path.join("mut", name))
        ok = h.one(body, name, d, want, checks, verbose=False)
        out[name] = ok
        for name, files, sitemap, search, want, checks in h.FIXTURES:
            d = h.build(os.path.join("mut", name), files, sitemap, search)
            out[name] = h.one(body, name, d, want, checks, verbose=False)
    return out


base = verdicts(BODY)
print("### BASELINE, shipped step body")
for k, ok in base.items():
    print("  %-38s %s" % (k, "PASS" if ok else "FAIL"))
assert all(base.values()), "baseline is not green, so no mutation proof is valid"
print()

unproven = []
for label, body in MUTATIONS:
    assert body != BODY, "%s changed nothing in the step body" % label
    v = verdicts(body)
    red = [k for k in v if not v[k]]
    print("### %s" % label)
    if not red:
        print("  UNPROVEN: no fixture changed verdict")
        unproven.append(label)
    else:
        print("  RED-FIXTURES: %s" % ", ".join(sorted(red)))
    print()

shutil.rmtree(os.path.join(h.ROOT, "mut"), ignore_errors=True)
print("MUTATIONS WITH NO RED FIXTURE: %d of %d" % (len(unproven), len(MUTATIONS)))
for u in unproven:
    print("  UNPROVEN: %s" % u)
sys.exit(0)
