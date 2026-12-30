#!/bin/bash
S=/tmp/claude-1000/s/196745769850/scratchpad; D=$S/agents/D; source $S/harness/env.sh; cd $D/app
export COLUMNS=100
reset() { curl -s -X POST http://127.0.0.1:8761/_reset -d null >/dev/null; }
topic_sent() { curl -s http://127.0.0.1:8761/_log | $VENV/bin/python -c 'import json,sys; l=[e for e in json.load(sys.stdin) if "body" in e]; print("llm_calls=%d topic_sent=%r" % (len(l), l[0]["body"]["messages"][1]["content"].split(": ",1)[1][:80] if l else None))'; }
run() { label=$1; shift; reset; rm -rf output; echo "===== $label"; timeout 90 $VENV/bin/python $D/scripts/cli.py "$@" >$D/cli.out 2>$D/cli.err </dev/null; echo "exit=$?"; topic_sent; }
run help --help; cat $D/cli.out
run positional "Vector DBs"; grep -E "Starting|saved" $D/cli.out; echo "output/ files: $(ls output 2>/dev/null | wc -l)"; echo "--- full stdout"; cat $D/cli.out; echo "--- stderr"; head -20 $D/cli.err
run unquoted-words vector databases today
run --topic --topic "RAG"
run -t -t "RAG"
run "--topic=" --topic=
tail -3 $D/cli.err
run unknown-flag-before --verbose "my topic"; tail -2 $D/cli.err
run unknown-flag-after "my topic" --verbose
run short-unknown-flag -v "my topic"
run typo-flag --topc "my topic"
run markup-close "arrays a[/]"
tail -3 $D/cli.err; grep -c Traceback $D/cli.err
run markup-swallow "list[int] and [bold] generics"; grep Starting $D/cli.out
run whitespace "   "
grep -E "Starting|provide" $D/cli.out
echo "===== empty line at prompt"; reset; printf '\n' | timeout 60 $VENV/bin/python $D/scripts/cli.py >$D/cli.out 2>$D/cli.err; echo "exit=$?"; tail -2 $D/cli.out
echo "===== EOF at prompt"; reset; timeout 60 $VENV/bin/python $D/scripts/cli.py </dev/null >$D/cli.out 2>$D/cli.err; echo "exit=$?"; tail -4 $D/cli.err
echo "===== no API key"; reset; OPENROUTER_API_KEY= timeout 60 $VENV/bin/python $D/scripts/cli.py topic >$D/cli.out 2>$D/cli.err; echo "exit=$?"; grep -E "Error|No API" $D/cli.out; grep -c Traceback $D/cli.err; tail -3 $D/cli.err
echo "===== bad LLM_PROVIDER"; reset; LLM_PROVIDER=opnai timeout 60 $VENV/bin/python $D/scripts/cli.py topic >$D/cli.out 2>$D/cli.err; echo "exit=$?"; grep -c Traceback $D/cli.err; tail -3 $D/cli.err; grep -E "Error" $D/cli.out
echo "===== 401"; reset; curl -s -X POST http://127.0.0.1:8761/_script -d '[{"status":401,"message":"Incorrect API key","loop":true}]' >/dev/null; SECONDS=0; timeout 90 $VENV/bin/python $D/scripts/cli.py topic >$D/cli.out 2>$D/cli.err; echo "exit=$? after ${SECONDS}s"; grep -E "Error" $D/cli.out; echo "traceback frames on stderr: $(grep -c '^  File' $D/cli.err)"; grep -m3 '^  File' $D/cli.err
echo "===== 400 with bracket text"; reset; curl -s -X POST http://127.0.0.1:8761/_script -d '[{"status":400,"message":"bad value [/v1/x]","loop":true}]' >/dev/null; timeout 90 $VENV/bin/python $D/scripts/cli.py topic >$D/cli.out 2>$D/cli.err; echo "exit=$?"; grep -E "MarkupError|Error during" $D/cli.out $D/cli.err | head -5
echo "===== empty report"; reset; rm -rf output; curl -s -X POST http://127.0.0.1:8761/_script -d '[{},{},{"content":""}]' >/dev/null; timeout 90 $VENV/bin/python $D/scripts/cli.py topic >$D/cli.out 2>$D/cli.err </dev/null; echo "exit=$?"; sed -n '/Research Report/,$p' $D/cli.out
reset
