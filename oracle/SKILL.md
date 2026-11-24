---
name: oracle
description: "Ask the Oracle (Codex gpt-6-astra) for read-only, second-model advice on a decision, through the Codex plugin's shared runtime; saves the question and answer as an artifact. Use when the user says to consult the Oracle, to ask Codex/Astra first, or wants a second opinion before deciding."
argument-hint: '[--cwd <dir>] [--effort low|medium|high|xhigh] [--resume-last] <question>'
allowed-tools: Read, Write, Glob, Grep, Bash(node:*), Bash(git:*), Bash(ls:*), Bash(mkdir:*), AskUserQuestion
---

# Oracle

Ask Codex (gpt-6-astra) a decision question. Read-only: Codex runs in the plugin's
`read-only` sandbox. Prefer this over `omc ask codex`, which starts a new `codex exec` on
every call and runs it with `--dangerously-bypass-approvals-and-sandbox`.

Requires the Codex plugin: `/plugin marketplace add openai/codex-plugin-cc`, then
`/plugin install codex@openai-codex`, then `/codex:setup`.

Raw arguments: `$ARGUMENTS`

## Rules

- **Advice only.** Never pass `--write`.
- **The Oracle advises; the user decides.** After the answer, tell the user what the Oracle
  said, then ask them with `AskUserQuestion` when the decision is theirs.
- **Point it at the right code.** `--cwd` when given; else the current directory (a linked
  worktree when the work belongs to one).
- **Self-contained prompt.** Codex sees only the prompt and the files. Include the question,
  the options with their trade-offs, the constraints and the decisions already made (say
  "do not reopen"), the file paths worth reading, and the answer format wanted (for example
  "recommend one option, under 300 words").
- Default to a fresh thread. Use `--resume-last` only for a direct follow-up to the previous
  Oracle answer in this session.

## Steps

1. Resolve the plugin script (survives plugin version bumps):
   ```bash
   CODEX_PLUGIN=$(ls -d ~/.claude/plugins/cache/openai-codex/codex/*/ | sort -V | tail -1)
   ls "$CODEX_PLUGIN/scripts/codex-companion.mjs"
   ```
   If it is missing, stop and tell the user to install the Codex plugin (see above).
2. Write the full prompt to a file in the session scratchpad (or a temp dir), starting with:
   "You are the Oracle. Read-only advice; do not edit any file."
3. Run (default effort `high`):
   ```bash
   node "$CODEX_PLUGIN/scripts/codex-companion.mjs" task \
     --cwd <dir> --model gpt-6-astra --effort high --prompt-file <prompt-file>
   ```
   Add `--resume-last` only for a follow-up. For long questions run it with `Bash`
   `run_in_background: true`; you are notified when it finishes. Do not poll.
4. Save the question and answer so they outlive the worktree. Use the primary checkout,
   `MAIN=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")`:
   `$MAIN/.omc/artifacts/oracle/<YYYY-MM-DDTHH-MM-SS>-<slug>.md` when `$MAIN/.omc` exists
   (OMC's ignored state dir), otherwise the session scratchpad. Never commit it.
5. Report the Oracle's recommendation in plain words and the artifact path, then ask the
   user if a decision is needed.
