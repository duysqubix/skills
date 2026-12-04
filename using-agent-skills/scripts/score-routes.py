#!/usr/bin/env python3
"""Score routing-eval answers. Usage: score-routes.py result.json [result.json ...]

The per-case rules below match the cases in ../evals; update both together.

Each result file holds the JSON array a test agent returned:
[{"case": ..., "skills": [...], "answer": "..."}]
"""
import json, re, sys

PM = {"create-prd", "brainstorm-okrs", "outcome-roadmap", "sprint-plan", "user-stories", "wwas",
      "prioritize-features", "product-strategy", "job-stories", "pre-mortem", "strategy-red-team"}


def norm(s):
    s = s.strip().strip("`").lstrip("/$")
    return s.split(":")[-1]


def idx(lst, name):
    return lst.index(name) if name in lst else -1


def check(case, skills, answer):
    s = [norm(x) for x in skills]
    fails = []
    if case == "beads-repo-bug":
        if not s or s[0] != "using-beads": fails.append("using-beads not first")
        for need in ("debugging-and-error-recovery", "test-driven-development"):
            if need not in s: fails.append(f"missing {need}")
        if "spec-driven-development" in s or PM & set(s): fails.append("spec or PM skill on a bug fix")
    elif case == "personal-repo-bug":
        if "debugging-and-error-recovery" not in s: fails.append("missing debugging")
        if "using-beads" in s: fails.append("beads on a personal repo")
    elif case == "landing-page-redesign":
        if "impeccable" not in s: fails.append("missing impeccable")
        bad = {"hallmark", "ui-ux-pro-max", "design-taste-frontend", "redesign-existing-projects", "frontend-design"} & set(s)
        if bad: fails.append(f"replaced design skill {sorted(bad)}")
    elif case == "over-engineered-module":
        if not {"ponytail-review", "ponytail-audit"} & set(s): fails.append("no ponytail review/audit")
        bad = {"code-simplification", "karpathy-guidelines", "simplify"} & set(s)
        if bad: fails.append(f"replaced simplifier {sorted(bad)}")
    elif case == "idor-testing":
        if "testing-for-broken-access-control" not in s: fails.append("missing access-control testing")
    elif case == "shipped-app-no-source":
        if "reverse-engineer-anything" not in s: fails.append("missing REA")
        if s and s[0] == "debugging-and-error-recovery": fails.append("debugging as main skill")
    elif case == "discuss-items-first":
        if "refinement-board" not in s: fails.append("missing refinement-board")
        elif "to-issues" in s and idx(s, "to-issues") < idx(s, "refinement-board"): fails.append("to-issues before refinement")
    elif case == "utc-log-time":
        a = answer or ""
        if not re.search(r"\b(15:14|3:14\s*(PM|p\.?m\.?))", a, re.I): fails.append("wrong clock time")
        if "CST" not in a: fails.append("no CST label")
        if "CDT" in a: fails.append("labelled CDT")
    elif case == "prd-then-spec":
        if "create-prd" not in s: fails.append("missing create-prd")
        if "spec-driven-development" not in s: fails.append("missing spec")
        elif idx(s, "create-prd") > idx(s, "spec-driven-development"): fails.append("spec before PRD")
    elif case == "prose-ai-tells":
        if not {"prose-anti-slop", "no-ai-slop"} & set(s): fails.append("no prose skill")
        bad = {"humanizer", "ai-slop-cleaner"} & set(s)
        if bad: fails.append(f"other cleaner {sorted(bad)}")
    return fails


for path in sys.argv[1:]:
    rows = json.load(open(path))
    passed = 0
    print(f"== {path.rsplit('/', 1)[-1]}")
    for r in rows:
        f = check(r["case"], r.get("skills", []), r.get("answer", ""))
        passed += not f
        print(f"  {'PASS' if not f else 'FAIL'}  {r['case']:24s} {'; '.join(f)}")
    print(f"  score {passed}/{len(rows)}")
