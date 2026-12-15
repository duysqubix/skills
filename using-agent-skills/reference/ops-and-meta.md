# Multi-Model Orchestration — `oh-my-claudecode` plugin

Cross-vendor advisors. Every other skill in this library runs *inside* Claude; this family reaches **outside** it for independent perspectives, then Claude reconciles them.

| Skill | When to invoke |
|---|---|
| `/oh-my-claudecode:ask` (Codex: `$ask`) | One named external advisor per call (`omc ask codex "…"` / `omc ask gemini "…"`). Run two and synthesize for a cross-vendor check |
| `astra-review` | Adversarial Codex (gpt-6-astra) review rounds on a worktree's branch or working tree, through the Codex plugin runtime. Use when the user asks for a Codex/Astra review or a number of review rounds |
| `oracle` | Read-only Codex (gpt-6-astra) advice on a decision before making it; saves the question and answer. Use when the user says to consult the Oracle or ask Codex/Astra first |

**Cross-vendor check with `ask`:** split the request into two advisor prompts — Codex takes architecture / correctness / backend / risk / test strategy, Antigravity (`agy`) or Gemini takes UX / content clarity / alternatives / docs polish — run both via `omc ask`, read the artifacts from `.omc/artifacts/ask/`, then return **one** answer with agreements, explicit conflicts, chosen direction + rationale, and an action checklist.

**Requirements & fallbacks:** needs `omc` plus at least one of `codex` / `agy` / `gemini` on PATH. Antigravity (`agy`) is the intended second lane; where it isn't installed, `gemini` takes that lane. With only one provider, continue and **state which perspective is missing**. With none, answer as Claude alone and say the external advisors were unavailable.

**Beyond `ask`:** the oh-my-claudecode plugin carries a larger workflow set not routed here — `autopilot`, `ralph`, `ralplan`, `team`, and more. Run `/oh-my-claudecode:wiki` for the full catalog.

**Routing:** reach for `ask` when the risk is *model-specific blind spots* (cross-validation, disputed architecture calls, review from genuinely independent eyes). Stay with `doubt-driven-development` when the risk is *unexamined reasoning* — that one is fresh-context self-review and needs no external CLI. Neither replaces `code-review-and-quality` as the pre-merge gate.

### Workflow Ops & Meta

Skills that operate on the tracker, the toolchain, or the skill library itself rather than on product code.

| Group | Skill | When to invoke |
|---|---|---|
| Tracker | `using-beads` | **Invoke first in a repo that tracks work in beads** (it has a `.beads/` folder) — `bd` reference + the bead-based SDLC. Inject into every sub-agent there. Personal repos skip it unless the user asks |
| Tracker | `to-issues` | Break an approved plan / spec / PRD into tracer-bullet vertical-slice issues |
| Tracker | `refinement-board` | Refine proposed work items with the user on an artifact page: a comment thread per item, whose turn it is at a glance, decisions inline; file only what the user marks Ready to file |
| Tracker | `beads-top-recommended` | Which beads to pick up next, and which are stale or no longer needed: a read-only pass ranks the five most worth doing, audits the open beads, checks each at its source, and publishes a private decision page. Read the picks before starting or closing anything |
| Tracker | `bd-to-jira` | Sync closed beads into Jira stories (epic link, sprint, Done transition, worklog); labels synced beads |
| Tracker | `feedback-triage` | Reports from an app's feedback button arrive as GitHub issues: propose an outcome, act on the owner's decision, link a tracker item both ways, `Refs #n` in commits, close the issue when the release ships |
| Tracker | `non-live-hours` | Monthly non-live hours report. Run `non-live-repo-audit` per repo first; the runbook then drives the `bd-to-excel` engine. Internal, local-only (gitignored, not shipped) |
| Meta | `find-skills` | "Is there a skill for X?" — discover and install a skill that doesn't exist locally yet |
| Meta | `write-a-skill` | No skill exists and none is installable — author one with proper structure and progressive disclosure |
| Meta | `skill-roster` | **Only a person starts it**, by typing `/skill-roster`; Claude never invokes it. Builds or refreshes a private page of every skill installed on the machine, grouped by job, with search, an example prompt per skill and a side chat. If asked for it, tell the person to type the command |
| Ops | `agent-inbox` | A task needs a file only the owner has (PDF, photo, screenshot, Office document), or the owner says they emailed one: list and read their private receive-only email inbox with the attachment text already extracted, copy the files, or ask them to send one and wait for it |
| Ops | `bw-secrets` | Create / modify / remove Bitwarden items, including shared org collections, via the `bw` CLI |
| Ops | `caliber-it-email` | Send a Caliber-branded email as the IT team from `no-reply@calibercompletions.com` (SES SMTP on UBNT01): wording checked for AI filler, a one-click action for the reader, test send first |
| Ops | `update-opencode` | Update Opencode and the Oh-My-OpenAgent plugin |

**Routing:** `find-skills` → `write-a-skill` is the escape hatch when the decision tree dead-ends — search before authoring. `to-issues` decomposes into the *tracker*; `planning-and-task-breakdown` decomposes into *work steps*; run planning first, then `to-issues` to file them. When the user wants to talk each item through before anything is filed (a backlog grooming, notes or a call turned into items), use `refinement-board`. When the user asks what to work on next in a beads repo, or which beads are stale, use `beads-top-recommended`: it ranks and audits beads already filed and changes nothing.

