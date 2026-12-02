#!/usr/bin/env bash
# Render a refinement-board page locally with sample comments and answers, then screenshot it.
#
# Usage: preview.sh <page.html> <out-dir> [width]
#   Writes <out-dir>/preview.html (the page plus a stand-in for claude.ai's db and user),
#   <out-dir>/top.png (strip, header, picture) and <out-dir>/items.png (header hidden, so the
#   first cards and their threads show). The stand-in gives the first five threads one of
#   each status (waiting on Claude, your turn with quick replies and a New reply, ready to
#   file, settled, folded) and adds two sample questions: one answered inside the first card,
#   one open at the top.
# Needs: python3 and a headless Chromium (Playwright's chrome-headless-shell, or chromium /
#   google-chrome on PATH). Exit 2 = no browser found, 3 = bad arguments.
# Prints WARN lines for literal \' or \" in page text outside <script>/<style> (a scripted patch
#   gone wrong); fix them before publishing.
set -euo pipefail

page=${1:-}; out=${2:-}; width=${3:-1280}
if [ -z "$page" ] || [ -z "$out" ] || [ ! -f "$page" ]; then
  echo "usage: preview.sh <page.html> <out-dir> [width]" >&2; exit 3
fi

browser=$(find "$HOME/.cache/ms-playwright" -type f -name chrome-headless-shell 2>/dev/null | sort -V | tail -1 || true)
if [ -z "$browser" ]; then
  for b in chromium chromium-browser google-chrome; do
    if command -v "$b" >/dev/null 2>&1; then browser="$b --headless=new"; break; fi
  done
fi
if [ -z "$browser" ]; then
  echo "no headless Chromium found; install one with: npx playwright install chromium-headless-shell" >&2; exit 2
fi

mkdir -p "$out"
out=$(cd "$out" && pwd)

python3 - "$page" "$out" <<'PY'
import sys
import re
page, out = sys.argv[1], sys.argv[2]
src = open(page, encoding="utf-8").read()
# Scripted patches (re.sub replacement strings) can leave literal backslashes in page text.
text = re.sub(r"<(script|style)\b.*?</\1>", "", src, flags=re.S | re.I)
for m in re.finditer(r"\\['\"]", text):
    line = text.count("\n", 0, m.start()) + 1
    print(f"WARN: stray backslash before a quote outside <script>/<style>, near line {line}: "
          f"{text[max(0, m.start() - 30):m.end() + 10]!r}", file=sys.stderr)
stub = r'''<script>
window.claude={use:async(name)=>{
 const items=[...document.querySelectorAll(".thread[data-item]")].map(e=>e.dataset.item);
 const now=Date.now(),ago=m=>new Date(now-m*60000).toISOString();
 const N=[];
 if(items[0])N.push({id:"p1",d:{item:items[0],who:"person",text:"Sample comment: can this ship without the cloud change?",at:ago(30),by:"me",owner:true}});
 if(items[1]){N.push({id:"p2",d:{item:items[1],who:"person",text:"Sample comment: split this in two.",at:ago(40),by:"me",owner:true}});N.push({id:"c2",d:{item:items[1],who:"claude",text:"Sample reply: split into two items (see https://example.com/board). Which one goes first?",round:2,choices:["Item A first","Item B first"],at:ago(8)}});}
 if(items[2])N.push({id:"p3",d:{item:items[2],who:"person",text:"Ready to file.",final:true,at:ago(20),by:"me",owner:true}});
 if(items[3])N.push({id:"c4",d:{item:items[3],who:"claude",text:"Sample reply: filed as ABC-123.",settled:true,round:1,at:ago(90)}});
 if(items[4])N.push({id:"c5",d:{item:items[4],who:"claude",text:"Sample reply: folded into the first item.",settled:true,merged_into:items[0],round:2,at:ago(7)}});
 const opts=[{id:"a",label:"Option A",detail:"Why it is the better pick.",recommended:true},{id:"b",label:"Option B",detail:"What it costs."}];
 const Q=[{id:"q1",d:{order:1,title:"Decision 1. Sample: which way should this item go?",context:"One line of context, with its source.",item:items[0]||"",options:opts,answer:{choice:"a",note:"Sample note",at:ago(5)}}},
          {id:"q2",d:{order:2,title:"Decision 2. Sample: an open question for the whole list",context:"Shown at the top because it names no item.",options:opts}}];
 const meta={fromCache:false,hasPendingWrites:false};
 const snap=a=>({metadata:meta,docs:a.map(x=>({id:x.id,exists:true,data:()=>x.d,metadata:meta}))});
 if(name==="user")return{id:async()=>"me",isOwner:async()=>true};
 if(name==="db")return{collection:c=>({onSnapshot:cb=>{setTimeout(()=>cb(snap(c==="notes"?N:c==="questions"?Q:[])),50);return()=>{};},add:async()=>({})}),doc:()=>({set:async()=>{},update:async()=>{},delete:async()=>{}})};
 return null;}};
</script>'''
html = src.replace("</head>", stub + "\n</head>", 1)
open(f"{out}/preview.html", "w", encoding="utf-8").write(html)
open(f"{out}/preview-items.html", "w", encoding="utf-8").write(
    html.replace("</head>", "<style>header{display:none}</style>\n</head>", 1))
PY

shot() { # $1 = html file, $2 = png
  # shellcheck disable=SC2086  # $browser may carry a flag
  timeout 60 $browser --no-sandbox --hide-scrollbars --virtual-time-budget=5000 \
    --window-size="$width,1700" --screenshot="$2" "file://$1" >/dev/null 2>&1 || true
  [ -s "$2" ] || { echo "screenshot failed: $2" >&2; return 1; }
}
shot "$out/preview.html" "$out/top.png"
shot "$out/preview-items.html" "$out/items.png"
echo "$out/top.png"
echo "$out/items.png"
