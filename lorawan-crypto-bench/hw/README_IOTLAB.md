# Validation on real hardware: FIT IoT-LAB st-lrwan1 nodes

The st-lrwan1 nodes (Saclay and Lille sites) are ST B-L072Z-LRWAN1 boards: STM32L072CZ (Cortex-M0+) with an
SX1276 radio, i.e. the platform modelled in the paper.

The firmware runs the same `bench()` code as the simulator. Cycles are counted with the SysTick timer, which is
clocked by the core. Three clock modes are used:

| Mode | Frequency | Flash wait states | Prefetch | Compared with |
|---|---|---|---|---|
| M0 | 16 MHz (HSI16) | 0 | off | ISS base count (should match exactly) |
| M1 | 32 MHz (PLL) | 1 | on | ISS one-wait-state estimate (used in the paper) |
| M2 | 32 MHz (PLL) | 1 | off | ISS one-wait-state estimate |

For each case the firmware also computes an FNV-1a hash of the ciphertext and the MIC/tag, which shows that the
result on the board equals the reference output.

Output goes to USART2 (115200 baud) as `R,<mode>,<scheme>,<len>,<raw>,<noop>,<hash>`. The full cycle repeats about
every 5 s.

## Files
- `../out/hw_lrwan1_Os.elf`, `../out/hw_lrwan1_O2.elf`: firmware images (rebuild with `hw/build_hw.sh`)
- `../out/hw_prediction_{Os,O2}.csv`: ISS prediction for these images (`hw/predict.py`)
- `../out/iotlab/lrwan1_{Os,O2}.log`: raw logs used in the paper (node st-lrwan1-10, Saclay)
- `compare_hw.py`: compares logs with the prediction and writes `../out/hw_validation.csv`

## Steps
1. Add your public SSH key to your IoT-LAB account.
2. Copy the images to the front end and log in:
   ```
   scp out/hw_lrwan1_Os.elf out/hw_lrwan1_O2.elf <login>@saclay.iot-lab.info:
   ssh <login>@saclay.iot-lab.info
   ```
3. On the front end (run `iotlab-auth -u <login>` once):
   ```
   iotlab-experiment submit -n lwbench -d 30 -l 1,archi=st-lrwan1:sx1276+site=saclay,hw_lrwan1_Os.elf
   iotlab-experiment wait
   ```
4. Record the output for about 30 s, then press Ctrl+C:
   ```
   serial_aggregator > lrwan1_Os.log
   ```
5. Repeat with the second image in the same experiment:
   ```
   iotlab-node --flash hw_lrwan1_O2.elf
   serial_aggregator > lrwan1_O2.log
   ```
6. Copy both logs back to `out/iotlab/` and run
   ```
   python3 hw/compare_hw.py out/iotlab/lrwan1_Os.log out/iotlab/lrwan1_O2.log
   ```

If Saclay is busy, use `site=lille` and `lille.iot-lab.info`.
