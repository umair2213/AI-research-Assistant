#!/bin/bash
# Repeats concurrent cold starts to measure how often Chroma initialisation fails.
D=/tmp/claude-1000/s/196745769850/scratchpad/agents/E/scripts
echo "--- fresh chroma_db, new process each trial ---"
for i in 1 2 3; do for a in "1 0" "2 0" "2 1.2" "2 3" "4 0.1" "8 0"; do $D/run.sh trace_chroma.py $a fresh 2>/dev/null; done; done
$D/run.sh trace_chroma.py 1 0 fresh >/dev/null 2>&1
echo "--- existing chroma_db, new process each trial ---"
for i in 1 2 3 4; do for a in "2 0" "4 0" "8 0"; do $D/run.sh trace_chroma.py $a keep 2>/dev/null; done; done
