"""Tests for the lint step in r-package.yml: the complexity check, code that
never runs, and code in comments.

Usage: python3 check_r6.py [path to r-package.yml]
It extracts the step from the YAML and runs it on small files. It needs lintr
and cyclocomp in the R library. Exit status 1 means that a case failed.
"""
import os, subprocess, sys, tempfile, yaml

HERE = os.path.dirname(os.path.abspath(__file__))
WORKFLOW = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    HERE, "../../.github/workflows/r-package.yml")
steps = yaml.safe_load(open(WORKFLOW))["jobs"]["static-checks"]["steps"]
BODY = next(s["run"] for s in steps if s.get("name") == "Lint every code file")


def fn(ifs, indent="      "):
    """A function with complexity ifs + 1."""
    body = "".join(f"{indent}if (x > {i}) {{\n{indent}  x <- x + 1\n{indent}}}\n" for i in range(ifs))
    return f"function(x) {{\n{body}{indent}return(x)\n{indent[2:]}}}"


def cls(head="A <- R6::R6Class", tail="", **sections):
    parts = ['  "A"'] + [
        f"  {s} = list(\n" + ",\n".join(f"    {n} = {f}" for n, f in ms) + "\n  )"
        for s, ms in sections.items()]
    return f"{head}(\n" + ",\n".join(parts) + tail + "\n)\n"


many = [(f"m{i}", fn(3)) for i in range(20)]
# name, code, text that the output MUST hold (None: the step MUST pass)
CASES = [
    ("many simple methods", cls(public=many, private=many), None),
    ("method at the limit", cls(public=[("m", fn(14))]), None),
    ("public method over", cls(public=many + [("big", fn(15))]), "method big() from 16"),
    ("private method over", cls(public=many, private=[("big", fn(15))]), "method big() from 16"),
    ("active binding over", cls(active=[("big", fn(15))]), "method big() from 16"),
    ("R6Class without R6::", cls(head="A <- R6Class", public=[("big", fn(15))]), "method big() from 16"),
    ("assignment with =", cls(head="A = R6::R6Class", public=many + [("big", fn(15))]), "method big() from 16"),
    ("line of the method", "\n\n" + cls(public=[("a", "1"), ("big", fn(15))]), "R/a.R:7 "),
    ("code outside the methods", cls(public=[("a", "local({\n" + "if (y) y <- 1\n" * 16 + "})")]),
     "outside its methods"),
    ("section that is not a list", cls(tail=",\n  private = c(list(big = " + fn(15) + "))"), "outside its methods"),
    ("$set() method over", 'A$set("public", "big", ' + fn(15) + ")\n", "from 16"),
    ("ordinary function over", "f <- " + fn(15) + "\n", "from 16"),
    ("code after return()", "f <- function() {\n  return(1)\n  g()\n}\n", "R/a.R:3 "),
    ("code after stop()", "f <- function() {\n  stop('x', call. = FALSE)\n  return(1)\n}\n", "R/a.R:3 "),
    ("code after break", "f <- function() {\n  for (i in 1) {\n    break\n    g()\n  }\n  return(1)\n}\n", "R/a.R:4 "),
    ("stop() as the last arm of switch()",
     "f <- function(x) {\n  return(switch(\n    x,\n    a = 1,\n    stop('x', call. = FALSE)\n  ))\n}\n", None),
    ("comment after return()", "f <- function() {\n  return(1) # one\n  # the end\n}\n", None),
    ("5 lines of code in comments", "# x <- 1\n" * 5 + "y <- 1\n", "commented_code_linter"),
    ("4 lines of code in comments", "# x <- 1\n" * 4 + "y <- 1\n", None),
    ("code in comments, in two blocks", "# x <- 1\n" * 3 + "y <- 1\n" + "# x <- 1\n" * 3 + "z <- 1\n", None),
    ("ordinary function at the limit", "f <- " + fn(14) + "\n", None),
]

failed = 0
for name, code, want in CASES:
    with tempfile.TemporaryDirectory() as d:
        os.mkdir(f"{d}/R")
        open(f"{d}/R/a.R", "w").write(code)
        open(f"{d}/files", "w").write("R/a.R\n")
        open(f"{d}/step.R", "w").write(BODY)
        env = dict(os.environ, CODE_FILES=f"{d}/files", MAX_CYCLOCOMP="15",
                   LINT_ALLOWLIST="", UNDESIRABLE_FUNCTIONS="")
        env.setdefault("GATE_LIB", "")
        r = subprocess.run(["Rscript", "step.R"], cwd=d, env=env, capture_output=True, text=True)
    out = r.stdout + r.stderr
    ok = (r.returncode == 0 and "No findings" in out) if want is None else (
        r.returncode != 0 and want in out)
    failed += not ok
    print("ok  " if ok else "FAIL", name)
    if not ok:
        print(out)
print(f"{len(CASES) - failed} of {len(CASES)} passed")
sys.exit(failed > 0)
