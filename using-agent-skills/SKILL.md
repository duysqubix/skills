---
name: using-agent-skills
description: Routes a task to the right skill in this library and applies the house rules (ADHD-shaped output, ponytail as the only simplicity lane, impeccable for frontend design, times in US Central). Use at the start of a session, when a task arrives and no skill is obviously in play, when two skills look alike, or when the user asks which skill applies. Covers engineering from spec to ship, reverse engineering, product management, design, security testing, prose, and second opinions from Codex or Gemini. With the argument `update`, reinstalls the library from duysqubix/skills.
---

# Using Agent Skills

Take the most specific skill that fits the task, chain the others that apply, and skip the rest. Skills are workflows: follow their steps in order and finish with their verification. If nothing here fits, `find-skills` searches for a skill and `write-a-skill` writes one.

Skills live in `~/.agents/skills/` (run as `/<name>` in Claude, `$<name>` in Codex) and in the oh-my-claudecode, ponytail and i-have-adhd plugins (`/<plugin>:<name>`). A skill named in `~/.claude/skills/.skip` is kept out of Claude's skill list on that machine but stays installed: when a route names a skill missing from your list, read `~/.agents/skills/<name>/SKILL.md` and follow it.

**Argument `update`:** when invoked with `update`, or asked to update the skill library, follow [reference/update.md](reference/update.md) and do nothing else.

## House rules

They hold for every task, in Claude and Codex, until the user turns one off.

1. **Output follows `i-have-adhd`.** That skill runs only when the user invokes it, so apply its shape unasked. Open with the next action: a command, a path or the answer. Number multi-step work, one bounded action per step. Restate progress each turn ("step 3 of 5 done: schema updated"). Cap lists at 5 and split them into now and later; a tangent becomes one question at the end. Give concrete time estimates, state errors as cause then fix, and end on one next action with no recap. Run long only when the user asks for an explanation, before a destructive action (confirm first), or after three failed fixes (name the suspect assumption, ask one question). Terse voices such as caveman may shorten the words, never this shape. Off: "stop adhd mode" or "normal mode".
2. **Simplicity while coding comes from `ponytail` alone.** A session hook turns it on; if it is off, invoke `ponytail:ponytail`. Review a diff for over-engineering with `ponytail-review`, a whole repo with `ponytail-audit`, and list deliberate shortcuts with `ponytail-debt`. Never use the skills it replaces: `code-simplification`, `karpathy-guidelines`, the built-in `simplify`, `oh-my-claudecode:minimal-code-discipline`, `oh-my-claudecode:ai-slop-cleaner` and `caveman:lean-build`. Correctness skills (tests, debugging, review, security) still run beside it.
3. **Frontend design starts with `impeccable`:** new UI, redesigns, critique, audits, polish, typography, colour, layout, motion, interface copy and design systems. It replaces `design-taste-frontend`, `redesign-existing-projects`, `hallmark`, `ui-ux-pro-max` and the `frontend-design` plugin; don't run them beside it. Chain `frontend-ui-engineering` after it for component behaviour, state and accessibility.
4. **Report times in US Central (`America/Chicago`).** Label each time with the abbreviation in force on its date: CDT (UTC−5) from the second Sunday in March to the first Sunday in November, CST (UTC−6) otherwise, as in `2026-10-16 09:05 CDT`. Convert with the tz database, never in your head: `TZ=America/Chicago date -d @<epoch>` (GNU), `TZ=America/Chicago date -r <epoch>` (macOS) or `ZoneInfo("America/Chicago")` (Python). Quote source values unchanged and add the Central time beside them. This governs what you tell the user; code, config and stored data keep the project's zone, usually UTC.
5. **Show the evidence against your pick.** Before marking an option Recommended, state in the question every check result against it, with its numbers. Walk every consumer of the change through that option too: other machines, and other people who install from a shared repo. Never save a dismissed check as a rule in memory.
6. **Verify before every claim.** Check a fact at its source before you state it, and again before you repeat it, even your own earlier claim. Do it every time before a decision question, an email, a PR or issue comment, or an incident call. Say what you observed and what you inferred; name the check that would settle an unverified claim. When evidence looks odd (a label that seems wrong, a run that's missing), investigate it; don't explain it away. Never write "ready" alone: say what is done and where it shows, e.g. "built, not in test". Take the acceptance check from the user's own success sentence, as their screen will show it (counts per month, not only totals). Before telling the user what a refresh or screen will show, query the rows that screen reads. Steps are claims too: walk each page or button in the user's real state, and send each link with its step. In the owner's words: "You ALWAYS validate before making claims.. even if you made the claim and then later claim that again.. you check yourself."

## Route the task

**Beads:** in a repo that tracks work in beads (it has a `.beads/` folder, as Caliber's internal repos do), invoke `using-beads` first. Personal repos skip beads unless the user asks.

| The task | Skill |
|---|---|
| The user doesn't know yet what they want | `interview-me` |
| A plan or design to stress-test | `grill-me` |
| A rough idea that needs variants | `idea-refine` |
| A new feature or change that needs requirements | `spec-driven-development` |
| A spec to break into steps | `planning-and-task-breakdown`, then `to-issues` to file them |
| Proposed items to talk through one by one before filing | `refinement-board` |
| How a frontend looks and feels | `impeccable` (house rule 3) |
| Writing code | `incremental-implementation`, with `ponytail` always on |
| Writing UI components | add `frontend-ui-engineering` |
| Designing an API or module boundary | add `api-and-interface-design` |
| The agent lacks the context it needs | add `context-engineering` |
| Code that must follow official docs | add `source-driven-development` |
| High stakes or unfamiliar code | add `doubt-driven-development` |
| Writing or running tests | `test-driven-development`; in a browser, `browser-testing-with-devtools` |
| Something broke | `debugging-and-error-recovery` |
| Reviewing code | `code-review-and-quality`, plus `ponytail-review`, `security-and-hardening` or `performance-optimization` for that concern |
| Commits and branches | `git-workflow-and-versioning` |
| CI/CD pipelines | `ci-cd-and-automation` |
| Retiring a system or migrating its users | `deprecation-and-migration` |
| Docs and architecture decision records | `documentation-and-adrs` |
| Diagrams and charts as HTML, SVG or PNG | `diagram-design` |
| Logs, metrics, traces, alerts | `observability-and-instrumentation` |
| Deploying or launching | `shipping-and-launch` |
| A shipped binary, app, package, firmware or web bundle without its source | `reverse-engineer-anything` (REA; not for source repos) |
| A second opinion from another model | `/oh-my-claudecode:ask`; the ops reference has the rest |
| How Claude Code itself behaves: settings, hooks, skill loading, compaction | ask the claude-code-guide agent first; confirm with one `claude -p --settings '{...}'` probe; read the installed binary only as a last resort; save each verified fact to memory |
| Product work, design assets, security testing, prose, tracker or library work | the families below |

Look-alike defaults, a worked example, the families and tie-breakers: invoke `using-agent-skills`.

<!-- session-card-end: a SessionStart hook prints this file from the top down to here (scripts/session-card.sh) -->

A full feature runs spec, plan, build, test, review, commit, document, ship; most tasks need only a few of those steps. Example, in a beads repo: *"we keep getting duplicate webhook deliveries in prod"* → `using-beads` (file the bug) → `debugging-and-error-recovery` → `test-driven-development` (a failing test that pins the no-duplicates rule) → `code-review-and-quality` → `git-workflow-and-versioning`. No spec and no product skills: a bug fix doesn't need them.

## Look-alikes: one default per job

Plugins bring their own versions of common jobs, and Claude Code can't hide a plugin skill on its own. Use the default; take a look-alike only when the user names it.

| Job | Default | Same job, don't pick |
|---|---|---|
| Review code before it merges | `code-review-and-quality`; chain the built-in `code-review` as the quick bug pass | `oh-my-claudecode:review`, `caveman:caveman-review` |
| Find out what the user wants | `interview-me`; a plan to stress-test goes to `grill-me` | `oh-my-claudecode:deep-interview`, `oh-my-claudecode:in-your-own-words`, `oh-my-claudecode:sharpen` |
| Write a spec | `spec-driven-development` | `oh-my-claudecode:sdd` |
| Plan the steps | `planning-and-task-breakdown`; a big or risky job, `oh-my-claudecode:ralplan` | `oh-my-claudecode:plan`, `claude-mem:make-plan` |
| Test first | `test-driven-development` | `oh-my-claudecode:tdd` |
| Find why something breaks | `debugging-and-error-recovery` | `caveman:investigate-first`, `oh-my-claudecode:trace`; `oh-my-claudecode:debug` is only for a stuck OMC run |
| Prove it works before saying done | `oh-my-claudecode:verify` | `caveman:verify-and-stop` |
| Hand a whole task to agents | `oh-my-claudecode:autopilot` | `oh-my-claudecode:ralph`, `oh-my-claudecode:execute`, `claude-mem:build`, `claude-mem:do` |
| Watch a PR until it can merge | ask the user to type `/steward` (only they can start it); to do it now, `oh-my-claudecode:babysit` | `claude-mem:babysit` |
| Release notes | `release-notes-email` for an email, otherwise `release-notes` | `claude-mem:release`, `claude-mem:version-bump`, `claude-mem:build-and-release` (claude-mem's own releases) |
| Catch the user up | `oh-my-claudecode:ketchup`; before stopping, `claude-mem:handoff`; older work, `claude-mem:mem-search` | `oh-my-claudecode:recall` (only after a crash), `oh-my-claudecode:session-flow` |
| A second opinion from another model | `oh-my-claudecode:ask` | `oracle` |
| Write a skill | `write-a-skill` | `skill-creator`, `oh-my-claudecode:skillify` |
| Learn how code works | `codebase-memory` | `claude-mem:smart-explore`, `caveman:caveman-explore` |
| Say it plainly | `oh-my-claudecode:bro` | `claude-mem:what-the` |
| Drive the user's Chrome | `claude-in-chrome` | `chrome-browser` |

## Families

Load a family's reference only when its row matches the task. Family skills decide what to build, how it looks, whether it holds up and how it reads; the engineering skills decide how it is built and checked, so chain the two.

| Family | When the task is about | Reference |
|---|---|---|
| Product management | PRDs, OKRs, roadmaps, discovery, personas, pricing, metrics, go-to-market, launches, release notes | [reference/product-management.md](reference/product-management.md) |
| Design and taste | what impeccable doesn't make: image-only mockups, brand boards, PowerPoint decks, Google Stitch, a named style to borrow | [reference/design-and-taste.md](reference/design-and-taste.md) |
| Security operations | actively testing for a class of vulnerability, security gates in CI, supply chain, AI and agent security | [reference/security-ops.md](reference/security-ops.md) |
| Second opinions and ops | Codex or Gemini advice, beads and Jira, in-app feedback reports, Bitwarden, IT email, finding or writing skills | [reference/ops-and-meta.md](reference/ops-and-meta.md) |
| Prose | text people read: `prose-anti-slop` strips AI tells and scores the draft; `no-ai-slop` edits while keeping the writer's voice | none |
| Music | driving a live Ableton Live session | `ableton-mcp` |

## When two skills look alike

| Tempted by | For | Use |
|---|---|---|
| `create-prd` | acceptance criteria, a file plan, tests | `spec-driven-development`; the PRD frames the product and the spec drives the code, so chain them |
| `idea-refine` | product ideation through product, design and engineering lenses | `brainstorm-ideas-new` or `brainstorm-ideas-existing`; `idea-refine` still sharpens one vague idea |
| `doubt-driven-development` | pressure-testing a product strategy or PRD | `strategy-red-team`; doubt-driven stays for code and architecture decisions |
| `doubt-driven-development` | a second opinion from a different model | `/oh-my-claudecode:ask`; doubt-driven is a fresh-context self-review |
| `planning-and-task-breakdown` | ranking a product backlog | `prioritize-features` or `prioritization-frameworks`; planning stays for breaking down an approved spec |
| `planning-and-task-breakdown` | filing the steps in the tracker | `to-issues`, after planning |
| `to-issues` | items the user wants to discuss one by one before filing | `refinement-board`; `to-issues` files a settled plan |
| `test-driven-development` | manual or acceptance test scenarios from user stories | `test-scenarios`; TDD stays for failing-test-first code |
| `observability-and-instrumentation` | product KPIs, a North Star, dashboards | `metrics-dashboard` or `north-star-metric`; observability stays for system telemetry |
| `shipping-and-launch` | documenting an AI-built app and checking the code against its intent | `shipping-artifacts` and `intended-vs-implemented`; shipping-and-launch stays for release and rollback |
| `documentation-and-adrs` | user-facing notes on what shipped | `release-notes`; ADRs stay for engineering rationale |
| `humanizer` or `oh-my-claudecode:ai-slop-cleaner` | removing AI tells from prose | `prose-anti-slop` |
| `debugging-and-error-recovery` | explaining a shipped app or package you have no source for | `reverse-engineer-anything`; debugging stays for code you own |
| `security-and-hardening` | actively testing for one class of vulnerability | the security operations family; security-and-hardening stays for prevention while building |
| the built-in `code-review` | the full five-axis review with quality gates | `code-review-and-quality`; the built-in is the quick diff pass, so chain them |

To add, rename or remove a skill in this library, read [reference/maintaining.md](reference/maintaining.md) first.
