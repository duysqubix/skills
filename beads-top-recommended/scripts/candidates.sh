#!/usr/bin/env bash
# One deterministic pass over a beads repo's open work, for the beads-top-recommended skill.
#
# Usage: candidates.sh <repo>           ranking pass: every ready bead and every in-progress bead
#        candidates.sh --audit <repo>   audit pass: every bead that is not closed
#        candidates.sh --self-test      check the id matcher and the flags, print "ok" or fail
#
# Prints one TSV row per bead:
#   id  priority  type  status  labels  created  updated  days  commits  prs  flags  title
# days    = whole days since the bead was last updated.
# commits = commits on the default branch whose message names the id.
# prs     = open pull requests whose title, branch or body names the id.
# flags   = stale-claim  in progress and untouched for 14 days or more
#           quiet        not in progress and untouched for 60 days or more
#           in-commits   named by a commit on the default branch, but still open
#           in-pr        named by an open pull request
#           issue-closed its external ref gh-N is a closed GitHub issue
# Ids match whole: x.1 never matches x.10, and x never matches x.1. Dates are UTC days.
# "?" means a count could not be taken; stderr says why. A first "#" line names the branch and
# commit the counts came from. One call per source: bd, git log, gh pr list, gh issue list.
# It fetches the default branch and changes nothing else. It never prints bead descriptions or
# comments: the agent reads those per bead with bd show.
# Needs: bd, jq, awk; gh (signed in) for the pull request and issue columns.
set -euo pipefail

GIT=/usr/bin/git # a command wrapper may rewrite plain `git` output
[ -x "$GIT" ] || GIT=$(command -v git)

# count_named IDS RECORDS: for each id (one per line in IDS), print "id<TAB>n", where n is how
# many records in RECORDS (separated by ASCII RS, \036) name it. An id names a record only when
# it is not glued to other id characters: x.1 does not match x.10, and x does not match x.1.
count_named() {
  awk -v IDS="$1" '
    function named(t, id,   i, p, L, b, a, a2) {
      L = length(id); i = 0
      while ((p = index(substr(t, i + 1), id)) > 0) {
        i += p
        b = (i > 1) ? substr(t, i - 1, 1) : ""
        a = substr(t, i + L, 1); a2 = substr(t, i + L + 1, 1)
        if (b !~ /[A-Za-z0-9_.-]/ && a !~ /[A-Za-z0-9_]/ && !(a ~ /[.-]/ && a2 ~ /[A-Za-z0-9_]/)) return 1
      }
      return 0
    }
    BEGIN { while ((getline line < IDS) > 0) if (line != "") ids[++n] = line; close(IDS); RS = "\036" }
    { for (k = 1; k <= n; k++) if (named($0, ids[k])) c[ids[k]]++ }
    END { for (k = 1; k <= n; k++) print ids[k] "\t" (c[ids[k]] + 0) }' "$2"
}

# rows BEADS COMMITS PRS ISSUES NOW: the TSV rows (no header). COMMITS and PRS are count_named
# output (empty file = "?"), ISSUES is a {"<number>": "OPEN"|"CLOSED"} map, NOW is epoch seconds.
rows() {
  jq -r --rawfile c "$2" --rawfile p "$3" --slurpfile iss "$4" --argjson now "$5" '
    def counts(s): s | split("\n") | map(select(length > 0) | split("\t") | {(.[0]): .[1]}) | add // {};
    def num(x): (x | tonumber?) // 0;
    counts($c) as $C | counts($p) as $P | $iss[0] as $I
    | .[]
    | ((((.updated_at // .created_at)[:19] + "Z") | fromdateiso8601) as $u | ($now - $u) / 86400 | floor) as $d
    | ($C[.id] // "?") as $cm | ($P[.id] // "?") as $pr
    | ((((.external_ref // "") | capture("^gh-(?<n>[0-9]+)$") | .n)) // "") as $gh
    | [ (if .status == "in_progress" and $d >= 14 then "stale-claim" else empty end),
        (if .status != "in_progress" and $d >= 60 then "quiet" else empty end),
        (if num($cm) > 0 then "in-commits" else empty end),
        (if num($pr) > 0 then "in-pr" else empty end),
        (if $gh != "" and $I[$gh] == "CLOSED" then "issue-closed" else empty end) ] as $f
    | [.id, (.priority | tostring), .issue_type, .status, ((.labels // []) | join(",")),
       (.created_at // "")[:10], (.updated_at // "")[:10], ($d | tostring), $cm, $pr, ($f | join(",")),
       (.title | gsub("[\t\r\n]+"; " ") | if length > 90 then .[:89] + "…" else . end)]
    | @tsv' "$1"
}

self_test() {
  local t=$tmp want got
  printf 'x-ab.1\nx-ab.10\nx-ab\nx-ab.2\nx-ab.12\n' > "$t/ids"
  printf 'Fix the reader (x-ab.1)\036Close x-ab.10 and x-ab.2.\036Merge x-ab.1, then x-ab.12\036Epic x-ab: done, not x-abc or y-x-ab\036' > "$t/rec"
  want=$(printf 'x-ab.1\t2\nx-ab.10\t1\nx-ab\t1\nx-ab.2\t1\nx-ab.12\t1')
  got=$(count_named "$t/ids" "$t/rec")
  [ "$got" = "$want" ] || { printf 'matcher FAILED\nwant:\n%s\ngot:\n%s\n' "$want" "$got" >&2; return 1; }
  # Flags on a fixed clock (2026-01-01T00:00:00Z), one bead per rule.
  local b='"priority":2,"issue_type":"bug","created_at":"2025-01-01T00:00:00Z","title":"t"'
  printf '[{"id":"a","status":"in_progress","updated_at":"2025-12-10T00:00:00Z",%s},
{"id":"b","status":"open","updated_at":"2025-10-01T00:00:00Z",%s},
{"id":"c","status":"open","updated_at":"2025-12-25T00:00:00Z","external_ref":"gh-7",%s},
{"id":"d","status":"blocked","updated_at":"2025-12-31T00:00:00Z","external_ref":"gh-8",%s},
{"id":"e","status":"in_progress","updated_at":"2025-12-20T00:00:00Z",%s}]' "$b" "$b" "$b" "$b" "$b" > "$t/b.json"
  printf 'a\t0\nb\t1\nc\t0\ne\t0\n' > "$t/c"; printf 'c\t1\n' > "$t/p"
  printf '{"7":"CLOSED","8":"OPEN"}' > "$t/iss"
  want=$(printf 'a\t22\t0\tstale-claim\nb\t92\t1\tquiet,in-commits\nc\t7\t0\tin-pr,issue-closed\nd\t1\t?\t\ne\t12\t0\t')
  got=$(rows "$t/b.json" "$t/c" "$t/p" "$t/iss" 1767225600 | cut -f1,8,9,11)
  [ "$got" = "$want" ] || { printf 'flags FAILED\nwant:\n%s\ngot:\n%s\n' "$want" "$got" >&2; return 1; }
  echo ok
}

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
mode=ranking
case "${1:-}" in
  --self-test) self_test; exit ;;
  --audit) mode=audit; shift ;;
esac
repo=${1:?usage: candidates.sh [--audit] <repo> | --self-test}
cd "$repo"

# 1. The beads, once each.
if [ "$mode" = audit ]; then
  bd list --status open,in_progress,blocked,deferred --limit 0 --json > "$tmp/b1.json"
  echo '[]' > "$tmp/b2.json"
else
  bd ready --limit 0 --json > "$tmp/b1.json"
  bd list --status in_progress --limit 0 --json > "$tmp/b2.json"
fi
jq -s 'map(. // []) | add | unique_by(.id) | sort_by(.priority, .created_at)' "$tmp/b1.json" "$tmp/b2.json" > "$tmp/beads.json"
jq -r '.[].id' "$tmp/beads.json" > "$tmp/ids"

# 2. Commits on the default branch that name each id.
branch=$(gh repo view --json defaultBranchRef -q .defaultBranchRef.name 2>/dev/null || true)
[ -n "$branch" ] || branch=$($GIT symbolic-ref --short refs/remotes/origin/HEAD 2>/dev/null | sed 's|^origin/||' || true)
[ -n "$branch" ] || branch=main
$GIT fetch -q origin "$branch" 2>/dev/null || echo "warn: could not fetch origin/$branch; counting from the local copy" >&2
ref=origin/$branch; head='not found'
: > "$tmp/c"
if $GIT rev-parse -q --verify "$ref^{commit}" > /dev/null; then
  $GIT log "$ref" --format='%B%x1e' > "$tmp/commits"
  count_named "$tmp/ids" "$tmp/commits" > "$tmp/c"
  head=$($GIT log -1 --format='%h, committed %cI' "$ref")
else
  echo "warn: no $ref here; commit counts are ?" >&2
fi

# 3. Open pull requests that name each id: one list call, matched with the same rule.
: > "$tmp/p"; prs='?'
if gh pr list --state open --limit 1000 --json number,title,headRefName,body > "$tmp/prs.json" 2>/dev/null; then
  jq -j '.[] | "\(.title)\n\(.headRefName)\n\(.body // "")\u001e"' "$tmp/prs.json" > "$tmp/prs"
  count_named "$tmp/ids" "$tmp/prs" > "$tmp/p"
  prs=$(jq length "$tmp/prs.json")
else
  echo "warn: gh pr list failed (no GitHub remote or not signed in); pull request counts are ?" >&2
fi

# 4. GitHub issues by number, for the gh-N external refs.
# shortcut: the newest 1000 issues only; raise --limit for a repo with more.
echo '{}' > "$tmp/iss"; issues='?'
if gh issue list --state all --limit 1000 --json number,state > "$tmp/issues.json" 2>/dev/null; then
  jq 'map({(.number | tostring): .state}) | add // {}' "$tmp/issues.json" > "$tmp/iss"
  issues=$(jq length "$tmp/issues.json")
else
  echo "warn: gh issue list failed; no issue-closed flags" >&2
fi

printf '# repo %s, %s pass, default branch %s at %s; %s beads, %s open pull requests, %s issues read\n' \
  "$(basename "$PWD")" "$mode" "$ref" "$head" "$(jq length "$tmp/beads.json")" "$prs" "$issues"
printf 'id\tpriority\ttype\tstatus\tlabels\tcreated\tupdated\tdays\tcommits\tprs\tflags\ttitle\n'
rows "$tmp/beads.json" "$tmp/c" "$tmp/p" "$tmp/iss" "$(date +%s)"
