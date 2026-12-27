#!/bin/sh
# Cross-compile the benchmark image for Cortex-M0+ (ARMv6-M) with clang/lld.
set -e
cd "$(dirname "$0")"
for OPT in O2 Os; do
  clang --target=armv6m-none-eabi -mcpu=cortex-m0plus -mthumb -$OPT -ffreestanding -fno-builtin \
    -nostdlib -Wl,-T,src/link.ld -Wl,--gc-sections -ffunction-sections -fdata-sections \
    -Wl,--undefined=bench -Wl,--undefined=bench_setup -Wl,--undefined=bench_prepare \
    src/bench.c src/aes.c src/lorawan.c src/ascon.c src/rt.c -o out/bench_m0p_$OPT.elf
  llvm-nm -S out/bench_m0p_$OPT.elf > out/bench_m0p_$OPT.sym
  llvm-objdump -d --no-show-raw-insn out/bench_m0p_$OPT.elf > out/bench_m0p_$OPT.lst
  llvm-size out/bench_m0p_$OPT.elf 2>/dev/null || true
done
