"""Cycle counts of LoRaMac-node crypto and Ascon-AEAD128 (SP 800-232), and full KAT files, on the ISS.
LoRaMac output must equal the reference output of our own LoRaWAN code (host_ref.txt, schemes 0-2);
Ascon-AEAD128 own code must equal ascon-c ref; KATs are the LWC_AEAD_KAT_128_128 files (1089 vectors each).
ARMv6-M faults on unaligned accesses, so the memory model checks alignment here."""
import csv, os, sys
sys.path.insert(0, os.path.dirname(__file__))
import m0plus_iss as iss
ROOT = os.path.join(os.path.dirname(__file__), "..")
opt = sys.argv[1]
_r, _w = iss.Mem.read, iss.Mem.write
def rd(self, a, n):
    assert a % n == 0, f"unaligned read {a:x}/{n}"; return _r(self, a, n)
def wr(self, a, n, v):
    assert a % n == 0, f"unaligned write {a:x}/{n}"; return _w(self, a, n, v)
iss.Mem.read, iss.Mem.write = rd, wr
SP = 0x20005000
cpu, sym = iss.make_machine(f"{ROOT}/out/bench_ext_{opt}.elf", f"{ROOT}/out/bench_ext_{opt}.sym")
ref = {}
for line in open(f"{ROOT}/out/host_ref.txt"):
    if line.startswith("REF"):
        _, s, l, fr, tg = line.split(); ref[(int(s), int(l))] = (fr, tg)
cpu.call(sym["bench_setup"], [], SP)
NAMES = ["LoRaMac-node uplink", "LoRaMac-node PayloadEncrypt", "LoRaMac-node MIC", "Ascon-AEAD128 (own)", "Ascon-AEAD128 (ascon-c ref)"]
rows, bad, own = [], 0, {}
for s in range(5):
    for l in (12, 24, 32, 51, 64, 115, 128, 192, 222):
        cpu.call(sym["bench_prepare"], [s, l], SP); cpu.m.write_bytes(sym["out_tag"], bytes(16))
        f0, t0 = cpu.flash_loads, cpu.taken
        c, i = cpu.call(sym["bench"], [s, l], SP)
        fr = cpu.m.read_bytes(sym["frame"], 9 + l).hex(); tg = cpu.m.read_bytes(sym["out_tag"], 16).hex()
        if s <= 2: ok = (fr, tg) == ref[(s, l)]
        elif s == 3: own[l] = fr[18:] + tg; ok = None
        else: ok = cpu.m.read_bytes(sym["kat_buf"], l + 16).hex() == own[l]
        bad += ok is False
        rows.append(dict(opt=opt, id=s, scheme=NAMES[s], payload_B=l, cycles=c, cycles_1ws=c + cpu.flash_loads - f0 + cpu.taken - t0, instructions=i, output_ok=ok))
csv.DictWriter(f := open(f"{ROOT}/out/ext_cycles_{opt}.csv", "w", newline=""), rows[0].keys()).writeheader()
csv.DictWriter(f, rows[0].keys()).writerows(rows); f.close()
print(opt, "cases", len(rows), "mismatches", bad, flush=True)
for alg, name, path in ((0, "Ascon-128 v1.2", "ascon-c-v1.2.8/crypto_aead/ascon128v12"), (1, "Ascon-128a v1.2", "ascon-c-v1.2.8/crypto_aead/ascon128av12"), (2, "Ascon-AEAD128", "ascon-c/crypto_aead/asconaead128")):
    n = f = ne = 0; v = {}
    for line in open(f"{ROOT}/ext/{path}/LWC_AEAD_KAT_128_128.txt"):
        if "=" in line:
            k, x = line.split("="); v[k.strip()] = x.strip()
        if line.startswith("CT"):
            b = {k: bytes.fromhex(v[k]) for k in ("Key", "Nonce", "PT", "AD", "CT")}
            for sname, d in (("kat_key", b["Key"]), ("kat_nonce", b["Nonce"]), ("kat_ad", b["AD"]), ("kat_buf", b["PT"])):
                if d: cpu.m.write_bytes(sym[sname], d)
            cpu.call(sym["kat"], [alg, len(b["AD"]), len(b["PT"])], SP)
            f += cpu.m.read_bytes(sym["kat_buf"], len(b["CT"])) != b["CT"]; n += 1; ne += bool(b["PT"] and b["AD"])
    print(opt, name, "KAT vectors", n, "with non-empty PT and AD", ne, "failures", f, flush=True)
