#!/bin/bash
# usage: run.sh script.py [args]   (fake creds, private app copy as cwd)
S=/tmp/claude-1000/s/196745769850/scratchpad
source $S/harness/env.sh
export LOG_LEVEL=${LOG_LEVEL:-WARNING}
cd ${APP_DIR:-$S/agents/E/app} && exec $VENV/bin/python "$S/agents/E/scripts/$1" "${@:2}"
