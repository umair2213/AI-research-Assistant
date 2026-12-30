source ../../harness/env.sh
export LANGSMITH_ENDPOINT=http://127.0.0.1:8634 LANGCHAIN_ENDPOINT=http://127.0.0.1:8634
nohup $VENV/bin/python ls_capture.py > ls.log 2>&1 & LS=$!; echo $LS > ls.pid; sleep 1
for mode in A B; do
  : > ls_capture.bin
  if [ $mode = A ]; then E=(LANGSMITH_TRACING=true LANGSMITH_API_KEY=lsv2_pt_fakefakefake0000 LANGCHAIN_TRACING_V2= LANGCHAIN_API_KEY=); else E=(LANGCHAIN_TRACING_V2=true LANGCHAIN_API_KEY=lsv2_pt_fakefakefake0000 LANGSMITH_TRACING=); fi
  echo "== mode $mode: ${E[*]}"
  env "${E[@]}" $VENV/bin/python t_ls.py 2>t_ls_$mode.err >/dev/null; echo rc=$?
  grep -i 'langsmith tracing' t_ls_$mode.err
  echo "captured bytes=$(stat -c %s ls_capture.bin)"
  for c in TOPIC-CANARY REPORT-CANARY DRAFT-CANARY INSTRUCTION-CANARY INTERNAL-ONLY-CANARY UITYPEDKEY fake-test-key; do printf '  %s: %s\n' $c $(grep -a -c -- $c ls_capture.bin); done
  cp ls_capture.bin ls_capture_$mode.bin
done
kill $LS
