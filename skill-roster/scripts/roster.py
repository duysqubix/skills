#!/usr/bin/env python3
"""Skill Roster data: take stock of the skills installed for Claude Code, list what needs text, build the page.

  roster.py prepare [--session FILE] [--days N]  inventory, use counts and todo.json (about 15 s)
  roster.py check FILE...                         check writer output before build
  roster.py build                                 merge text/*.json into the cache, write page/
  roster.py state key=value ...                   remember the artifact (slug, url, version, title)

State lives in ~/.claude/skill-roster (or $SKILL_ROSTER_HOME), never in the skill folder:
library updates replace that folder wholesale.
"""
import collections, datetime, glob, hashlib, html, json, os, re, sys, time

H = os.path.expanduser("~")
ST = os.environ.get("SKILL_ROSTER_HOME") or os.path.join(H, ".claude", "skill-roster")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOBS = "plan design build check ship debug data write product security memory agents tools setup".split()
TEXT = ("job", "when", "scenario", "prompt", "card")
LIMIT = {"when": 32, "scenario": 46, "prompt": 45, "card": 9}


def read(path, default):
    try:
        return json.load(open(path, encoding="utf8")) if os.path.exists(path) else default
    except ValueError as e:
        sys.exit(f"cannot read {path}: {e}")


def save(name, data, **kw):
    p = os.path.join(ST, name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf8") as f:
        json.dump(data, f, ensure_ascii=False, **kw)


def front(path):
    """(description, person-only flag) from a SKILL.md front matter."""
    t = open(path, encoding="utf8", errors="replace").read().replace("\r\n", "\n")
    m = re.match(r"---\n(.*?)\n---", t, re.S)
    f = m.group(1) if m else ""
    d = re.search(r"^description:\s*(.*?)(?=^\w[\w-]*:|\Z)", f, re.S | re.M)
    desc = re.sub(r"\s+", " ", d.group(1)).strip().strip("\"'>|").strip() if d else ""
    return desc, bool(re.search(r"^disable-model-invocation:\s*true", f, re.M))


def skill_dirs(base):
    return sorted(d for d in os.listdir(base) if os.path.isfile(os.path.join(base, d, "SKILL.md"))) if os.path.isdir(base) else []


def collect():
    """Every user-level skill: library (linked or skipped), claude.ai, enabled plugins, built-ins."""
    rows, C = {}, os.path.join(H, ".claude", "skills")
    # Skipped skills stay in the library installer's target folder, which also holds this skill.
    libs = [d for d in (os.environ.get("AGENTS_SKILLS_DIR"), os.path.dirname(os.path.realpath(HERE)), os.path.join(H, ".agents", "skills")) if d]

    def add(id_, cmd, source, status, desc):
        if id_ in rows:
            return print(f"  left out a second skill named {id_} ({source})")
        start, desc = f"Use the {id_} skill" if status == "skipped" else cmd, desc[:1200]
        rows[id_] = dict(id=id_, cmd=cmd, start=start, source=source, status=status, desc=desc,
                         hash=hashlib.sha1(f"{start}\n{desc}".encode()).hexdigest()[:12])

    for n in skill_dirs(C):
        desc, typed = front(os.path.join(C, n, "SKILL.md"))
        add(n, "/" + n, "library", "typed" if typed else "menu", desc)
    skip = os.path.join(C, ".skip")  # library skills kept out of Claude's menu; a person asks for them by name
    for n in [l.split("#")[0].strip() for l in open(skip, encoding="utf8")] if os.path.exists(skip) else []:
        f = next((os.path.join(d, n, "SKILL.md") for d in libs if n and os.path.isfile(os.path.join(d, n, "SKILL.md"))), None)
        if f:
            add(n, "", "library", "skipped", front(f)[0])
    for m in sorted(glob.glob(os.path.join(C, "synced", "*", "manifest.json"))):
        for s in read(m, {}).get("skills", []):
            add(s["name"] if s["name"] not in rows else "anthropic-skills:" + s["name"],
                "/anthropic-skills:" + s["name"], "claude.ai", "menu", s.get("description", ""))
    on = read(os.path.join(H, ".claude", "settings.json"), {}).get("enabledPlugins", {})
    installed = read(os.path.join(H, ".claude", "plugins", "installed_plugins.json"), {}).get("plugins", {})
    for key in sorted(k for k, v in on.items() if v):
        inst = [i for i in installed.get(key) or [] if isinstance(i, dict) and i.get("installPath")]
        inst = [i for i in inst if i.get("scope") == "user"] or inst
        if not inst:
            continue
        name, base = key.split("@")[0], os.path.join(inst[0]["installPath"], "skills")
        for n in skill_dirs(base):
            desc, typed = front(os.path.join(base, n, "SKILL.md"))
            add(f"{name}:{n}", f"/{name}:{n}", name, "typed" if typed else "menu", desc)
    # Built into Claude Code, so not on disk: the shipped list plus any the run added to builtins.json.
    for b in read(os.path.join(HERE, "assets", "builtins.json"), []) + read(os.path.join(ST, "builtins.json"), []):
        if not (isinstance(b, dict) and b.get("id") and b.get("desc")):
            print(f"  left out a built-in without an id and a desc: {b}")
            continue
        add(b["id"], b.get("cmd") or "/" + b["id"], "built-in", "typed" if b.get("typed") else "menu", b["desc"])
    return rows


def uses(days):
    """Skill tool calls and typed /commands in this machine's session logs over the last `days` days."""
    cut, c = time.time() - days * 86400, collections.Counter()
    pats = (re.compile(rb'"name":"Skill","input":\{"skill":"([^"]+)"'), re.compile(rb"<command-name>/([^<]+)</command-name>"))
    for f in glob.glob(os.path.join(H, ".claude", "projects", "**", "*.jsonl"), recursive=True):
        try:
            if os.path.getmtime(f) < cut:
                continue
            with open(f, "rb") as fh:
                data = fh.read()
        except OSError:
            continue
        for p in pats:
            c.update(m.decode("utf8", "replace") for m in p.findall(data))
    return c


def stars(rows, text):
    """Start-here picks: the two most-used skills in each of the first five jobs, plus three from the rest."""
    def top(keep, n):
        return [r["id"] for r in sorted(rows, key=lambda r: (-r["uses"], r["id"])) if keep(text.get(r["id"], {}).get("job"))][:n]
    return {i for j in JOBS[:5] for i in top(lambda x, j=j: x == j, 2)} | set(top(lambda x: x in JOBS[5:], 3))


def fresh(by, cache):
    return {i: e for i, e in cache.items() if i in by and e.get("hash") == by[i]["hash"]}


def prepare(opts):
    days = int(opts.get("--days", 120))
    for f in glob.glob(os.path.join(ST, "text", "*.json")):  # a new run starts clean; text from an earlier run is redone
        os.remove(f)
        print(f"  cleared unmerged {f}")
    by = collect()
    rows, c = list(by.values()), uses(days)
    for r in rows:
        key = r["cmd"].lstrip("/")
        r["uses"] = c[r["id"]] + (c[key] if key and key != r["id"] else 0)
    cache = read(os.path.join(ST, "cache.json"), {})
    ok = fresh(by, cache)
    todo = [dict(id=r["id"], start=r["start"], typed=r["status"] == "typed", source=r["source"], need="all", desc=r["desc"])
            for r in rows if r["id"] not in ok]
    todo += [dict(id=i, start=by[i]["start"], job=ok[i]["job"], when=ok[i]["when"], need="card")
             for i in sorted(stars(rows, ok)) if not ok[i].get("card")]
    save("inventory.json", dict(built=datetime.date.today().isoformat(), days=days, rows=rows))
    save("todo.json", todo, indent=1)
    src = collections.Counter(r["source"] for r in rows)
    print(f"{len(rows)} skills:", ", ".join(f"{k} {v}" for k, v in src.most_common()))
    print(f"needs text: {sum(t['id'] not in cache for t in todo)} new, {sum(t['need'] == 'all' and t['id'] in cache for t in todo)} changed;"
          f" card line only: {sum(t['need'] == 'card' for t in todo)}; removed: {sorted(set(cache) - set(by)) or 'none'}")
    print(f"used in {days} days: {sum(1 for r in rows if r['uses'])} skills; todo list: {os.path.join(ST, 'todo.json')}")
    if "--session" in opts:  # names from the running session's own skill list, to notice new built-ins
        seen = {l.strip().split(" (")[0] for l in open(os.path.expanduser(opts["--session"]), encoding="utf8") if l.strip()}
        known = set(by) | {r["cmd"].lstrip("/") for r in rows}
        print("in your skill list but not found here:", sorted(seen - known) or "none")
        print("built-ins missing from your skill list:", sorted({r["id"] for r in rows if r["source"] == "built-in"} - seen) or "none")


def problems(entries, by, cache):
    """Print what is wrong with writer entries; return how many entries are wrong."""
    have = set(fresh(by, cache)) | {e.get("id") for e in entries if "job" in e}
    bad = 0
    for e in entries:
        i, p = e.get("id"), []
        words = lambda k: len(str(e.get(k, "")).split())
        if i not in by:
            p.append("no installed skill has this id")
        elif {"job", "when", "scenario", "prompt"} & set(e):
            if e.get("job") not in JOBS:
                p.append("job must be one of: " + " ".join(JOBS))
            p += [f"{k} needs 1 to {LIMIT[k]} words" for k in ("when", "scenario", "prompt") if not 0 < words(k) <= LIMIT[k]]
            if not re.match(re.escape(by[i]["start"]) + r"($|[\s,.:;])", str(e.get("prompt", "")).strip()):
                p.append(f"prompt must start with {by[i]['start']!r}")
        elif i not in have:
            p.append("this skill needs job, when, scenario, prompt and card, not a card line alone")
        if not 0 < words("card") <= LIMIT["card"]:
            p.append(f"card needs 1 to {LIMIT['card']} words")
        if p:
            bad += 1
            print(f"FAIL {i}: " + "; ".join(p))
    return bad


def check(files):
    inv = read(os.path.join(ST, "inventory.json"), None) or sys.exit("run prepare first")
    entries = [e for f in files for e in json.load(open(f, encoding="utf8"))]
    by = {r["id"]: r for r in inv["rows"]}
    bad = problems(entries, by, read(os.path.join(ST, "cache.json"), {}))
    print(f"{len(entries) - bad} of {len(entries)} entries pass")
    sys.exit(1 if bad else 0)


def build():
    inv = read(os.path.join(ST, "inventory.json"), None) or sys.exit("run prepare first")
    by, cache = {r["id"]: r for r in inv["rows"]}, read(os.path.join(ST, "cache.json"), {})
    files = sorted(glob.glob(os.path.join(ST, "text", "*.json")))
    entries = [e for f in files for e in json.load(open(f, encoding="utf8"))]
    if problems(entries, by, cache):
        sys.exit("fix the entries above in text/, then build again")
    for e in sorted(entries, key=lambda e: "job" not in e):  # full entries first, then card lines
        if "job" in e:
            cache[e["id"]] = dict(hash=by[e["id"]]["hash"], **{k: str(e[k]).strip() for k in TEXT})
        else:
            cache[e["id"]]["card"] = str(e["card"]).strip()
    cache = {i: v for i, v in sorted(cache.items()) if i in by}  # drops removed skills
    save("cache.json", cache, indent=1)
    for f in files:
        os.remove(f)
    need = [i for i in by if i not in fresh(by, cache)]
    star = stars(inv["rows"], cache)
    nocard = sorted(i for i in star if i not in need and not cache[i].get("card"))
    if need or nocard:
        sys.exit(f"still needs text: {need or 'none'}\nstart-here skills without a card line: {nocard or 'none'}")
    rows = [[r["id"], r["cmd"], r["source"], r["status"], *(cache[r["id"]][k] for k in ("job", "when", "scenario")),
             r["uses"], int(r["id"] in star), r["desc"], cache[r["id"]]["prompt"], cache[r["id"]].get("card", "")] for r in inv["rows"]]
    save("page/skills.json", dict(built=inv["built"], days=inv["days"], rows=rows, fields=[
        "id", "cmd", "source", "status", "job", "when", "scenario", "uses", "star", "desc", "prompt", "card"]), separators=(",", ":"))
    title = read(os.path.join(ST, "state.json"), {}).get("title") or "Skill Roster"
    page = open(os.path.join(HERE, "assets", "index.html"), encoding="utf8").read()
    with open(os.path.join(ST, "page", "index.html"), "w", encoding="utf8") as f:
        f.write(page.replace("<title>Skill Roster</title>", f"<title>{html.escape(title)}</title>", 1))
    print(f"{len(rows)} skills, {len(star)} start-here; page files in {os.path.join(ST, 'page')}")
    for n in ("index.html", "skills.json"):  # list_files after publishing must show these
        print(f"  {n} sha256 {hashlib.sha256(open(os.path.join(ST, 'page', n), 'rb').read()).hexdigest()}")


def state(pairs):
    s = read(os.path.join(ST, "state.json"), {})
    s.update(p.split("=", 1) for p in pairs)
    save("state.json", s, indent=1)
    print(json.dumps(s))


if __name__ == "__main__":
    cmd, rest = (sys.argv[1] if len(sys.argv) > 1 else ""), sys.argv[2:]
    if cmd == "prepare":
        prepare(dict(zip(rest[::2], rest[1::2])))
    elif cmd == "check":
        check(rest)
    elif cmd == "build":
        build()
    elif cmd == "state":
        state(rest)
    else:
        sys.exit(__doc__)
