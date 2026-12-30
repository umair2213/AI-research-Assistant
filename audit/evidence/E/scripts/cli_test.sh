#!/bin/bash
S=/tmp/claude-1000/s/196745769850/scratchpad; D=$S/agents/E
source $S/harness/env.sh; export LOG_LEVEL=CRITICAL
curl -s -X POST http://127.0.0.1:8721/_mode -d '{}' >/dev/null
cd $D/app; rm -rf output sessions
echo "== success path, model never calls save_report =="
$VENV/bin/python $D/scripts/cli.py "cli topic" 2>&1 | tail -6; echo "exit=$?  output/ exists: $(test -d output && ls output | wc -l || echo no)  sessions/ exists: $(test -d sessions && echo yes || echo no)"
echo "== provider returns 401 =="
curl -s -X POST http://127.0.0.1:8721/_mode -d '{"chat_status":401}' >/dev/null
$VENV/bin/python $D/scripts/cli.py "cli topic" > $D/results/cli_401.txt 2>&1; echo "exit=$? lines=$(wc -l < $D/results/cli_401.txt) traceback_lines_with_server_paths=$(grep -c "File \"/" $D/results/cli_401.txt)"
echo "== Ctrl+C during a run =="
curl -s -X POST http://127.0.0.1:8721/_mode -d '{"delay":20}' >/dev/null
# job control on, so the child gets the default SIGINT handler like an interactive shell
set -m
$VENV/bin/python $D/scripts/cli.py "cli topic" > $D/results/cli_sigint.txt 2>&1 & P=$!
sleep 6; T=$(date +%s.%N); kill -INT $P; wait $P; rc=$?
echo "exit=$rc after $(echo "$(date +%s.%N) - $T" | bc)s; traceback in output: $(grep -c Traceback $D/results/cli_sigint.txt)"
curl -s -X POST http://127.0.0.1:8721/_mode -d '{}' >/dev/null
