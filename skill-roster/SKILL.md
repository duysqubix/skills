---
name: skill-roster
description: Builds and refreshes the Skill Roster, a private claude.ai page that lists every skill installed for Claude Code on this machine, grouped by job, with plain-English search, a Try prompt for each skill and a side chat that asks Claude which skill fits. Only a person starts it, by typing /skill-roster. With no arguments it takes stock of the installed skills, writes text only for skills that are new or changed, checks the page, then creates the page on the first run and republishes it on every run after. With an artifact link it adopts that existing page instead of creating a second one.
disable-model-invocation: true
argument-hint: "[artifact link or slug of an existing roster page to adopt]"
---

# Skill Roster

One private page per machine: every skill installed for Claude Code, grouped by job, with search, a Try prompt per skill and a side chat. The page and its checks ship in this skill's folder, written `R` below: the base directory Claude Code names when the skill loads. Everything a run learns lives in `~/.claude/skill-roster/`, because library updates replace this folder wholesale:

| File | Holds |
|---|---|
| `state.json` | slug, url, last version and title of this machine's page |
| `cache.json` | job, when, scenario, prompt and card line per skill id, with a hash of how it starts and its description |
| `inventory.json`, `todo.json` | the latest stock-take, and the skills that still need text |
| `text/` | writer output waiting to merge |
| `page/` | `index.html` and `skills.json`, the two files that get published |

## Adopt (only when the person passed a link or slug)

Call `get_artifact` on it. It must be the person's own roster page; if it is not, stop and say so. Save it with `python3 R/scripts/roster.py state slug=<slug> url=<url> version=<version> title="<title>" read=<read>`, then run the steps below. Publishing then goes through Update, so no second page appears.

## Run

1. **Take stock.** Write the names in your own skill list that have no `:` to `~/.claude/skill-roster/session.txt`, one per line. Run `python3 R/scripts/roster.py prepare --session ~/.claude/skill-roster/session.txt`. It takes about 15 s: it scans 120 days of session logs for use counts.
   - A name it reports as "in your skill list but not found here" that is built into Claude Code: add `{"id": "<name>", "desc": "<one sentence from your skill list>"}` to the JSON list in `~/.claude/skill-roster/builtins.json`. Add `"cmd"` when its command differs from `/<name>`, and `"typed": true` when only a person can start it. Run prepare again. Leave out names that come from a project's own `.claude/skills`.
2. **Write text** for each item in `todo.json`, following [reference/writing.md](reference/writing.md).
   - Up to 40 items: write them yourself into `~/.claude/skill-roster/text/run.json`.
   - More: give writer agents 40 items each, at most 3 at a time. Each gets reference/writing.md, the path of `todo.json`, its slice of items, its own output file in `text/`, and one line on the person's kind of work from what you know of them.
3. **Merge.** Each text file must pass `python3 R/scripts/roster.py check <file>`. Then run `python3 R/scripts/roster.py build`. It fails while a skill lacks text or a start-here skill lacks a card line, and lists them. Write those into `text/` and build again.
4. **Check the page.** Run `uv run --quiet --with playwright python R/scripts/check_page.py ~/.claude/skill-roster` and look once at the two screenshots it saves there (`roster-1280.png`, `roster-400.png`). **Never publish a page that fails.** Fix the cause, build, check again. A machine without Chromium needs `uv run --with playwright playwright install chromium` once.
5. **Publish** with Init when `state.json` has no slug, otherwise with Update. If `publish_files` answers that it can attach only files this session is allowed to read, ask the person to type `/add-dir ~/.claude/skill-roster/page` and publish again. To skip that step in later sessions, they can add the folder to `permissions.additionalDirectories` in `~/.claude/settings.json`.
6. **Report** in a few lines: the link, the new version, how many skills were new, changed and removed, and anything left out and why.

## Init (no page yet)

1. Call the claude-artifacts `guide` with topic `pages`, once per session, before the first publish.
2. `publish_files` with title `Skill Roster`, icon `list`, and two files: `index.html` and `skills.json`, each `as` its own name, `path` from `~/.claude/skill-roster/page/`.
3. Publish first, declare second: `read_declaration`, then `declare_capabilities` with `{"sample": {}}` and the version it returned. The search's Ask Claude button and the side chat need `sample`.
4. Save it: `python3 R/scripts/roster.py state slug=<slug> url=<url> version=<version after declaring> title="Skill Roster" read=owner`.

## Update (the page exists)

1. `get_artifact` with the slug from `state.json`. Note `version` and `read`. If the page was deleted, run `python3 R/scripts/roster.py state slug=` and go to Init.
2. `list_files`, then `publish_files` with the slug, `base_version` set to that version, the same two files, and `shared_live` set to `read` unless `read` is `owner`.
3. The publish result's `capabilities` must still hold `sample`; if not, declare it as in Init. Then `list_files`: each file's sha256 must equal the one `build` printed.
4. Save the version: `python3 R/scripts/roster.py state version=<new version>`.

## Rules

- The page holds the roster, search, Try prompts and the side chat. Add no other sections.
- Text comes from each skill's own description and this person's work. Never copy examples from another person's page or cache.
- To change the page itself, edit `assets/index.html` in the skills library, then build and run `check_page.py`.
