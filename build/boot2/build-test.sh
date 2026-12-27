#!/bin/bash
# rebuild every test image from out/uboot2.itb
cd "$(dirname "$0")" && set -e
python3 pack.py slot out/slot-A.ubi out/uboot2.itb out/linux.itb out/root-A.sqfs
python3 pack.py package out/fw-B.itb out/linux.itb out/root-B.sqfs out/uboot2.itb B
python3 pack.py package out/fw-plain.itb out/linux.itb out/root-B.sqfs "" PLAIN
python3 pack.py package out/fw-big.itb out/linux.itb out/root-big.sqfs out/uboot2.itb BIG
python3 pack.py package out/fw-bigwipe.itb out/linux.itb out/root-big.sqfs out/uboot2.itb BIG wipe
python3 mkbad.py > /dev/null
