#!/bin/bash
# run_page.sh <score.yaml> <page> [model]   one headless Claude Code worker for one page. Finished pages are skipped; a worker
# cut off by the usage limit is resumed in its own session. After a failure no new page is started (workers/STOP).
Y=$(readlink -f "$1"); P=$2; MODEL=${3:-claude-sonnet-5-6}; NN=$(printf %02d "$P"); D=$(dirname "$Y")
SK=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd); R=$(cd "$SK/../../.." && pwd); cd "$R" || exit 1
L=$D/workers; mkdir -p "$L" "$D/pages"; J=$L/p$NN.json
[ -e "$L/STOP" ] && exit 0
get() { python3 -c "import json,sys;d=json.load(open(sys.argv[1]));print(d[sys.argv[2]])" "$J" "$1" 2>/dev/null; }
[ "$(get is_error)" = False ] && exit 0
M=$(uv run python -c "
import sys; from scoremidi.common import load_score; from scoremidi.analyze import measures
m=[t['m'] for t in measures(load_score(sys.argv[1])) if t['page']==int(sys.argv[2])]; print(f'm{min(m)}-m{max(m)}')" "$Y" "$P") || exit 1
PROMPT="Open $SK/SUBAGENT_PROMPT.md and carry out the per-page worker prompt (the fenced block) exactly, with REPO=$R, YAML=$Y, SCORE_DIR=$D, PAGE=$P, NN=$NN, measures $M. Your working directory is already the repository; run \`uv run scoremidi ...\` directly, without cd or shell loops/variables. Do it yourself, without subagents. If $D/pages/p$NN.txt already exists, it is your own unfinished work: continue it."
SID=$(get session_id); RES=(); [ -n "$SID" ] && RES=(--resume "$SID") && PROMPT="Continue where you were cut off by the usage limit and finish the page as instructed."
claude -p "$PROMPT" "${RES[@]}" --model "$MODEL" --output-format json --permission-mode acceptEdits --add-dir "$D" \
  --allowedTools "Read" "Write" "Edit" "Bash(uv run scoremidi zoom:*)" "Bash(uv run scoremidi heads:*)" "Bash(uv run scoremidi verify:*)" "Bash(grep:*)" "Bash(ls:*)" "Bash(cat:*)" "Bash(sed -n:*)" "Bash(head:*)" "Bash(tail:*)" "Bash(wc:*)" \
  --disallowedTools "Agent" "WebSearch" "WebFetch" > "$J.tmp" 2> "$L/p$NN.err" < /dev/null
[ -s "$J.tmp" ] && mv "$J.tmp" "$J"
[ "$(get is_error)" = False ] || echo "page $P failed: $(get result | head -c 200)" | tee -a "$L/STOP"
