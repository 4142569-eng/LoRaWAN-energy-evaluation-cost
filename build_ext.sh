#!/bin/sh
# Second image: LoRaMac-node soft-se crypto and Ascon-AEAD128 (run ext/fetch.sh first).
set -e
cd "$(dirname "$0")"
L=ext/LoRaMac-node/src; A=ext/ascon-c/crypto_aead/asconaead128/ref
INC="-Iext/stubs -I$L/mac -I$L/boards -I$L/system -I$L/radio -I$L/peripherals/soft-se -I$L/mac/region -I$A -Iext/ascon-c/tests"
for OPT in O2 Os; do
  F="--target=armv6m-none-eabi -mcpu=cortex-m0plus -mthumb -$OPT -ffreestanding -fno-builtin -ffunction-sections -fdata-sections -w"
  D=out/obj_$OPT; mkdir -p $D
  clang $F -DSOFT_SE $INC -c src/bench_ext.c -o $D/bench_ext.o
  for f in aes cmac soft-se; do clang $F -DSOFT_SE $INC -c $L/peripherals/soft-se/$f.c -o $D/lm_$f.o; done
  clang $F -c ext/util_min.c -o $D/util.o
  clang $F $INC -c $A/aead.c -o $D/ascon_ref.o
  for f in ascon ascon_sp800232 rt; do clang $F -c src/$f.c -o $D/$f.o; done
  ld.lld -T src/link.ld --gc-sections --undefined=bench --undefined=bench_setup --undefined=bench_prepare --undefined=kat $D/*.o -o out/bench_ext_$OPT.elf
  llvm-nm -S out/bench_ext_$OPT.elf > out/bench_ext_$OPT.sym
  llvm-size out/bench_ext_$OPT.elf
done
