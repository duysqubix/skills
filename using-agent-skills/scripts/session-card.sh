#!/bin/sh
# SessionStart hook (matcher startup|clear|compact): print the top of the router, down to the
# session-card-end marker, so every session and every compaction starts with the house rules and routes.
# Claude Code swaps hook output over 10,000 characters for a file path; validate-routes.sh keeps each section within budget and the card under 9,000.
# Never blocks a session: on any failure it prints nothing and exits 0.
dir=$(cd "$(dirname "$0")/.." 2>/dev/null && pwd) || exit 0
f="$dir/SKILL.md"
[ -r "$f" ] || exit 0
printf '%s\n\n' "Skill router (using-agent-skills), printed by a session hook at startup and after compaction. Pick skills with it; invoke using-agent-skills for the family tables under these routes."
awk 'NR == 1 && /^---/ { fm = 1; next } fm && /^---/ { fm = 0; next } fm { next } /<!-- session-card-end/ { exit } { print }' "$f"
exit 0
