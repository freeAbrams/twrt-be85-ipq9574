#!/bin/bash
# Cross-compile the few C parts against the libraries of OpenWrt 23.05.5: libiwinfo + iwinfo, the rpcd modules that use it, logd, be85-fit
set -e
H=$(cd "$(dirname "$0")" && pwd); D=$H/..; S=$D/sysroot; O=$D/out/bin; T=$(ls -d $D/sdk/staging_dir/toolchain*/bin)
export STAGING_DIR=$D/sdk/staging_dir PATH=$T:$PATH; CC=aarch64-openwrt-linux-gcc; SO=20261216
if [ ! -e $S/ok ]; then
  # The libraries in the packages have no section headers, ld cannot use them.  Build link-time copies from the same
  # revisions with the same sonames; they are not shipped.
  rm -rf $S; mkdir -p $S/lib $S/inc
  (cd $D/src/libubox && git checkout -q 75a3b870); (cd $D/src/ubus && git checkout -q f787c97b); (cd $D/src/uci && git checkout -q 5781664d); (cd $D/src/libnl-tiny && git checkout -q bc92a280)
  ln -sfn $D/src/libubox $S/inc/libubox; cp $D/src/ubus/*.h $S/inc/; cp $D/src/uci/uci.h $D/src/uci/uci_blob.h $S/inc/; touch $S/inc/uci_config.h; cp -r $D/src/libnl-tiny/include $S/inc/nl
  I="-O1 -fPIC -shared -w -D_GNU_SOURCE -I$S/inc -I$S/inc/nl -I$S/inc/nl/libnl-tiny -Wl,--unresolved-symbols=ignore-all"
  (cd $D/src/libubox && $CC $I -Wl,-soname,libubox.so.20230523 -o $S/lib/libubox.so avl.c avl-cmp.c blob.c blobmsg.c uloop.c usock.c ustream.c ustream-fd.c vlist.c utils.c safe_list.c runqueue.c md5.c kvlist.c ulog.c base64.c udebug.c 2>/dev/null ||
    $CC $I -Wl,-soname,libubox.so.20230523 -o $S/lib/libubox.so avl.c avl-cmp.c blob.c blobmsg.c uloop.c usock.c ustream.c ustream-fd.c vlist.c utils.c safe_list.c runqueue.c md5.c kvlist.c ulog.c base64.c)
  (cd $D/src/ubus && $CC $I -DUBUS_UNIX_SOCKET=\"/var/run/ubus/ubus.sock\" -DUBUS_MAX_MSGLEN=1048576 -Wl,-soname,libubus.so.20230605 -o $S/lib/libubus.so libubus.c libubus-io.c libubus-obj.c libubus-sub.c libubus-req.c libubus-acl.c)
  (cd $D/src/uci && $CC $I -Wl,-soname,libuci.so -o $S/lib/libuci.so libuci.c file.c util.c delta.c parse.c blob.c)
  (cd $D/src/libnl-tiny && $CC $I -Wl,-soname,libnl-tiny.so.1 -o $S/lib/libnl-tiny.so *.c)
  (cd $S/lib; ln -sf libubox.so libubox.so.20230523; ln -sf libubus.so libubus.so.20230605; ln -sf libnl-tiny.so libnl-tiny.so.1)
  mkdir -p $S/inc/json-c; echo "typedef struct json_object json_object;" > $S/inc/json-c/json.h	# rpcd/plugin.h includes it, the two modules do not use it
  touch $S/ok
fi
CF="-O2 -pipe -mcpu=generic -fPIC -Wall -I$S/inc -I$S/inc/nl -I$S/inc/nl/libnl-tiny -D_GNU_SOURCE"; LF="-L$S/lib -Wl,-rpath-link,$S/lib -Wl,-z,now -Wl,-z,relro"
rm -rf $O; mkdir -p $O
cd $D/src/iwinfo; I="-Iinclude -std=gnu99 -fstrict-aliasing -DUSE_NL80211"
$CC $CF $I $LF -shared -Wl,-soname,libiwinfo.so.$SO -o $O/libiwinfo.so.$SO iwinfo_utils.c iwinfo_lib.c iwinfo_nl80211.c -luci -lubox -lubus -lnl-tiny -lm
ln -sf libiwinfo.so.$SO $O/libiwinfo.so
$CC $CF $I $LF -L$O -o $O/iwinfo iwinfo_cli.c -liwinfo -lnl-tiny -Wl,-rpath-link,$O
cd $D/src/rpcd; git checkout -q c07ab2f9; git show 469d7852:iwinfo.c > $D/out/rpcd-iwinfo.c
$CC $CF -Iinclude -I$D/src/iwinfo/include $LF -L$O -shared -o $O/rpcd-iwinfo.so $D/out/rpcd-iwinfo.c -liwinfo -lubox -lubus
L=$D/src/luci/libs/rpcd-mod-luci/src
sed "s#/usr/lib/libiwinfo.so\*#/usr/lib/libiwinfo.so.$SO#" $L/luci.c > $D/out/rpcd-luci.c
$CC $CF -I$D/src/rpcd/include -I$D/src/iwinfo/include $LF -shared -o $O/rpcd-luci.so $D/out/rpcd-luci.c -lubox -lubus -lnl-tiny -ldl
cd $D/src/ubox; $CC $CF -I$S/inc/libubox $LF -o $O/logd log/logd.c log/syslog.c -lubox -lubus
$CC -O2 -Wall -static -o $O/be85-fit $H/be85-fit.c
aarch64-openwrt-linux-strip $O/*.so.* $O/iwinfo $O/rpcd-*.so $O/logd $O/be85-fit; ls -la $O
