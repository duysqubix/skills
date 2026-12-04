# Update the skill library

Run this only for `/using-agent-skills update` (`$using-agent-skills update` in Codex) or when the user asks to update or upgrade the skill library. Skip routing and stop when it is done.

The installer replaces every skill this repo ships in `~/.agents/skills`, this one included. If the user changed a shipped skill there and never pushed the change, confirm before you run it.

1. Run the installer from [duysqubix/skills](https://github.com/duysqubix/skills):
   - macOS or Linux: `curl -fsSL https://raw.githubusercontent.com/duysqubix/skills/main/install.sh | sh`
   - Windows: `irm https://raw.githubusercontent.com/duysqubix/skills/main/install.ps1 | iex`

   It leaves other skills alone and links new skills into `~/.claude/skills` for Claude, except names listed in `~/.claude/skills/.skip`. Codex reads `~/.agents/skills` directly.
2. Check the installer's `Session hook:` line. The installer adds a SessionStart hook to `~/.claude/settings.json` that prints the top of this router (its session card) at startup, after `/clear` and after every compaction. `added` or `already` means done. `not added` because the user turned it off (`SKILLS_SESSION_HOOK=0`) or skips this router also means done. Any other `not added` (no python3, or a settings file it could not read): add the entry yourself under `hooks.SessionStart`, keeping everything else in the file, then confirm the file still parses.
   - macOS or Linux: `{"matcher": "startup|clear|compact", "hooks": [{"type": "command", "command": "sh \"$HOME/.agents/skills/using-agent-skills/scripts/session-card.sh\""}]}`, with `$HOME` written out as the real path.
   - Windows: rerun `install.ps1`; it writes the PowerShell version of the hook itself.
3. If `~/.repos/skills` is a git clone (the editing copy), run `git -C ~/.repos/skills pull --ff-only`. If it is dirty or has diverged, report that and leave it alone.
4. Report the installer's `Installed/updated N skill(s)` and `Session hook:` lines and the pull result. Tell the user to start a new session so every skill loads at its new version and the session card appears.
