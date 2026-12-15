#!/usr/bin/env bash
# One deterministic pass over a beads repo's open work, for the top-five-beads skill.
#
# Usage: candidates.sh <repo>        print the candidates as TSV on stdout
#        candidates.sh --self-test   check the id matcher, print "ok" or fail
#
# Reads every ready bead (bd ready) and every in-progress bead, then prints one row each:
#   id  priority  type  status  labels  created  updated  commits  prs  title
# commits = commits on the default branch whose message names the id.
# prs     = open pull requests whose title, branch or body names the id (one gh call, matched here).
# Dates are UTC days. "?" means that count could not be taken (no branch, no gh); stderr says why.
# A first line starting with "#" names the branch and commit the counts were taken from.
# It never prints bead descriptions or comments: the agent reads those per pick with bd show.
# It changes nothing in the tracker; it fetches the default branch so the counts are current.
# Needs: bd, jq, awk; gh (signed in) for the pull request counts.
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

self_test() {
  local t=$tmp
  printf 'x-ab.1\nx-ab.10\nx-ab\nx-ab.2\nx-ab.12\n' > "$t/ids"
  printf 'Fix the reader (x-ab.1)\036Close x-ab.10 and x-ab.2.\036Merge x-ab.1, then x-ab.12\036Epic x-ab: done, not x-abc or y-x-ab\036' > "$t/rec"
  local want got
  want=$(printf 'x-ab.1\t2\nx-ab.10\t1\nx-ab\t1\nx-ab.2\t1\nx-ab.12\t1')
  got=$(count_named "$t/ids" "$t/rec")
  [ "$got" = "$want" ] || { printf 'self-test FAILED\nwant:\n%s\ngot:\n%s\n' "$want" "$got" >&2; return 1; }
  echo ok
}

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
if [ "${1:-}" = --self-test ]; then self_test; exit; fi
repo=${1:?usage: candidates.sh <repo> | --self-test}
cd "$repo"

# 1. The beads: ready ones and in-progress ones, once each.
bd ready --limit 0 --json > "$tmp/ready.json"
bd list --status in_progress --limit 0 --json > "$tmp/ip.json"
jq -s 'map(. // []) | add | unique_by(.id) | sort_by(.priority, .created_at)' "$tmp/ready.json" "$tmp/ip.json" > "$tmp/beads.json"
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

printf '# repo %s, default branch %s at %s; %s ready, %s in progress, %s open pull requests\n' \
  "$(basename "$PWD")" "$ref" "$head" "$(jq length "$tmp/ready.json")" "$(jq length "$tmp/ip.json")" "$prs"
printf 'id\tpriority\ttype\tstatus\tlabels\tcreated\tupdated\tcommits\tprs\ttitle\n'
jq -r --rawfile c "$tmp/c" --rawfile p "$tmp/p" '
  def counts(s): s | split("\n") | map(select(length > 0) | split("\t") | {(.[0]): .[1]}) | add // {};
  counts($c) as $C | counts($p) as $P
  | .[]
  | [.id, (.priority | tostring), .issue_type, .status, ((.labels // []) | join(",")),
     (.created_at // "")[:10], (.updated_at // "")[:10], ($C[.id] // "?"), ($P[.id] // "?"),
     (.title | gsub("[\t\r\n]+"; " ") | if length > 90 then .[:89] + "…" else . end)]
  | @tsv' "$tmp/beads.json"
