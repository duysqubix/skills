#!/usr/bin/env python3
"""Check the built Skill Roster page in headless Chromium. Never publish when it fails (exit 1).

Run: uv run --quiet --with playwright python check_page.py [screenshot dir]
Serves ~/.claude/skill-roster/page (or $SKILL_ROSTER_HOME/page) over http and checks the start-here
route, search (each start-here skill found by its own when line), the Try prompts, Ask Claude and the
side chat with a fake Claude, and no sideways scroll at 400 px. With a directory, it also saves
roster-1280.png and roster-400.png there.
"""
import functools, http.server, json, os, sys, threading
from playwright.sync_api import sync_playwright

ST = os.environ.get("SKILL_ROSTER_HOME") or os.path.expanduser("~/.claude/skill-roster")
D = os.path.join(ST, "page")
data = json.load(open(os.path.join(D, "skills.json"), encoding="utf8"))
F = {k: i for i, k in enumerate(data["fields"])}
rows = data["rows"]
stars = [r for r in rows if r[F["star"]]]
pick = rows[0][0]
shots = os.path.expanduser(sys.argv[1]) if len(sys.argv) > 1 else None
short = lambda i: i.split(":", 1)[-1]
answer = f"Use <b>{pick}</b>."
FAKE = f"""window.claude = {{use: async n => n !== 'sample' ? null : Object.assign(async (msgs, o) => {{ window.__chat = msgs;
    const t = {json.dumps(answer)}; if (o && o.onText) o.onText({{text: t, delta: t}}); return {{text: t, truncated: false}}; }},
  {{json: async p => {{ window.__prompt = p; return {{picks: [{{id: {json.dumps(pick)}, why: 'Fits <b>well</b>.'}}, {{id: 'not-a-skill', why: 'x'}}]}}; }}}})}};"""

http.server.SimpleHTTPRequestHandler.log_message = lambda *a: None
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=D))
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_address[1]}/index.html"
exe = next((os.path.join(r, f) for r, _, fs in os.walk(os.path.expanduser("~/.cache/ms-playwright")) for f in fs if f == "chrome-headless-shell"), None)
fails, errs = [], []


def ok(cond, msg):
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


with sync_playwright() as p:
    b = p.chromium.launch(executable_path=exe)
    pg = b.new_page(viewport={"width": 1280, "height": 900})
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(url)
    pg.wait_for_function("document.getElementById('count').textContent.startsWith('Showing all')")
    ok(pg.is_hidden("#ask") and pg.is_hidden("#chat-open"), "Ask Claude and the chat stay hidden without the sample capability")
    if shots:
        pg.screenshot(path=os.path.join(shots, "roster-1280.png"))
    cards = pg.evaluate("[...document.querySelectorAll('#route .pk, #any .pk')].map(p => p.lastElementChild.textContent.trim())")
    ok(len(cards) == len(stars) and all(cards), f"start-here cards: {len(cards)} shown for {len(stars)} picks, each with a line")
    ok(pg.evaluate("document.querySelectorAll('#route .st').length") == 5, "the route has five stations")
    for s in stars:
        pg.fill("#q", s[F["when"]])
        ids = pg.evaluate("[...document.querySelectorAll('#list .row .nm')].map(e => e.textContent)")
        ok(short(s[0]) in ids[:5], f"its own when line finds {s[0]} in the top 5: {ids[:5]}")
    pg.fill("#q", "")
    ok(pg.text_content("#count") == f"Showing all {len(rows)} skills", "clearing the box restores all skills")
    bad = pg.evaluate("""[...document.querySelectorAll('#list .row')].filter(r => {
      const p = r.querySelector('.pr'); return !p || !p.dataset.c.startsWith(r.querySelector('.nm').dataset.c); }).length""")
    ok(not bad, f"every row has a Try prompt that starts with how the skill starts ({bad} bad)")
    first = pg.get_attribute("#list .pr", "data-c")
    pg.click("#list .pr")
    pg.wait_for_function("document.getElementById('toast').textContent.length > 0", timeout=5000)
    ok(first in pg.text_content("#toast"), "clicking a Try prompt copies it")

    pg2 = b.new_page(viewport={"width": 400, "height": 860})
    pg2.add_init_script(FAKE)
    pg2.on("pageerror", lambda e: errs.append(str(e)))
    pg2.goto(url)
    pg2.wait_for_selector("#ask:not([hidden])")
    pg2.fill("#q", "turn meeting notes into tickets")
    pg2.press("#q", "Enter")
    pg2.wait_for_selector("#picks .row")
    picks = pg2.evaluate("[...document.querySelectorAll('#picks .row .nm')].map(e => e.textContent)")
    ok(picks == [short(pick)], f"Ask Claude shows known picks only: {picks}")
    ok(pg2.text_content("#picks .why") == "Fits <b>well</b>.", "Claude's reasons render as text")
    sent = pg2.evaluate("window.__prompt.split('\\n').filter(l => l.includes(' | ')).length")
    ok(sent >= len(rows), f"Ask Claude sends every skill ({sent} lines)")
    ok(pg2.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0, "no sideways scroll at 400 px")
    pg2.fill("#q", "x")
    ok(pg2.is_hidden("#picks"), "editing the sentence hides old picks")
    pg2.fill("#q", "")
    pg2.click("#chat-open")
    pg2.fill("#chat-q", "which skill turns notes into tickets?")
    pg2.press("#chat-q", "Enter")
    pg2.wait_for_selector("#chat .msg.ai:not(:empty)")
    ok(pg2.text_content("#chat .msg.ai") == answer, "the chat shows Claude's answer as text")
    chat = pg2.evaluate("({roles: window.__chat.map(m => m.role).join(','), last: window.__chat.at(-1).content, skills: window.__chat[0].content.split('\\n').filter(l => l.includes(' | ')).length})")
    ok(chat["roles"] == "user,assistant,user" and chat["last"] == "which skill turns notes into tickets?" and chat["skills"] >= len(rows),
       f"the chat sends the skill list and the question: {chat['roles']}, {chat['skills']} skills")
    ok(pg2.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0, "no sideways scroll with the chat open")
    pg2.press("#chat-q", "Escape")
    ok(pg2.is_hidden("#chat") and pg2.is_visible("#chat-open"), "Escape closes the chat")
    if shots:
        pg2.evaluate("scrollTo(0, 0)")
        pg2.screenshot(path=os.path.join(shots, "roster-400.png"))
    b.close()
ok(not errs, f"no script errors {errs}")
print("all checks pass" if not fails else f"{len(fails)} checks failed")
sys.exit(1 if fails else 0)
