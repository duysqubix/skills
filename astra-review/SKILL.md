---
name: astra-review
description: "Adversarial Codex (gpt-6-astra) review of a worktree's branch or working tree, through the Codex plugin's shared runtime (read-only sandbox, one app-server per session). Use for an adversarial or second-model code review round on Claude-authored changes, when the user asks for a Codex/Astra review, or names a number of review rounds."
argument-hint: '[--wait|--background] [--cwd <worktree>] [--base <ref>] [--scope auto|working-tree|branch] [focus ...]'
allowed-tools: Read, Glob, Grep, Bash(node:*), Bash(git:*), Bash(ls:*), AskUserQuestion
---

# Astra review

Run one adversarial review round with Codex (gpt-6-astra) through the Codex plugin's
companion script. It is the same review as the plugin's `/codex:adversarial-review`, but an
agent may start it (the plugin's own commands set `disable-model-invocation`), it pins the
model, and it targets a worktree, never the primary checkout.

## Requirements

Check these before the first run on a machine; step 1 below verifies them.

| Need | Install / fix | Check |
|---|---|---|
| Claude Code (this skill calls `AskUserQuestion` and background `Bash`) | — | — |
| Node.js 18.18+ and npm | from nodejs.org or nvm | `node --version` |
| Codex CLI | `npm install -g @openai/codex` (or let `/codex:setup` offer it) | `codex --version` |
| Codex login, on an account with access to `gpt-6-astra` | `! codex login` in the Claude prompt | `/codex:setup` shows `loggedIn: true` |
| Codex plugin for Claude Code | `/plugin marketplace add openai/codex-plugin-cc`, then `/plugin install codex@openai-codex`, then `/reload-plugins` | `ls ~/.claude/plugins/cache/openai-codex/codex/` |
| git | — | `git --version` |

Keep the plugin's stop-time review gate **off** (`/codex:setup --disable-review-gate`) so
review rounds happen only when asked for.

Raw arguments: `$ARGUMENTS`

## Rules

- **Review only.** Do not fix anything, apply patches, or say you are about to. Fixes are
  their own step after the review.
- **One call = one round.** Before running, count the adversarial rounds already done on
  this change, fix re-checks included. Stop and tell the user if this round would go past
  the number of rounds they asked for, or 2 when they named none.
- **Never review the primary checkout.** Resolve the target worktree:
  1. `--cwd` when given;
  2. else the current directory, when `git rev-parse --git-dir` differs from
     `git rev-parse --git-common-dir` (that means it is a linked worktree);
  3. else ask the user with `AskUserQuestion`, listing the linked worktrees from
     `git worktree list`.
  Follow the repo's own worktree convention (its CONTRIBUTING.md / CLAUDE.md) when it has one.
- **Keep the user's focus text and flags as given;** do not soften the adversarial framing.
  Add `--base origin/<default branch>` only when neither `--base` nor `--scope` was given.

## Steps

1. Resolve the plugin script (survives plugin version bumps):
   ```bash
   CODEX_PLUGIN=$(ls -d ~/.claude/plugins/cache/openai-codex/codex/*/ | sort -V | tail -1)
   ls "$CODEX_PLUGIN/scripts/codex-companion.mjs"
   ```
   Then run `node "$CODEX_PLUGIN/scripts/codex-companion.mjs" setup --json` and check
   `ready: true` and `auth.loggedIn: true`. If the script is missing, Codex is not
   installed, or the login is missing, stop and point the user to the matching row in
   Requirements. Do not install anything without the user's go-ahead.
2. Resolve the worktree (see Rules) and check there is something to review:
   `git -C <worktree> status --short --branch` and
   `git -C <worktree> diff --shortstat <base>...HEAD` (or the working-tree diff).
   If the scope is empty, say so and stop.
3. Foreground or background: `--wait` → foreground; `--background` → background;
   otherwise background, unless the diff is clearly tiny (1–2 files).
4. Run, with the model pinned:
   ```bash
   node "$CODEX_PLUGIN/scripts/codex-companion.mjs" adversarial-review \
     --cwd <worktree> --model gpt-6-astra <flags> "<focus text>"
   ```
   For background, use `Bash` with `run_in_background: true` and tell the user it started;
   you are notified when it finishes. Do not poll.
5. When it finishes, return Codex's output verbatim, then one line with the round number
   (for example "Round 1 of 2").
