#!/bin/bash
# new.sh <wireless config> [down]: run the new handler under the real netifd. Result in out2/
W=$(cd "$(dirname "$0")" && pwd); mkdir -p $W/out2; cp "$1" $W/cfg2.tmp; rm -rf $W/files $W/hc; cp -r $W/../files $W/files; cp -r $W/../x/hc $W/hc
timeout 150 docker run --rm --name be85new --network none --cap-add NET_ADMIN -v $W:/trace be85/owrt-x86:23.05.5 sh /trace/run2.sh /trace/cfg2.tmp $2 > $W/out2.log 2>&1 || { docker rm -f be85new > /dev/null 2>&1; tail -5 $W/out2.log; }
cat $W/out2/calls*.log
