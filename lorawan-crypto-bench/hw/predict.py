"""ISS prediction for the hardware firmware: runs bench()/bench_noop() of the SAME ELF that is
flashed to the board, and computes the expected FNV-1a hashes from the host reference build.
Output: out/hw_prediction_<opt>.csv"""
import csv, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "sim"))
from m0plus_iss import make_machine
ROOT = os.path.join(os.path.dirname(__file__), "..")

def fnv(data):
    h = 2166136261
    for b in data: h = ((h ^ b) * 16777619) & 0xFFFFFFFF
    return h

ref = {}
for line in open(os.path.join(ROOT, "out", "host_ref.txt")):
    if line.startswith("REF"):
        _, s, l, fr, tg = line.split(); ref[(int(s), int(l))] = fnv(bytes.fromhex(fr) + bytes.fromhex(tg))
for opt in ("Os", "O2"):
    cpu, sym = make_machine(os.path.join(ROOT, "out", f"hw_lrwan1_{opt}.elf"), os.path.join(ROOT, "out", f"hw_lrwan1_{opt}.sym"))
    SP = 0x20005000
    cpu.call(sym["bench_setup"], [], SP)
    rows = []
    for (s, l), h in sorted(ref.items()):
        cpu.call(sym["bench_prepare"], [s, l], SP)
        cpu.m.write_bytes(sym["out_tag"], bytes(16))
        noop, _ = cpu.call(sym["bench_noop"], [s, l], SP)
        f0, t0 = cpu.flash_loads, cpu.taken
        cyc, _ = cpu.call(sym["bench"], [s, l], SP)
        got = fnv(cpu.m.read_bytes(sym["frame"], 9 + l) + cpu.m.read_bytes(sym["out_tag"], 16))
        rows.append(dict(scheme=s, len=l, iss_cycles=cyc, iss_noop=noop, iss_1ws=cyc + cpu.flash_loads - f0 + cpu.taken - t0,
                         flash_loads=cpu.flash_loads - f0, taken=cpu.taken - t0, hash=f"{h:08x}", iss_hash_ok=got == h))
    with open(os.path.join(ROOT, "out", f"hw_prediction_{opt}.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print(opt, "cases", len(rows), "hash ok", sum(r["iss_hash_ok"] for r in rows), "noop", rows[0]["iss_noop"],
          "LW12", [r["iss_cycles"] for r in rows if r["scheme"] == 0][:1])
