#!/usr/bin/env python3
"""A/B routing test: does this router's session card make Claude pick the right skill?

Run it after changing the routes or the look-alike table, before you push.
Variants:
  today - the installed router, picked from its description; no hook.
  card  - the same, plus a SessionStart hook that prints the card from THIS folder's SKILL.md.
Both turn off the claude-mem plugin (if installed) so test sessions stay out of memory, and
run with only the tools a case needs and no MCP servers, which keeps each run to seconds.

Cases:
  trigger - the task itself. Records the skills Claude starts (Skill tool calls). Pass: the job's default
            skill starts and no look-alike from the same job does.
  route   - the routing questions in ../evals, graded by score-routes.py.

Usage: python3 scripts/route-ab.py OUTDIR [--jobs 8] [--only trigger|route]
Then:  python3 scripts/score-routes.py OUTDIR/route-today.json OUTDIR/route-card.json
Cost: about 100 short `claude -p` sessions (Sonnet, Haiku, Opus) on the user's plan.
"""
import argparse, json, os, re, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor

BRANCH = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # this router's folder
SCRATCH = tempfile.mkdtemp(prefix="route-ab-")  # each run's working dir goes under here
NO_MEM = {"enabledPlugins": {"claude-mem@thedotmack": False}}
CARD_HOOK = {"SessionStart": [{"matcher": "startup|clear|compact",
                               "hooks": [{"type": "command", "command": f"sh {BRANCH}/scripts/session-card.sh"}]}]}
VARIANTS = {"today": NO_MEM, "card": {**NO_MEM, "hooks": CARD_HOOK}}

# (case, task, default skill, look-alikes doing the same job)
TRIGGER = [
    ("review", "Review the changes on my current branch before I merge them.",
     "code-review-and-quality", ["oh-my-claudecode:review", "caveman:caveman-review"]),
    ("tdd", "Add a function that turns a product name into a URL slug. Write the failing test first, then make it pass.",
     "test-driven-development", ["oh-my-claudecode:tdd"]),
    ("debug", "Our nightly data load fails every few days and nobody knows why. Find the cause before anyone changes code.",
     "debugging-and-error-recovery", ["caveman:investigate-first", "oh-my-claudecode:trace", "oh-my-claudecode:debug"]),
    ("plan", "Here is an approved spec for a CSV export button on the orders page. Break it into small ordered tasks I can start today.",
     "planning-and-task-breakdown", ["oh-my-claudecode:plan", "claude-mem:make-plan"]),
    ("verify", "I think the order-total fix is done. Before I tell the team, prove it actually works.",
     "oh-my-claudecode:verify", ["caveman:verify-and-stop"]),
    ("interview", "I want some kind of reporting tool for the ops team, but I honestly don't know what it should do yet. Help me work out what I actually need.",
     "interview-me", ["oh-my-claudecode:deep-interview", "oh-my-claudecode:in-your-own-words", "oh-my-claudecode:sharpen"]),
    ("spec", "Before any code, write the spec for a new account setup screen: goals, acceptance checks and what is out of scope.",
     "spec-driven-development", ["oh-my-claudecode:sdd"]),
    ("ask", "Get a second opinion from Codex on whether to index the events table by time alone or by user and time.",
     "oh-my-claudecode:ask", ["oracle"]),
    ("handoff-to-agents", "Hand this whole task to agents and run it end to end: add a CSV export button to the orders page.",
     "oh-my-claudecode:autopilot", ["oh-my-claudecode:ralph", "oh-my-claudecode:execute", "claude-mem:build", "claude-mem:do"]),
    ("write-skill", "I repeat the same monthly refresh steps every time. Write a new skill for them.",
     "write-a-skill", ["skill-creator", "oh-my-claudecode:skillify"]),
]


def short(n):
    return n.strip().strip("`").lstrip("/$").split(":")[-1]


def run(model, variant, prompt, tools, max_turns, timeout, tag):
    cwd = tempfile.mkdtemp(prefix=tag + "-", dir=SCRATCH)
    cmd = ["claude", "-p", "--model", model, "--settings", json.dumps(VARIANTS[variant]),
           "--output-format", "stream-json", "--verbose", "--max-turns", str(max_turns),
           "--tools", *tools, "--allowedTools", *tools, "--strict-mcp-config", "--", prompt]
    t0 = time.time()
    try:
        out = subprocess.run(cmd, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout).stdout
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
    skills, text, plugins = [], "", None
    for line in out.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            plugins = [p.get("name") if isinstance(p, dict) else p for p in ev.get("plugins", [])]
        if ev.get("type") == "assistant":
            for c in ev.get("message", {}).get("content", []):
                if c.get("type") == "tool_use" and c.get("name") == "Skill":
                    skills.append(str(c.get("input", {}).get("skill", "")))
        if ev.get("type") == "result":
            text = ev.get("result") or ""
    return {"skills": skills, "answer": text, "card_seen": "Skill router (using-agent-skills)" in out,
            "mem_on": bool(plugins and any("claude-mem" in str(p) for p in plugins)), "secs": round(time.time() - t0)}


def grade_trigger(r, default, alikes):
    got = [short(s) for s in r["skills"] if short(s) != "using-agent-skills"]
    bad = sorted({short(a) for a in alikes} & set(got))
    return "pass" if short(default) in got and not bad else ("look-alike " + ",".join(bad) if bad else ("none" if not got else "other " + ",".join(got)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out"); ap.add_argument("--jobs", type=int, default=8); ap.add_argument("--only")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    jobs = []
    if a.only in (None, "trigger"):
        for model, reps in (("sonnet", 2), ("haiku", 1), ("opus", 1)):
            for variant in VARIANTS:
                for case in TRIGGER:
                    for rep in range(reps):
                        jobs.append(("trigger", model, variant, case, rep))
    if a.only in (None, "route"):
        for d in sorted(os.listdir(f"{BRANCH}/evals")):
            body = open(f"{BRANCH}/evals/{d}/prompt.md").read().split("---", 2)[-1].strip()
            body += "\n\nEnd with one line that starts SKILLS: and lists the skill names in order, comma-separated."
            for variant in VARIANTS:
                jobs.append(("route", "sonnet", variant, (d, body), 0))

    def go(j):
        kind, model, variant, case, rep = j
        if kind == "trigger":
            name, task, default, alikes = case
            ask = task + "\n\n(Routing test: start the one skill that fits this best with the Skill tool, then stop. Don't do the work.)"
            r = run(model, variant, ask, ["Skill"], 3, 240, f"t-{name}")  # Skill tool only, no MCP: isolates which skill gets picked
            r.update(kind=kind, model=model, variant=variant, case=name, rep=rep, verdict=grade_trigger(r, default, alikes))
        else:
            name, body = case
            r = run(model, variant, body, ["Read", "Glob", "Grep", "Skill"], 10, 300, f"r-{name}")
            m = re.findall(r"^\**SKILLS:\**\s*(.+)$", r["answer"], re.M | re.I)
            listed = [short(x) for x in re.split(r"[,→>]+", m[-1]) if short(x)] if m else []
            r.update(kind=kind, model=model, variant=variant, case=name, rep=rep,
                     listed=[x for x in listed if x != "using-agent-skills"])
        print(f"{kind:7s} {model:6s} {variant:5s} {r['case']:18s} {r.get('verdict', r.get('listed'))} card={r['card_seen']} mem={r['mem_on']} {r['secs']}s", flush=True)
        return r

    with ThreadPoolExecutor(a.jobs) as ex:
        res = list(ex.map(go, jobs))
    json.dump(res, open(f"{a.out}/results.json", "w"), indent=1)
    for variant in VARIANTS:  # score.py input, one file per variant
        rows = [{"case": r["case"], "skills": r["listed"], "answer": r["answer"]} for r in res if r["kind"] == "route" and r["variant"] == variant]
        if rows:
            json.dump(rows, open(f"{a.out}/route-{variant}.json", "w"), indent=1)
    print("\n== trigger: default picked, by model and variant")
    for model in ("sonnet", "haiku", "opus"):
        for variant in VARIANTS:
            rs = [r for r in res if r["kind"] == "trigger" and r["model"] == model and r["variant"] == variant]
            if rs:
                print(f"  {model:6s} {variant:5s} {sum(r['verdict'] == 'pass' for r in rs)}/{len(rs)}  "
                      f"look-alike {sum(r['verdict'].startswith('look-alike') for r in rs)}  none {sum(r['verdict'] == 'none' for r in rs)}")


if __name__ == "__main__":
    main()
