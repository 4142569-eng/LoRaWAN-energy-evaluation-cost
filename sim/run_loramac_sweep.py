"""LoRaMac-node uplink, payload sweep 1..222 B (-Os), checked against our own LoRaWAN code."""
import csv, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from m0plus_iss import make_machine
ROOT = os.path.join(os.path.dirname(__file__), "..")
ref = {}
for line in open(f"{ROOT}/out/host_ref_all.txt"):
    if line.startswith("REF"):
        _, s, l, fr, tg = line.split()
        if s == "0": ref[int(l)] = (fr, tg)
cpu, sym = make_machine(f"{ROOT}/out/bench_ext_Os.elf", f"{ROOT}/out/bench_ext_Os.sym")
SP = 0x20005000; cpu.call(sym["bench_setup"], [], SP); rows = []; bad = 0
for n in range(1, 223):
    cpu.call(sym["bench_prepare"], [0, n], SP); cpu.m.write_bytes(sym["out_tag"], bytes(16))
    f0, t0 = cpu.flash_loads, cpu.taken; c, _ = cpu.call(sym["bench"], [0, n], SP)
    ok = (cpu.m.read_bytes(sym["frame"], 9 + n).hex(), cpu.m.read_bytes(sym["out_tag"], 16).hex()) == ref[n]; bad += not ok
    rows.append(dict(payload_B=n, cycles=c, cycles_1ws=c + cpu.flash_loads - f0 + cpu.taken - t0, ok=ok))
with open(f"{ROOT}/out/sweep_loramac_Os.csv", "w", newline="") as f:
    w = csv.DictWriter(f, rows[0].keys()); w.writeheader(); w.writerows(rows)
print("sizes", len(rows), "mismatches", bad)
