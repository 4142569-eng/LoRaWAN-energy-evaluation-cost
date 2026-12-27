#!/bin/sh
# Build the B-L072Z-LRWAN1 validation firmware (same crypto sources and flags as the ISS study).
set -e; cd "$(dirname "$0")/.."
for OPT in Os O2; do
  clang --target=armv6m-none-eabi -mcpu=cortex-m0plus -mthumb -$OPT -ffreestanding -fno-builtin \
    -nostdlib -ffunction-sections -fdata-sections -Wl,--gc-sections -Wl,-z,max-page-size=4 -Wl,-T,hw/link_hw.ld \
    hw/startup.c hw/hw_main.c src/bench.c src/aes.c src/lorawan.c src/ascon.c src/rt.c \
    -o out/hw_lrwan1_$OPT.elf
  llvm-objcopy -O binary out/hw_lrwan1_$OPT.elf out/hw_lrwan1_$OPT.bin
  llvm-nm -S out/hw_lrwan1_$OPT.elf > out/hw_lrwan1_$OPT.sym
  llvm-size out/hw_lrwan1_$OPT.elf
done
