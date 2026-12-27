"""Extra model results: overlay over the full TX-current range, SF12 RX2 window, production-stack
share, confirmed traffic, and forgery by a backend adversary. Uses the model in analysis.py."""
import math, os, sys
import pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import analysis as A
V, YEAR = A.V, 365.25 * 86400
out = {}
TX = (20e-3, 29e-3, 87e-3, 120e-3)

rows = []
for sf in (7, 10, 12):
    t0 = A.toa(25, sf)
    for t in (32, 64, 128):
        r = dict(SF=sf, tag=t, toa_ratio_pct=100 * (A.toa(25 + t // 8, sf) / t0 - 1))
        for i in TX:
            e0 = sum(A.uplink_charge(12, 0, sf, i_tx=i)); e1 = sum(A.uplink_charge(12, t, sf, i_tx=i))
            r[f"dE_{i*1e3:.0f}"] = 100 * (e1 / e0 - 1)
            for T in (300,):
                L0 = A.lifetime_years(12, 0, sf, T, crypto=False, i_tx=i)
                r[f"life{T}_{i*1e3:.0f}"] = 100 * (1 - A.lifetime_years(12, t, sf, T, i_tx=i) / L0)
        r["life_limit"] = 100 * (1 - t0 / A.toa(25 + t // 8, sf))
        rows.append(r)
out["overlay_txrange"] = pd.DataFrame(rows)

# extremes over all payloads and SFs (periods 60 s..1 h that respect 1 % duty cycle)
ext = []
for t in (32, 64, 128):
    for i in TX:
        de = [(100 * (sum(A.uplink_charge(n, t, sf, i_tx=i)) / sum(A.uplink_charge(n, 0, sf, i_tx=i)) - 1), sf, n)
              for sf in range(7, 13) for n in range(1, A.MAX_N[sf] + 1) if n + t // 8 <= A.MAX_N[sf]]
        ext.append(dict(tag=t, itx=i * 1e3, dE_min=min(de), dE_max=max(de)))
out["overlay_extremes_all_payloads"] = pd.DataFrame(ext)

def share(cyc, n, sf, i_tx=29e-3, k=208.0, rx2=9, extra_q=0.0):
    qt = A.toa(13 + n, sf) * i_tx; qr = A.I_RX * 8 * (A.tsym(sf) + A.tsym(rx2)); qc = cyc * k * 1e-12
    return 100 * qc / (qt + qr + qc + extra_q), (qt + qr + qc) * V * 1e3
rows = []
for sf in (7, 9, 12):
    for n in (12, 51):
        c = A.CYC[(0, n)]
        rows.append(dict(SF=sf, n=n, rx2sf9=share(c, n, sf)[0], rx2sf12=share(c, n, sf, rx2=12)[0], E9=share(c, n, sf)[1], E12=share(c, n, sf, rx2=12)[1]))
out["rx2"] = pd.DataFrame(rows)
rows = []
for sf in (7, 10, 12):
    for t in (32, 64, 128):
        def e(n, tt): 
            _, phy, cyc = A.variant(n, tt); return A.toa(phy, sf) * 29e-3 + A.I_RX * 8 * (A.tsym(sf) + A.tsym(12)) + cyc * 208e-12
        rows.append(dict(SF=sf, tag=t, dE_rx2sf12=100 * (e(12, t) / e(12, 0) - 1)))
out["overlay_rx2sf12"] = pd.DataFrame(rows)

lm = pd.read_csv(os.path.join(A.OUT, "ext_cycles_Os.csv")); lm = lm[lm.id == 0]
rows = []
for r in lm.itertuples():
    sf = 7; own = A.CYC[(0, r.payload_B)]
    s = [share(r.cycles_1ws, r.payload_B, sf, i, k)[0] for i in TX for k in (184, 208, 231)]
    rows.append(dict(n=r.payload_B, cyc0=r.cycles, cyc1=r.cycles_1ws, ms=r.cycles_1ws / 32e3, uJ=r.cycles_1ws * 208e-12 * V * 1e6,
                     ratio0=r.cycles / A.CYC0[(0, r.payload_B)], ratio1=r.cycles_1ws / own,
                     share_nom=share(r.cycles_1ws, r.payload_B, sf)[0], share_max=max(s)))
out["loramac_sf7"] = pd.DataFrame(rows)
# key expansion on every call for our code (2 expansions, 6307 cycles each at -Os)
out["keyexp"] = pd.DataFrame([dict(n=n, plus_pct=100 * 2 * 6307 / A.CYC0[(0, n)]) for n in (12, 51, 115, 222)])

# confirmed uplink: 12-byte ACK downlink in RX1 (same SF), MIC over B0 + 8 bytes = 2 blocks + subkey
from m0plus_iss import make_machine
cpu, sym = make_machine(f"{A.OUT}/bench_m0p_Os.elf", f"{A.OUT}/bench_m0p_Os.sym")
cpu.call(sym["bench_setup"], [], 0x20005000); cpu.call(sym["bench_prepare"], [2, 1], 0x20005000)
f0, t0 = cpu.flash_loads, cpu.taken; c, _ = cpu.call(sym["bench"], [2, 1], 0x20005000)
c1 = c + cpu.flash_loads - f0 + cpu.taken - t0
rows = []
for sf in (7, 10, 12):
    cu = A.CYC[(0, 12)]; qt = A.toa(25, sf) * 29e-3
    q_ack = A.toa(12, sf, crc=False) * A.I_RX   # received in RX1, RX2 not opened
    qc = (cu + c1) * 208e-12
    rows.append(dict(SF=sf, mic_cycles0=c, mic_uJ=c1 * 208e-12 * V * 1e6, share=100 * qc / (qt + q_ack + qc), share_unconf=share(cu, 12, sf)[0]))
out["confirmed"] = pd.DataFrame(rows)

r8 = 8 / A.toa(12, 7); r16 = r8 + 8 / A.toa(12, 8)   # 12 B: shortest data frame (no FPort)
rows = [dict(att="air 8ch", rate=r8), dict(att="air 16 demod SF7+SF8", rate=r16)] + [dict(att="backend", rate=10.0 ** e) for e in (3, 6, 9)]
for r in rows:
    for t in (32, 64, 128):
        s = 2.0 ** t / r["rate"]; r[f"T{t}_s"] = s; r[f"T{t}_y"] = s / YEAR; r[f"P{t}_1y"] = -math.expm1(-r["rate"] * YEAR / 2.0 ** t)
out["forgery"] = pd.DataFrame(rows)
out["limit1000"] = pd.DataFrame([dict(t=t, p=1000 / 2.0 ** t) for t in (32, 64, 128)])
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)

# LoRaMac-node, all payload sizes (sweep_loramac_Os.csv); overlay computation; AES block without copies
sl = pd.read_csv(os.path.join(A.OUT, "sweep_loramac_Os.csv")).set_index("payload_B")
rows = []
for name, cyc in (("own code", {n: A.CYC[(0, n)] for n in range(1, 223)}), ("LoRaMac-node", sl.cycles_1ws.to_dict())):
    for i in TX:
        v = [(share(c, n, 7, i, k)[0], n) for n, c in cyc.items() for k in (184, 208, 231)]
        w = [share(c, n, 7, i)[0] for n, c in cyc.items()]
        rows.append(dict(code=name, itx=i * 1e3, nom_min=min(w), nom_max=max(w), min=min(v)[0], max=max(v)[0], at_n=max(v)[1]))
out["share_sf7_all_sizes"] = pd.DataFrame(rows)
out["loramac_ratio"] = pd.DataFrame([dict(min=min(sl.cycles[n] / A.CYC0[(0, n)] for n in sl.index), max=max(sl.cycles[n] / A.CYC0[(0, n)] for n in sl.index))])
ov = [((A.variant(n, t)[2] - A.CYC[(0, n)]) * 208e-12 * V * 1e6, A.CYC[(5, n)] * 208e-12 * V * 1e6, n, t) for t in (32, 64, 128) for n in range(1, 223 - t // 8)]
out["overlay_compute_uJ"] = pd.DataFrame([dict(n=n, t=t, ascon=a, total=x) for x, a, n, t in ov if n in (12, 51) or x == max(ov)[0]])
rows = []
for o in ("Os", "O2"):
    cpu, sym = make_machine(f"{A.OUT}/bench_m0p_{o}.elf", f"{A.OUT}/bench_m0p_{o}.sym"); cpu.call(sym["bench_setup"], [], 0x20005000)
    rows += [dict(opt=o, ctx=c, cycles=cpu.call(sym["aes_encrypt"], [sym[c], sym["out_tag"]], 0x20005000)[0]) for c in ("app128", "app256")]
out["aes_block_only"] = pd.DataFrame(rows)
for k, d in out.items():
    d.to_csv(os.path.join(A.OUT, f"rev_{k}.csv"), index=False); print("==", k); print(d.to_string(index=False))
print("216 B:", A.CYC[(0, 216)] / 32e3, "ms")
