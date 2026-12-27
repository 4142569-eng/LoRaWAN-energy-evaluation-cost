# LoRaWAN crypto cost on Cortex-M0+

Code and data for "Evaluating the energy cost of cryptographic protection in LoRaWAN end devices".

Tested on Linux (Ubuntu 24.04).

Requirements: clang/ld.lld 18, llvm binutils, gcc (host build), Python 3 with numpy, pandas, matplotlib, git.

## Reproduce
```
sh build.sh                       # image 1: own AES/CMAC/Ascon code
gcc -O2 -w src/host_test.c src/bench.c src/aes.c src/lorawan.c src/ascon.c -o out/host_test
out/host_test ref > out/host_ref.txt      # test vectors + reference outputs
out/host_test all > out/host_ref_all.txt
python3 sim/run_bench.py            # out/cycles_m0plus.csv
python3 sim/run_sweep.py            # out/sweep_m0plus_Os.csv
sh ext/fetch.sh                     # LoRaMac-node 4.7.1 and ascon-c at fixed revisions
sh build_ext.sh                   # image 2: LoRaMac-node crypto, Ascon-AEAD128 (SP 800-232)
python3 sim/run_ext.py Os           # out/ext_cycles_Os.csv + 3 x 1089 Ascon KAT vectors in the ISS
python3 sim/run_ext.py O2
python3 sim/run_loramac_sweep.py   # out/sweep_loramac_Os.csv, 1..222 bytes
python3 sim/analysis.py             # energy, lifetime, capacity, forgery tables and figures
python3 sim/revision_analysis.py    # TX-current range, RX2 at SF12, confirmed traffic, backend attacker
```
`sim/analysis_paper_figs.py` is `analysis.py` with the figure style of the paper (set LIBERTINUS_DIR to the font folder).

## Contents
- `src/` firmware; `sim/` ARMv6-M instruction-set simulator and analysis; `hw/` FIT IoT-LAB firmware and comparison
- `out/iotlab/*.log` raw board logs (B-L072Z-LRWAN1), see `hw/README_IOTLAB.md`; `out/hw_validation.csv` board vs. simulator
- `ext/` build glue for third-party code, which is fetched and not redistributed

The LoRaMac-node and Ascon-AEAD128 counts were obtained in the simulator only, not on the board.

## License and citation
MIT, see `LICENSE`. LoRaMac-node and ascon-c have their own licenses and are not part of this repository.
To cite this work, see `CITATION.cff`.
