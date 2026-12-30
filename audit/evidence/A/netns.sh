ip link set lo up 2>/dev/null
cd /tmp/claude-1000/s/196745769850/scratchpad/agents/A/app
APP_DIR=/tmp/claude-1000/s/196745769850/scratchpad/agents/A/app /tmp/claude-1000/s/196745769850/scratchpad/venv/bin/streamlit run /tmp/claude-1000/s/196745769850/scratchpad/harness/run_app.py --server.headless true --server.port 8631 --browser.gatherUsageStats false > ../st_ns.log 2>&1 &
P=$!; sleep 7; ss -ltnp | grep 8631; kill $P
