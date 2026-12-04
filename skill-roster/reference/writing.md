# Writing roster text

Each item in `~/.claude/skill-roster/todo.json` is one skill. `need: "all"` means the skill is new or its description changed: write all five fields from its `desc`. `need: "card"` means it became a start-here pick without a card line: write the card only.

Write a JSON list to your own file in `~/.claude/skill-roster/text/`, then run `python3 <skill folder>/scripts/roster.py check <your file>` and fix every FAIL line until it passes:

```json
[{"id": "grill-me", "job": "plan", "when": "…", "scenario": "…", "prompt": "/grill-me …", "card": "…"},
 {"id": "interview-me", "card": "Vague ask? One question at a time until clear."}]
```

## Fields

| Field | Rule |
|---|---|
| `job` | One key from the job table below: what the person is doing when they reach for it |
| `when` | At most 32 words: when and why to reach for it. Promise only what the description says |
| `scenario` | At most 46 words: one short, believable moment from this person's kind of work, in the second person and present tense |
| `prompt` | At most 45 words: a whole prompt the person could paste. It begins with the item's `start`, character for character |
| `card` | At most 9 words: the line under the name on a start-here card |

| Job | Covers |
|---|---|
| `plan` | Before code: questions, specs and plans |
| `design` | How pages and screens look and feel |
| `build` | Writing the code |
| `check` | Tests, reviews and proof that it works |
| `ship` | Pull requests, CI and releases |
| `debug` | Finding causes and learning how code works |
| `data` | Spreadsheets, PDFs, decks, documents, charts and SQL |
| `write` | Prose, emails and editing |
| `product` | Frameworks for product decisions |
| `security` | Hardening and authorized testing of your own systems |
| `memory` | Recall, handoffs and summaries across sessions and machines |
| `agents` | Teams of agents, second opinions and workflows |
| `tools` | Browsers, integrations and outside services |
| `setup` | Installing, settings, output modes and the stop button |

## How each skill starts

Each item's `start` is the real way to start that skill. The prompt begins with exactly that text, followed by a space, a comma, a full stop or nothing:

| The item | `start` looks like | Example prompt |
|---|---|---|
| In Claude's menu | its command, `/name` or `/plugin:name` | `/grill-me on my plan to move the nightly import to a queue` |
| A claude.ai skill | `/anthropic-skills:<name>` | `/anthropic-skills:xlsx clean up this export and add totals` |
| Out of the menu (skipped) | `Use the <id> skill` | `Use the pre-mortem skill on next week's launch plan` |
| `typed: true`: only a person can start it | its command, which can differ from its id | `/ship` for `ship-local` |

Use a skill's documented arguments where it has them (`/loop 5m …`), and never invent flags.

## Style

- Plain words a stranger understands: no internal ids or shorthand.
- Examples sound like this person's days, from the line about their work in your brief. Without that line, keep them general. Never reuse another person's examples.
- One job per field: `when` says when, `scenario` shows a moment, `prompt` is the words to type, `card` is the shortest pitch.
