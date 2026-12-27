#!/bin/bash
# Regenerates pkg/data: which .ko files each official kmod-* package holds, and the dependencies of the stock modules.
# Only needed when the OpenWrt release or the stock firmware changes.  Downloads about 1000 small packages one by one.
set -e
D=$(cd "$(dirname "$0")/.." && pwd); B=https://downloads.openwrt.org/releases/23.05.5/targets/armsr/armv8/packages; mkdir -p $D/x/kmods $D/pkg/data
curl -fsSL $B/Packages.gz | zcat | awk '$1=="Package:"{q=$2} q~/^kmod-/&&/^Filename/{print $2}' | while read -r f; do
  [ -s $D/x/kmods/$f ] || printf 'url = "%s/%s"\noutput = "%s"\n' $B $f $D/x/kmods/$f; done > $D/x/kmods.cfg
[ ! -s $D/x/kmods.cfg ] || curl -fsSL --retry 5 -K $D/x/kmods.cfg		# one connection: parallel requests hit the DNS rate limit at home
for f in $D/x/kmods/*.ipk; do n=${f##*/}; echo "${n%%_*} $(tar xzOf $f ./data.tar.gz | tar tz | grep '\.ko$' | sed 's#.*/##' | tr '\n' ' ')"; done > $D/pkg/data/kmod-files.txt
python3 - $D <<'P'
import glob, json, os, re, sys
D = sys.argv[1]; deps = {}
for f in sorted(glob.glob(D + '/../../fw-analysis/be85-stock-1.3.0/rootfs/lib/modules/5.4.213/*.ko')):
    x = re.search(rb'\0depends=([^\0]*)\0', open(f, 'rb').read())
    deps[os.path.basename(f)[:-3].replace('-', '_')] = [a.replace('-', '_') for a in x[1].decode().split(',') if a] if x else []
json.dump(deps, open(D + '/pkg/data/deps.json', 'w'))
P
