#!/bin/bash
# Full regression in the emulator. Logs: out/t_*.log, summary on stdout.
cd "$(dirname "$0")"; mkdir -p out
python3 -u t_env.py > out/t_env.log 2>&1        # also creates merged-clean.nand for t_rescue
for t in stock policy flash merge rescue web browser; do timeout 2400 python3 -u t_$t.py > out/t_$t.log 2>&1 & done; wait
for s in settings merge dual-update merged-update; do timeout 2400 python3 -u t_power.py $s ${1:-40} > out/t_power-$s.log 2>&1; done
grep -hE '^(PASS|FAIL)|Traceback|Error' out/t_*.log | sort | uniq -c | sort -rn; tail -n +2 -q out/t_power-*.log; echo ALL DONE
