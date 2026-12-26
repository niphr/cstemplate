"""Tests for the step of r-package.yml that checks the words in every article.

Usage: GATE_LIB=<library> python3 check_words.py
The library holds org at the commit that the workflow pins. Without GATE_LIB,
the test uses the default R library. It needs pandoc on the search path. It
reads the YAML, then extracts the step and runs it on small packages. Exit
status 1 means that a case failed.
"""
import hashlib, os, re, subprocess, sys, tempfile, yaml

HERE = os.path.dirname(os.path.abspath(__file__))
WORKFLOW = os.path.join(HERE, "../../.github/workflows/r-package.yml")
NAME = "Check the words in every article"
ORG = "bd30ce673ae3edebdbe339a901c2160013b95093"
# The step is the same text in pptemplate, cstemplate and rwtemplate, and so is
# this file. Change all three together.
SHA256 = "f61dd8e98baf4d62c2898ef8bc122cab6dbb54b56def6611c26dd4174b0e236a"

text = open(WORKFLOW).read()
workflow = yaml.safe_load(text)
job = workflow["jobs"]["static-checks"]
steps = job["steps"]
names = [s.get("name") for s in steps]
uses = [s.get("uses", "") for s in steps]
at = names.index(NAME) if NAME in names else None
step = steps[at] if at is not None else {"run": ""}
raw = re.search(rf"      - name: {NAME}\n(?:(?: {{8}}.*)?\n)*", text)
sha256 = hashlib.sha256(raw.group().strip().encode()).hexdigest() if raw else None
pandoc = next((i for i, u in enumerate(uses) if u == "r-lib/actions/setup-pandoc@v2"), None)
env = dict(os.environ)
env.setdefault("GATE_LIB", "")
installed = subprocess.run(
    ["Rscript", "-e", '.libPaths(c(Sys.getenv("GATE_LIB"), .libPaths()));'
     'cat(utils::packageDescription("org")$RemoteSha)'],
    env=env, capture_output=True, text=True).stdout

failed = total = 0


def report(ok, name, out):
    global failed, total
    total += 1
    failed += not ok
    print("ok  " if ok else "FAIL", name)
    if not ok:
        print(out)


# YAML loads the key `on` as True.
declared = workflow[True]["workflow_call"]["inputs"].get("word-limits")
report(at is not None, "yaml: the step is in static-checks", names)
report(at is not None and names[at - 1] == "Check the code lines in every code file",
       "yaml: the step follows the code lines", names)
report(step.get("if") == "${{ !cancelled() }}", "yaml: the step runs after a failed step", step.get("if"))
report(set(step) == {"name", "if", "env", "shell", "run"} and "continue-on-error" not in job
       and "if" not in job, "yaml: a failure of the step fails the job", list(step) + list(job))
report(step.get("env") == {"WORD_LIMITS": "${{ inputs.word-limits }}"},
       "yaml: the step gets word-limits, and no other input", step.get("env"))
report(declared is not None and (declared["type"], declared["default"]) == ("string", ""),
       "yaml: word-limits is an input", declared)
report(re.findall(r"raubreywhite/org@(\w+)", text) == [ORG], "yaml: the pinned commit of org", ORG)
report(installed == ORG, "the library holds the pinned org", installed)
report(pandoc is not None and uses[pandoc - 1].startswith("r-lib/actions/setup-r@")
       and steps[pandoc]["with"] == {"pandoc-version": "3.7.0.2"},
       "yaml: a fixed pandoc, directly after R", uses)
report(sha256 == SHA256, "yaml: the step is the same text in the three templates", sha256)


def words(n):
    return " ".join(["word"] * n) + "\n"


def cell(n):
    return "| a | b |\n|---|---|\n| short | " + words(n).strip() + " |\n"


A, B = "vignettes/a.Rmd", "inst/b.md"
OVER = "2501 words, and the limit is 2500"
CELL = "a table cell of 31 words, and the limit is 30. It starts with: word word"
ADVICE = "Split a long article, or shorten it."
NONE = "This package has no articles"
# name, files, word-limits, texts that the output MUST hold, number of faults
CASES = [
    ("a short article", {A: "# One\n\n" + words(5)}, "", [A + ": 6 words"], 0),
    ("an article at the limit", {A: words(2500)}, "", [A + ": 2500 words"], 0),
    ("an article over the limit", {A: words(2501)}, "", [f"{A}: {OVER}", ADVICE], 1),
    ("a cell at the limit", {A: cell(30)}, "", [A + ": 0 words"], 0),
    ("a cell over the limit", {A: cell(31)}, "", [f"{A}: {CELL}", "Shorten a long table cell."], 1),
    ("a long article with a long cell", {A: words(2501) + "\n" + cell(31)}, "",
     [f"{A}: {OVER}", f"{A}: {CELL}"], 2),
    ("a .qmd file", {"vignettes/a.qmd": words(2501)}, "", ["vignettes/a.qmd: " + OVER], 1),
    ("a .rmd file", {"vignettes/a.rmd": words(2501)}, "", ["vignettes/a.rmd: " + OVER], 1),
    ("a subfolder", {"vignettes/x/y/a.Rmd": words(2501)}, "", ["vignettes/x/y/a.Rmd: " + OVER], 1),
    ("a folder that starts with a dot", {"vignettes/.x/a.Rmd": words(2501)}, "", ["vignettes/.x/a.Rmd: " + OVER], 1),
    ("a file that starts with _", {"vignettes/_a.Rmd": words(2501)}, "", [NONE], 0),
    ("another file in vignettes/", {"vignettes/a.Rmd.orig": words(2501)}, "", [NONE], 0),
    ("no vignettes/", {}, "", [NONE], 0),
    ("every article and every fault", {A: words(2501), "vignettes/b.Rmd": words(2502), "vignettes/c.Rmd": words(3)},
     "", [f"{A}: {OVER}", "vignettes/b.Rmd: 2502 words, and", "vignettes/c.Rmd: 3 words"], 2),
    ("a file that org cannot read", {A: b"caf\xe9\n", "vignettes/b.Rmd": words(2501)}, "",
     [A + ":1: this line is not UTF-8", "vignettes/b.Rmd: " + OVER], 2),
    ("word-limits: at the limit", {B: words(5)}, B + ": 5", [NONE, B + ": 5 words"], 0),
    ("word-limits: over the limit", {A: words(1), B: words(6)}, f"\n  {B}: 5\n",
     [A + ": 1 words", B + ": 6 words, and the limit is 5"], 1),
    ("word-limits: a large limit", {B: words(100001)}, B + ": 100000", ["and the limit is 100000\n"], 1),
    ("word-limits: a long cell", {B: cell(31)}, B + ": 5", [B + ": 0 words"], 0),
    ("word-limits: no such file", {A: words(2501)}, B + ": 5",
     [f'"{B}: 5" names no file', f"{A}: {OVER}"], 2),
    ("word-limits: a folder", {B: words(1)}, "inst: 5", ['"inst: 5" names no file'], 1),
    ("word-limits: an article", {A: words(2501)}, A + ": 9000",
     [f'"{A}: 9000" names an article', f"{A}: {OVER}"], 2),
    ("word-limits: an article, other path", {A: words(1)}, f"./{A}: 9000", ["names an article"], 1),
    ("word-limits: twice", {B: words(6)}, f"{B}: 5\n./{B}: 9",
     [f'"./{B}: 9" names a file that has an entry', "the limit is 5"], 2),
    ("word-limits: no number", {B: words(1)}, B, [f'"{B}" is not <path>: <words>'], 1),
    ("word-limits: no whole number", {B: words(1)}, B + ": 5.5", [f'"{B}: 5.5" is not <path>: <words>'], 1),
]

for name, files, limits, want, faults in CASES:
    with tempfile.TemporaryDirectory() as t:
        d = t + "/demo"
        os.mkdir(d)
        for f, x in files.items():
            os.makedirs(os.path.dirname(f"{d}/{f}"), exist_ok=True)
            open(f"{d}/{f}", "wb").write(x if isinstance(x, bytes) else x.encode())
        open(t + "/step.R", "w").write(step["run"])
        r = subprocess.run(["Rscript", t + "/step.R"], cwd=d, env=dict(env, WORD_LIMITS=limits),
                           capture_output=True, text=True)
    out = r.stdout + r.stderr
    ok = all(w in out for w in want) and out.count("\n  ") == faults
    if faults:
        ok = ok and r.returncode != 0 and f"Faults in the word check: {faults}, listed" in r.stderr
    else:
        ok = ok and r.returncode == 0 and r.stderr == ""
    if not files:
        ok = ok and out.count("\n") == 1
    report(ok, name, f"exit status {r.returncode}\n{out}")
print(f"{total - failed} of {total} passed")
sys.exit(failed > 0)
