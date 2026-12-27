"""Payload sweep 1..238 B (-Os) for LoRaWAN AES-128 (scheme 0) and Ascon-128a (scheme 5),
verified byte-for-byte against the host build; used by the network/battery model."""
import csv, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from m0plus_iss import make_machine
ROOT = os.path.join(os.path.dirname(__file__), "..")
ref = {}
for line in open(os.path.join(ROOT, "out", "host_ref_all.txt")):
    if line.startswith("REF"):
        _, s, l, fr, tg = line.split(); ref[(int(s), int(l))] = (fr, tg)
cpu, sym = make_machine(os.path.join(ROOT, "out", "bench_m0p_Os.elf"), os.path.join(ROOT, "out", "bench_m0p_Os.sym"))
cpu.call(sym["bench_setup"], [], 0x20005000)
rows, bad = [], 0
for (s, l), (fr_ref, tg_ref) in sorted(ref.items()):
    cpu.call(sym["bench_prepare"], [s, l], 0x20005000)
    cpu.m.write_bytes(sym["out_tag"], bytes(16))
    f0, t0 = cpu.flash_loads, cpu.taken
    cyc, ins = cpu.call(sym["bench"], [s, l], 0x20005000)
    ok = cpu.m.read_bytes(sym["frame"], 9 + l).hex() == fr_ref and cpu.m.read_bytes(sym["out_tag"], 16).hex() == tg_ref
    bad += not ok
    rows.append(dict(scheme_id=s, payload_B=l, cycles=cyc, cycles_1ws=cyc + (cpu.flash_loads - f0) + (cpu.taken - t0), ok=ok))
with open(os.path.join(ROOT, "out", "sweep_m0plus_Os.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print("rows", len(rows), "mismatches", bad)
