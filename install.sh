#!/bin/sh
# install.sh — install / update the Agent Skills library (no git clone needed).
#
# Downloads this library and installs ONLY the skills it provides (top-level
# directories that contain a SKILL.md) into your agent skills directory. Each of
# THOSE skills is clean-replaced; any other skill you already have is left fully
# untouched — nothing else is deleted or overwritten. The one exception: a skill
# this library has retired (RETIRED below) is removed, with this script's link.
#
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/duysqubix/skills/main/install.sh | sh
#
# Env overrides:
#   AGENTS_SKILLS_DIR   target dir (default: ~/.agents/skills; Codex reads it)
#   CLAUDE_SKILLS_DIR   where Claude Code links go (default: ~/.claude/skills)
#   SKILLS_REPO         source repo (default: duysqubix/skills)
#   SKILLS_BRANCH       branch      (default: main)
#
# Skip list: skill names in ${CLAUDE_SKILLS_DIR}/.skip (one per line, # comments)
# stay out of Claude's skill list. They are never linked, and a link this script
# made earlier is removed. Codex still gets them in ${AGENTS_SKILLS_DIR}.
#
# Session hook: adds one SessionStart hook to Claude Code's settings
# (${CLAUDE_SETTINGS_FILE:-~/.claude/settings.json}) that prints the top of the
# using-agent-skills router at startup, after /clear and after every compaction.
# Added once, with a .bak-skills backup; never fails the install. Off: set
# SKILLS_SESSION_HOOK=0, or list using-agent-skills in the skip list.
set -eu

REPO="${SKILLS_REPO:-duysqubix/skills}"
BRANCH="${SKILLS_BRANCH:-main}"
DEST="${AGENTS_SKILLS_DIR:-$HOME/.agents/skills}"
CLAUDE_DIR="${CLAUDE_SKILLS_DIR:-$HOME/.claude/skills}"
TARBALL="https://github.com/${REPO}/archive/refs/heads/${BRANCH}.tar.gz"

say() { printf '%s\n' "$*"; }
die() { printf 'install: error: %s\n' "$*" >&2; exit 1; }

command -v tar >/dev/null 2>&1 || die "tar is required"
if   command -v curl >/dev/null 2>&1; then DL="curl -fsSL"
elif command -v wget >/dev/null 2>&1; then DL="wget -qO-"
else die "curl or wget is required"
fi

TMP="$(mktemp -d)" || die "could not create a temp dir"
trap 'rm -rf "$TMP"' EXIT INT TERM HUP

say "Downloading ${REPO}@${BRANCH} ..."
# shellcheck disable=SC2086
$DL "$TARBALL" | tar -xz -C "$TMP" \
  || die "could not download/extract ${TARBALL} (is ${REPO} public?)"

# GitHub extracts the repo into a single <repo>-<branch>/ directory.
SRC=""
for d in "$TMP"/*/; do
  [ -d "$d" ] || continue
  SRC="${d%/}"
  break
done
[ -n "$SRC" ] || die "could not locate the extracted repository in ${TMP}"

mkdir -p "$DEST" || die "could not create ${DEST}"

installed=0
for skill in "$SRC"/*/; do
  [ -f "${skill}SKILL.md" ] || continue           # only real skills (must have a SKILL.md)
  name="$(basename "$skill")"
  case "$name" in ""|.|..|.*) continue ;; esac     # never touch dotfiles / .git etc.
  rm -rf "${DEST:?}/${name}"                        # clean-replace ONLY this repo's skill
  cp -R "${SRC}/${name}" "${DEST}/${name}"
  installed=$((installed + 1))
  say "  + ${name}"
done

[ "$installed" -gt 0 ] || die "no skills (SKILL.md directories) found in ${REPO}@${BRANCH}"

# Skills this library no longer ships: remove each one, with this script's own Claude link.
RETIRED="ableton-mcp"
for name in $RETIRED; do
  if [ -L "${CLAUDE_DIR}/${name}" ] && [ "$(readlink "${CLAUDE_DIR}/${name}")" = "${DEST}/${name}" ]; then
    rm "${CLAUDE_DIR}/${name}"
  fi
  if [ -d "${DEST}/${name}" ]; then
    rm -rf "${DEST:?}/${name}"
    say "  - ${name} (retired)"
  fi
done

# Codex reads ${DEST} directly; Claude Code reads ${CLAUDE_DIR}, so link each
# skill there. Never touch an entry that already exists (link or real dir),
# except to remove this script's own link to a skipped skill.
mkdir -p "$CLAUDE_DIR" || die "could not create ${CLAUDE_DIR}"
SKIP="${CLAUDE_DIR}/.skip"
skipped() { [ -f "$SKIP" ] && sed -e 's/#.*//' -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' "$SKIP" | grep -qxF -- "$1"; }
linked=0
unlinked=0
for skill in "$DEST"/*/; do
  name="$(basename "$skill")"
  [ -f "${skill}SKILL.md" ] || continue
  if skipped "$name"; then
    if [ -L "${CLAUDE_DIR}/${name}" ] && [ "$(readlink "${CLAUDE_DIR}/${name}")" = "${DEST}/${name}" ]; then
      rm "${CLAUDE_DIR}/${name}"
      unlinked=$((unlinked + 1))
    fi
    continue
  fi
  [ -e "${CLAUDE_DIR}/${name}" ] || [ -L "${CLAUDE_DIR}/${name}" ] && continue
  ln -s "${DEST}/${name}" "${CLAUDE_DIR}/${name}"
  linked=$((linked + 1))
done

# Edits the settings JSON in Python, since sh can't do it safely. No single quotes inside.
ADD_HOOK_PY='
import json, os, shutil, sys, tempfile
path, cmd = sys.argv[1], sys.argv[2]
try:
    raw = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
    data = json.loads(raw) if raw.strip() else {}
except Exception as e:
    print("not added, could not read %s: %s" % (path, e)); sys.exit(0)
hooks = data.setdefault("hooks", {}) if isinstance(data, dict) else None
if not isinstance(hooks, dict) or not isinstance(hooks.setdefault("SessionStart", []), list):
    print("not added, %s has an unexpected shape" % path); sys.exit(0)
for m in hooks["SessionStart"]:
    for h in (m.get("hooks") or []) if isinstance(m, dict) else []:
        if isinstance(h, dict) and "session-card" in str(h.get("command", "")):
            print("already in %s" % path); sys.exit(0)
hooks["SessionStart"].append({"matcher": "startup|clear|compact", "hooks": [{"type": "command", "command": cmd}]})
folder = os.path.dirname(path) or "."
os.makedirs(folder, exist_ok=True)
if raw:
    shutil.copyfile(path, path + ".bak-skills")
fd, tmp = tempfile.mkstemp(dir=folder)
with os.fdopen(fd, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2, ensure_ascii=False)
    f.write("\n")
if raw:
    shutil.copymode(path, tmp)
os.replace(tmp, path)
print("added to %s" % path + (" (backup: %s.bak-skills)" % path if raw else ""))
'
SETTINGS="${CLAUDE_SETTINGS_FILE:-$HOME/.claude/settings.json}"
CARD="${DEST}/using-agent-skills/scripts/session-card.sh"
if [ "${SKILLS_SESSION_HOOK:-1}" = 0 ] || skipped using-agent-skills || [ ! -f "$CARD" ]; then
  hook_note="not added (turned off, skipped, or the router has no session card)"
elif [ ! -f "$SETTINGS" ] && ! command -v claude >/dev/null 2>&1; then
  hook_note="not added (Claude Code not found)"
elif command -v python3 >/dev/null 2>&1; then
  hook_note="$(python3 -c "$ADD_HOOK_PY" "$SETTINGS" "sh \"$CARD\"" 2>&1)" || hook_note="not added (python3 failed)"
else
  hook_note="not added (no python3); add it by hand, see ${DEST}/using-agent-skills/reference/update.md"
fi

say ""
say "Installed/updated ${installed} skill(s) into ${DEST}"
[ "$linked" -gt 0 ] && say "Linked ${linked} new skill(s) into ${CLAUDE_DIR} for Claude Code"
[ "$unlinked" -gt 0 ] && say "Unlinked ${unlinked} skill(s) listed in ${SKIP}"
say "Session hook: ${hook_note}"
say "Your other skills in ${DEST} were left untouched."
say "Start a new agent session to pick them up."
