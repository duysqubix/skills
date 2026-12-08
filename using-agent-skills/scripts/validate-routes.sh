#!/usr/bin/env bash
# Validate that this skill's routing matches reality, across SKILL.md and reference/*.md.
#
#   - every installed skill is reachable from some doc (no orphans)
#   - every skill name the docs cite actually exists (no dead routes)
#   - the "(N skills)" counts in family headings match their tables
#   - every reference/ file linked from SKILL.md exists (no broken links)
#   - SKILL.md stays small enough to survive compaction whole
#   - the session card (SKILL.md down to its marker) and each of its sections stay within budget
#
# Usage: ./scripts/validate-routes.sh [skills-root]
# Exit:  0 = clean, 1 = drift found.

set -uo pipefail

ROOT="${1:-$HOME/.agents/skills}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DOC="$HERE/SKILL.md"
fail=0

# Session card budgets, in characters as scripts/session-card.sh prints them (wc -m). Each section's budget
# is its size at the 2026-12-08 split, rounded up to the next 250, plus 10%. Claude Code swaps hook output
# over 10,000 characters for a file path, so the whole card stays 1,000 under that. A full section takes a
# line in only by taking one out: see reference/maintaining.md.
CARD_INTRO_MAX=1375    # the hook's first line, the title and the intro, down to "## House rules"
CARD_RULES_MAX=3850    # "## House rules" down to "## Route the task"
CARD_ROUTES_MAX=2750   # "## Route the task": the beads line and the table
CARD_POINTER_MAX=275   # everything after the table: the pointer and closing lines
CARD_MAX=9000          # the whole card

[ -r "$DOC" ] || { echo "cannot read $DOC"; exit 1; }
[ -d "$ROOT" ] || { echo "cannot read skills root $ROOT"; exit 1; }

# All routing surfaces: the router plus every family reference.
mapfile -t DOCS < <(printf '%s\n' "$DOC"; find "$HERE/reference" -name '*.md' 2>/dev/null | sort)

# Names that legitimately appear without being a directory in $ROOT:
# source-repo names, documented renames, plugin skills, CLI built-ins, and
# third-party skills the router names only to steer agents away from them.
ALLOW='^(pm-skills|taste-skill|stop-slop|interview-script|summarize-interview|oh-my-claudecode|ai-slop-cleaner|autopilot|ralph|ralplan|team|ask|code-review|simplify|security-review|frontend-design|skill-name|reference|scripts|i-have-adhd|ponytail-(review|audit|debt)|hallmark|humanizer|ui-ux-pro-max|skill-creator|chrome-browser|claude-in-chrome|codebase-memory|session-card(-end)?)$'

# Internal skills are gitignored in the repo (never published) but routed on purpose.
IGNORED=$(sed -nE 's|^/([a-z0-9-]+)/$|\1|p' "$ROOT/.gitignore" 2>/dev/null)

echo "== orphans: installed but unreachable from any doc =="
while IFS= read -r s; do
  grep -qF -- "$s" "${DOCS[@]}" || { echo "  ORPHAN  $s"; fail=1; }
done < <(for d in "$ROOT"/*/; do basename "$d"; done | sort)

echo "== dead routes: cited by a doc but not installed =="
while IFS= read -r n; do
  [[ "$n" =~ $ALLOW ]] && continue
  [ -d "$ROOT/$n" ] && continue
  grep -qxF -- "$n" <<<"$IGNORED" && continue
  [[ "$n" != *-* ]] && continue   # skip backticked prose words
  echo "  DEAD    $n"; fail=1
done < <(grep -hoE '`[a-z][a-z0-9-]+`' "${DOCS[@]}" | tr -d '`' | sort -u)

echo "== broken links: reference/ files cited by SKILL.md =="
while IFS= read -r rel; do
  [ -r "$HERE/$rel" ] || { echo "  BROKEN  $rel"; fail=1; }
done < <(grep -oE '\(reference/[a-z-]+\.md\)' "$DOC" | tr -d '()' | sort -u)

echo "== count drift: '(N skills)' headings vs actual table rows =="
for f in "${DOCS[@]}"; do
  while IFS= read -r line; do
    hdr_ln=$(cut -d: -f1 <<<"$line")
    claimed=$(sed -E 's/.*\(([0-9]+)[^)]*skills?\).*/\1/' <<<"$line")
    actual=$(awk -v s="$hdr_ln" 'NR>s && /^\| /{c++} NR>s && /^$/ && c{print c; exit}' "$f")
    actual=$(( ${actual:-1} - 1 ))
    if [ "$claimed" != "$actual" ]; then
      echo "  DRIFT   $(basename "$f") L$hdr_ln claims $claimed, table has $actual"; fail=1
    fi
  done < <(grep -nE '^#+ .*\([0-9]+[^)]*skills?\)' "$f")
done

echo "== size: SKILL.md under the 5,000-token compaction re-attach cap =="
# ponytail: chars/4 estimates tokens; 16000 chars leaves ~1000 tokens of margin. Use a tokenizer if it gets close.
chars=$(wc -c <"$DOC")
[ "$chars" -le 16000 ] || { echo "  BIG     SKILL.md is $chars chars (~$((chars / 4)) tokens); keep it under 16000"; fail=1; }

echo "== session card: what the SessionStart hook prints, each section within budget, $CARD_MAX chars in all =="
grep -q '<!-- session-card-end' "$DOC" || { echo "  MISSING the session-card-end marker in SKILL.md"; fail=1; }
card_part() {  # print the card lines of section $1: intro, rules, routes, pointer or all
  sh "$HERE/scripts/session-card.sh" | awk -v want="$1" 'BEGIN { s = "intro" }
    /^## House rules/ { s = "rules" }
    /^## Route the task/ { s = "routes" }
    s == "routes" && /^\|/ { t = 1 }
    s == "routes" && t && !/^\|/ { s = "pointer" }
    want == "all" || s == want'
}
budget() {  # $1 = label, $2 = section, $3 = budget
  local n=$(( $(card_part "$2" | wc -m) ))
  [ "$n" -le "$3" ] || { echo "  BIG     $1 is $n chars, $((n - $3)) over its budget of $3; one in, one out (reference/maintaining.md)"; fail=1; }
}
budget "card intro" intro "$CARD_INTRO_MAX"
budget "card house rules" rules "$CARD_RULES_MAX"
budget "card routes table" routes "$CARD_ROUTES_MAX"
budget "card pointer and closing lines" pointer "$CARD_POINTER_MAX"
budget "whole card" all "$CARD_MAX"

[ $fail -eq 0 ] && echo "OK — routes clean." || echo "drift found (see above)."
exit $fail
