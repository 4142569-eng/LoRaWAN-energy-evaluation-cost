"""Run every (scheme, payload length) on the Cortex-M0+ ISS, verify the output
bytes against the host reference build, and write cycle counts to CSV."""
import csv, sys, os
sys.path.insert(0, os.path.dirname(__file__))
from m0plus_iss import make_machine

ROOT = os.path.join(os.path.dirname(__file__), "..")
SCHEMES = ["LoRaWAN AES-128 (CTR+CMAC MIC)", "FRMPayload AES-128-CTR only", "MIC AES-128-CMAC only",
           "LoRaWAN-style AES-256 (CTR+CMAC)", "Ascon-128 AEAD", "Ascon-128a AEAD",
           "AES-128 key expansion", "AES-256 key expansion", "AES-128 single block",
           "AES-256 single block"]
SP = 0x20005000

ref = {}
for line in open(os.path.join(ROOT, "out", "host_ref.txt")):
    if line.startswith("REF"):
        _, s, l, fr, tg = line.split()
        ref[(int(s), int(l))] = (fr, tg)

rows = []
for opt in ("O2", "Os"):
    cpu, sym = make_machine(os.path.join(ROOT, "out", f"bench_m0p_{opt}.elf"),
                            os.path.join(ROOT, "out", f"bench_m0p_{opt}.sym"))
    cpu.call(sym["bench_setup"], [], SP)
    for (s, l), (fr_ref, tg_ref) in sorted(ref.items()):
        cpu.call(sym["bench_prepare"], [s, l], SP)
        cpu.m.write_bytes(sym["out_tag"], bytes(16))
        cpu.mix = {}; f0, t0 = cpu.flash_loads, cpu.taken
        cyc, ins = cpu.call(sym["bench"], [s, l], SP)
        fr = cpu.m.read_bytes(sym["frame"], 9 + l).hex()
        tg = cpu.m.read_bytes(sym["out_tag"], 16).hex()
        ok = fr == fr_ref and tg == tg_ref
        rows.append(dict(opt=opt, scheme_id=s, scheme=SCHEMES[s], payload_B=l, cycles=cyc,
                         instructions=ins, CPI=round(cyc / ins, 3), output_matches_host=ok,
                         loads=cpu.mix.get("LD", 0), stores=cpu.mix.get("ST", 0),
                         flash_data_loads=cpu.flash_loads - f0, taken_branches=cpu.taken - t0))
        print(f"{opt} s{s} {l:4d}B cyc={cyc:8d} ins={ins:8d} {'OK' if ok else 'MISMATCH'}", flush=True)

with open(os.path.join(ROOT, "out", "cycles_m0plus.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader(); w.writerows(rows)
bad = sum(not r["output_matches_host"] for r in rows)
print("mismatches:", bad)
