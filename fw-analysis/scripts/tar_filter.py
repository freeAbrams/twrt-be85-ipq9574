#!/usr/bin/env python3
"""Stream a (possibly nested) tarball from stdin, write the full member list,
and extract only small files whose path matches interesting patterns."""
import io, os, re, sys, tarfile

PAT = re.compile(r"(\.dtsi?$.*)|qcn92|qcn6|WIFI_FW|fw_version|bdwlan|amss|/m3\.bin$|regdb|"
                 r"openwrt_release|kernel.*version|config-5\.|config-6\.|/Makefile$|\.config$|"
                 r"board.*\.json$|profiles?/|target/linux/ipq", re.I)
DTS_KEEP = re.compile(r"ipq95|ipq9574|9574|al02|hb810|be85|deco", re.I)
MAX = 30 * 1024 * 1024

def want(name, size):
    if size > MAX:
        return False
    low = name.lower()
    if low.endswith((".dts", ".dtsi")):
        return bool(DTS_KEEP.search(name))
    if low.endswith("/makefile"):
        return "/linux-" in low and low.count("/") <= 4
    return bool(PAT.search(name))

def walk(fobj, outdir, prefix, listing, depth=0):
    with tarfile.open(fileobj=fobj, mode="r|*") as tf:
        for m in tf:
            name = prefix + m.name
            listing.write(f"{m.size}\t{name}\n")
            if not m.isfile():
                continue
            low = m.name.lower()
            if depth < 2 and m.size > 4096 and "/test" not in low and low.endswith((".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tar.xz")):
                try:
                    walk(tf.extractfile(m), outdir, name + "!/", listing, depth + 1)
                except Exception as e:
                    listing.write(f"#NESTED-ERROR {name}: {e}\n")
                continue
            if want(name, m.size):
                dst = os.path.join(outdir, name.replace("!/", "__/").lstrip("/").replace("..", "_"))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with open(dst, "wb") as o:
                    o.write(tf.extractfile(m).read())

if __name__ == "__main__":
    outdir = sys.argv[1]
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "_LISTING.txt"), "w") as listing:
        walk(sys.stdin.buffer, outdir, "", listing)
    print("done", outdir)
