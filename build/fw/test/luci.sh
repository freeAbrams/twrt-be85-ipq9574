#!/bin/bash
# Runs t_luci.js in a container with a browser; the virtual machine (python3 test/t_wifi.py --keep) must be running.
# Image be85/browser: mcr.microsoft.com/playwright:v1.55.0-noble plus "npm i playwright@1.55.0" in /pw, NODE_PATH=/pw/node_modules
D=$(cd "$(dirname "$0")/.." && pwd); exec docker run --rm --network host --ipc host -u "$(id -u):$(id -g)" -e HOME=/tmp -e UILANG -v "$D/test:/w/test:ro" -v "$D/out:/w/out" be85/browser node "/w/test/${1:-t_luci.js}"
