# CLI behaviour: save-claim without save, list content, missing key
cd /tmp/claude-1000/s/196745769850/scratchpad/agents/B/app; source ../../../harness/env.sh; export LOG_LEVEL=CRITICAL COLUMNS=110
CLI='import sys; sys.path[:0]=[".", "'$HARNESS'"]; import os; os.environ["FAKE_LLM_URL"]="http://127.0.0.1:8741/v1"; import patch_llm, main; main.main()'
reset(){ curl -s -X POST http://127.0.0.1:8741/_script -d "$1" >/dev/null; }
echo "== C1 normal CLI run where save_report is never called"; rm -rf output; reset '{}'
timeout 100 $VENV/bin/python -c "$CLI" -t "solar panels" 2>&1 | tail -4; echo "exit=${pipestatus[1]}${PIPESTATUS[0]}"; echo "output dir: $(ls output 2>&1)"
echo "== C2 list content"; reset '{"reporter":[{"content":[{"type":"text","text":"# R"}]}]}'
timeout 100 $VENV/bin/python -c "$CLI" -t "solar" 2>&1 | tail -6
echo "== C3 no API key"; OPENROUTER_API_KEY= timeout 100 $VENV/bin/python -c "$CLI" -t "solar" > /tmp/claude-1000/s/196745769850/scratchpad/agents/B/tests/c3.out 2>&1; echo "exit=$?"; grep -n "Error during research\|Traceback\|MissingKeyError" /tmp/claude-1000/s/196745769850/scratchpad/agents/B/tests/c3.out; wc -l < /tmp/claude-1000/s/196745769850/scratchpad/agents/B/tests/c3.out
