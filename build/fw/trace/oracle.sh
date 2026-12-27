#!/bin/bash
# oracle.sh <wireless config>: what the stock scripts would do with this config. Result in out/
W=$(cd "$(dirname "$0")" && pwd); mkdir -p $W/out; cp "$1" $W/cfg.tmp
timeout 200 docker run --rm --name be85trace --network none -v $W:/trace be85/owrt-x86:23.05.5 sh /trace/run.sh /trace/cfg.tmp || docker rm -f be85trace > /dev/null 2>&1
grep -vE '^(insmod|sysctl|ip link set dev mld|iw dev mld)' $W/out/calls.log
