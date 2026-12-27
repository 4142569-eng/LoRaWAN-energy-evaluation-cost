"""
Device- and network-level analysis built on the ISS cycle counts.

Inputs : out/cycles_m0plus.csv (10 schemes x 9 sizes x -O2/-Os)
         out/sweep_m0plus_Os.csv (LoRaWAN AES-128 and Ascon-128a, 1..238 B, -Os)
Outputs: out/paper_*.csv tables and out/fig*.pdf|png figures used in the paper.

Hardware constants (datasheet values, typical, 25 C):
  STM32L072 (DS10689 Rev 5, Table 30): Run from flash, Range 1, 32 MHz, HSE+PLL: 6.65 mA
        -> 208 uA/MHz (band 184 uA/MHz = Range 2 @16 MHz ... 231 uA/MHz = max @32 MHz)
        Stop mode + RTC + RAM retention: 0.86 uA (product summary)
  SX1276 (Rev 7, May 2020, Table 6): IDDT 20 mA @ +7 dBm, 29 mA @ +13 dBm (RFO), 87 mA @ +17 dBm,
        120 mA @ +20 dBm (PA_BOOST); IDDR 11.5 mA (LnaBoost on, band 1); IDDSL 0.2 uA
"""
import math, os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.join(os.path.dirname(__file__), "..")
OUT = os.path.join(ROOT, "out")

V = 3.3
K_RUN, K_RUN_LO, K_RUN_HI = 208.0, 184.0, 231.0          # uA/MHz
F_MHZ = 32.0
I_TX = {"+7 dBm (RFO)": 20e-3, "+13 dBm (RFO)": 29e-3, "+17 dBm (PA_BOOST)": 87e-3, "+20 dBm (PA_BOOST)": 120e-3}
I_TX_NOM = 29e-3
I_RX = 11.5e-3
I_SLEEP = 0.86e-6 + 0.2e-6
RX_SYMB = 8                                              # symbols an empty RX window stays open
RX2_SF = 9                                               # TTN EU868 RX2 (SF9/125 kHz)
BATTERY_MAH = 2400.0
MAX_N = {7: 222, 8: 222, 9: 115, 10: 51, 11: 51, 12: 51}  # EU868 max FRMPayload (no FOpts)
N_CH = 3                                                 # EU868 default uplink channels

sweep = pd.read_csv(os.path.join(OUT, "sweep_m0plus_Os.csv"))
CYC = {(r.scheme_id, r.payload_B): r.cycles_1ws for r in sweep.itertuples()}
AES_LW, ASCON = 0, 5
CYC0 = {(r.scheme_id, r.payload_B): r.cycles for r in sweep.itertuples()}


def sweep_cycles(sid, n):
    return CYC0[(sid, n)]


def toa(phy, sf, bw=125e3, cr=1, pre=8, crc=True, header=True):
    ts = 2 ** sf / bw
    de = 1 if (sf >= 11 and bw == 125e3) else 0
    n = 8 + max(math.ceil((8 * phy - 4 * sf + 28 + 16 * crc - 20 * (0 if header else 1)) /
                          (4 * (sf - 2 * de))) * (cr + 4), 0)
    return (pre + 4.25) * ts + n * ts


def tsym(sf, bw=125e3):
    return 2 ** sf / bw


# ---------------- protection variants ----------------
# overlay: LoRaWAN AES-128 (mandatory) + application-layer Ascon-AEAD128 (tag t bits) inside FRMPayload
VARIANTS = [("LoRaWAN only (MIC-32)", 0), ("+ app tag 32 bit", 32), ("+ app tag 64 bit", 64), ("+ app tag 128 bit", 128)]


def variant(n, t):
    """returns (FRMPayload bytes, PHY bytes, crypto cycles @32 MHz/1WS) for user payload n and app tag t"""
    frm = n + t // 8
    cyc = CYC[(AES_LW, frm)] + (CYC[(ASCON, n)] if t else 0)
    return frm, 13 + frm, cyc


def uplink_charge(n, t, sf, i_tx=I_TX_NOM, k=K_RUN, crypto=True):
    frm, phy, cyc = variant(n, t)
    q_tx = toa(phy, sf) * i_tx
    q_rx = I_RX * RX_SYMB * (tsym(sf) + tsym(RX2_SF))
    q_cpu = (cyc / (F_MHZ * 1e6)) * (k * 1e-6 * F_MHZ) if crypto else 0.0
    return q_tx, q_rx, q_cpu


def lifetime_years(n, t, sf, period, **kw):
    q = sum(uplink_charge(n, t, sf, **kw))
    i_avg = q / period + I_SLEEP
    return BATTERY_MAH * 3.6 / i_avg / (365.25 * 86400)


def pdr_aloha(nodes, phy, sf, period, nch=N_CH):
    return math.exp(-2 * (nodes / nch) * toa(phy, sf) / period)


def pdr_montecarlo(nodes, phy, sf, period, nch=N_CH, horizon=3600.0, seed=1, reps=5):
    rng = np.random.default_rng(seed)
    T = toa(phy, sf); res = []
    for _ in range(reps):
        cnt = rng.poisson(nodes * horizon / period)
        st = rng.uniform(0, horizon, cnt); ch = rng.integers(0, nch, cnt)
        ok_total = 0
        for c in range(nch):
            s = np.sort(st[ch == c])
            if len(s) == 0: continue
            gap_prev = np.diff(s, prepend=-np.inf); gap_next = np.diff(s, append=np.inf)
            ok_total += np.sum((gap_prev >= T) & (gap_next >= T))
        res.append(ok_total / max(cnt, 1))
    return float(np.mean(res)), float(np.std(res))


def main():
    # Same typeface as the CEURART body text (Libertinus Serif), at caption size, figures drawn at
    # their final printed width so that no scaling is applied in LaTeX.
    from matplotlib import font_manager as fm
    fdir = os.environ.get("LIBERTINUS_DIR", os.path.join(ROOT, "fonts"))
    for f in os.listdir(fdir):
        if f.endswith((".otf", ".ttf")): fm.fontManager.addfont(os.path.join(fdir, f))
    plt.rcParams.update({"font.family": "Libertinus Serif", "font.size": 9,
                         "axes.labelsize": 9, "axes.titlesize": 9, "xtick.labelsize": 9,
                         "ytick.labelsize": 9, "legend.fontsize": 9, "pdf.fonttype": 42, "ps.fonttype": 42,
                         "mathtext.fontset": "custom", "mathtext.rm": "Libertinus Serif",
                         "mathtext.it": "Libertinus Serif:italic", "mathtext.bf": "Libertinus Serif:bold",
                         "axes.unicode_minus": True,
                         "axes.spines.top": False,
                         "axes.spines.right": False, "axes.grid": True, "grid.color": "#dddddd",
                         "grid.linewidth": 0.5, "legend.frameon": False})
    C = ["#2a78d6", "#eb6834", "#1baf7a", "#4a3aa7"]; MK = ["o", "s", "^", "D"]
    cyc = pd.read_csv(os.path.join(OUT, "cycles_m0plus.csv"))
    cyc["cycles_1ws"] = cyc.cycles + cyc.flash_data_loads + cyc.taken_branches

    # ---- Table A: compute cost per scheme (Os, O2) ----
    a = cyc[cyc.payload_B.isin([12, 51, 115, 222])].pivot_table(
        index=["opt", "scheme_id", "scheme"], columns="payload_B", values="cycles").astype(int)
    a.to_csv(os.path.join(OUT, "paper_tabA_cycles.csv"))

    fig, ax = plt.subplots(figsize=(4.17, 2.65))
    sel = [(0, "AES-128 CTR + CMAC (LoRaWAN)"), (3, "AES-256 CTR + CMAC"), (4, "Ascon-128"),
           (5, "Ascon-128a (\u2248 SP 800-232 AEAD)")]
    for j, (sid, lab) in enumerate(sel):
        if sid in (0, 5):
            d = sweep[(sweep.scheme_id == sid) & (sweep.payload_B <= 222)]
            ax.plot(d.payload_B, d.cycles, color=C[j], lw=1.2, label=lab)
        else:
            d = cyc[(cyc.scheme_id == sid) & (cyc.opt == "Os")]
            ax.plot(d.payload_B, d.cycles, color=C[j], lw=1.2, marker=MK[j], ms=3.5, label=lab)
    ax.set_xlabel("FRMPayload size, bytes"); ax.set_ylabel("Cortex-M0+ cycles (-Os, 0 WS)")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, p: f"{v/1e3:.0f}k"))
    ax.set_ylim(0, 5.2e5); ax.legend(loc="upper left"); fig.tight_layout()
    for ext in ("pdf", "png"): fig.savefig(os.path.join(OUT, f"fig1_cycles.{ext}"), dpi=300)

    # ---- Table B: per-uplink energy budget, LoRaWAN only, n=12/51, SF7/9/12 ----
    rows = []
    for sf in (7, 9, 12):
        for n in (12, 51):
            qt, qr, qc = uplink_charge(n, 0, sf)
            e = lambda q: q * V * 1e3  # mJ
            rows.append(dict(SF=sf, payload_B=n, toa_ms=toa(13 + n, sf) * 1e3,
                             E_tx_mJ=e(qt), E_rx_mJ=e(qr), E_crypto_uJ=e(qc) * 1e3,
                             crypto_share_pct=100 * qc / (qt + qr + qc),
                             crypto_ms=variant(n, 0)[2] / (F_MHZ * 1e3)))
    tb = pd.DataFrame(rows); tb.to_csv(os.path.join(OUT, "paper_tabB_budget.csv"), index=False)

    # ---- sensitivity: crypto share range over k and I_tx bands ----
    sens = []
    for sf in (7, 12):
        for lab_n, ns in (("1..%d" % MAX_N[sf], range(1, MAX_N[sf] + 1)),):
            vals = []
            for k in (K_RUN_LO, K_RUN, K_RUN_HI):
                for it in I_TX.values():
                    for n in ns:
                        qt, qr, qc = uplink_charge(n, 0, sf, i_tx=it, k=k)
                        vals.append(100 * qc / (qt + qr + qc))
            sens.append(dict(SF=sf, payload_B=lab_n, share_min=min(vals), share_max=max(vals)))
    pd.DataFrame(sens).to_csv(os.path.join(OUT, "paper_sensitivity.csv"), index=False)

    # ---- Fig 2: energy per uplink vs user payload for overlay variants (SF7, SF10) ----
    fig, axs = plt.subplots(1, 2, figsize=(5.79, 2.6))
    rows = []
    for ax, sf in zip(axs, (7, 10)):
        for j, (lab, t) in enumerate(VARIANTS):
            ns = [n for n in range(1, MAX_N[sf] + 1) if n + t // 8 <= MAX_N[sf]]
            e = [sum(uplink_charge(n, t, sf)) * V * 1e3 for n in ns]
            ax.plot(ns, e, color=C[j], lw=1.5, label=lab, marker=MK[j], markevery=max(1, len(ns) // 6), ms=3.5)
            for n in (12, 24, 51):
                if n in ns:
                    q = uplink_charge(n, t, sf)
                    rows.append(dict(SF=sf, payload_B=n, variant=lab, tag_bits=t,
                                     phy_B=variant(n, t)[1], E_mJ=sum(q) * V * 1e3,
                                     E_crypto_uJ=q[2] * V * 1e6))
        ax.set_title(f"SF{sf}, BW125, +13 dBm")
        ax.set_xlabel("Application payload, bytes")
    axs[0].set_ylabel("Energy per uplink, mJ")
    h, l = axs[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=4, handlelength=2.0, columnspacing=1.0)
    fig.tight_layout(rect=(0, 0.09, 1, 1))
    for ext in ("pdf", "png"): fig.savefig(os.path.join(OUT, f"fig2_energy_overlay.{ext}"), dpi=300)
    ov = pd.DataFrame(rows)
    base = ov[ov.tag_bits == 0].set_index(["SF", "payload_B"]).E_mJ
    ov["delta_pct"] = [100 * (r.E_mJ / base[(r.SF, r.payload_B)] - 1) for r in ov.itertuples()]
    ov.to_csv(os.path.join(OUT, "paper_tabC_overlay.csv"), index=False)

    # ---- Table D / Fig 3: battery lifetime ----
    rows = []
    periods = [60, 300, 900, 3600]
    for sf in (7, 10, 12):
        for T in periods:
            if toa(13 + 12 + 16, sf) / T > 0.01:   # respect 1 % duty cycle for the largest variant
                continue
            L0 = lifetime_years(12, 0, sf, T, crypto=False)
            for lab, t in VARIANTS:
                L = lifetime_years(12, t, sf, T)
                rows.append(dict(SF=sf, period_s=T, variant=lab, tag_bits=t, life_years=L,
                                 loss_vs_nocrypto_pct=100 * (1 - L / L0)))
    life = pd.DataFrame(rows); life.to_csv(os.path.join(OUT, "paper_tabD_lifetime.csv"), index=False)
    fig, axs = plt.subplots(1, 2, figsize=(5.79, 2.6), sharey=True)
    Ts = np.unique(np.round(np.logspace(np.log10(60), np.log10(3600), 30)))
    for ax, sfp in zip(axs, (7, 10)):
        for j, (lab, t) in enumerate(VARIANTS):
            ys = [100 * (1 - lifetime_years(12, t, sfp, T) / lifetime_years(12, 0, sfp, T, crypto=False)) for T in Ts]
            ax.plot(Ts / 60, ys, color=C[j], lw=1.5, marker=MK[j], markevery=5, ms=3.5, label=lab,
                    ls="--" if t == 32 else "-")
        ax.set_xscale("log"); ax.set_xlabel("Reporting period, min")
        ax.set_title(f"SF{sfp}, 12-B payload")
    axs[0].set_ylabel("Lifetime reduction vs. zero-cost\nLoRaWAN baseline, %")
    h, l = axs[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=4, handlelength=2.0, columnspacing=1.0)
    fig.tight_layout(rect=(0, 0.09, 1, 1))
    for ext in ("pdf", "png"): fig.savefig(os.path.join(OUT, f"fig3_lifetime.{ext}"), dpi=300)

    # ---- Fig 4 / Table E: PDR vs number of nodes (ALOHA analytic + Monte Carlo) ----
    T, sf, n = 300, 10, 12
    nodes = np.array([50, 100, 200, 300, 400, 600, 800, 1000])
    fig, ax = plt.subplots(figsize=(4.17, 2.65))
    rows = []
    for j, (lab, t) in enumerate(VARIANTS):
        phy = variant(n, t)[1]
        xs = np.linspace(20, 1000, 60)
        ax.plot(xs, [100 * pdr_aloha(x, phy, sf, T) for x in xs], color=C[j], lw=1.4, label=lab,
                ls="--" if t == 32 else "-")
        for x in nodes:
            m, s = pdr_montecarlo(int(x), phy, sf, T, seed=int(x) + t)
            rows.append(dict(variant=lab, tag_bits=t, phy_B=phy, toa_ms=toa(phy, sf) * 1e3, nodes=int(x),
                             pdr_analytic=pdr_aloha(x, phy, sf, T), pdr_mc=m, pdr_mc_std=s))
            ax.plot(x, 100 * m, MK[j], color=C[j], ms=3.5)
    ax.set_xlabel("End devices per gateway"); ax.set_ylabel("Packet delivery ratio, %")
    ax.set_title("SF10, 3 channels, 12-B payload, period 5 min"); ax.legend()
    fig.tight_layout()
    for ext in ("pdf", "png"): fig.savefig(os.path.join(OUT, f"fig4_pdr.{ext}"), dpi=300)
    pdr = pd.DataFrame(rows); pdr.to_csv(os.path.join(OUT, "paper_tabE_pdr.csv"), index=False)
    cap = []
    for lab, t in VARIANTS:
        phy = variant(n, t)[1]
        # max nodes for PDR >= 90 %: exp(-2 (N/nch) ToA/T) = 0.9
        nmax = -math.log(0.9) * N_CH * T / (2 * toa(phy, sf))
        cap.append(dict(variant=lab, phy_B=phy, toa_ms=toa(phy, sf) * 1e3, nodes_pdr90=nmax))
    pd.DataFrame(cap).to_csv(os.path.join(OUT, "paper_tabE_capacity.csv"), index=False)

    # ---- Table F: brute-force forgery effort ----
    rows = []
    attempt_toa = toa(12, 7)                        # smallest frame at the fastest EU868 LoRa DR (SF7)
    for t in (32, 64, 128):
        for scen, rate in (("1 % duty cycle, 1 channel", 0.01 / attempt_toa),
                           ("100 % air time, 8 channels", 8 / attempt_toa)):
            yrs = (2 ** t) / rate / (365.25 * 86400)
            rows.append(dict(tag_bits=t, scenario=scen, attempts_per_s=rate, expected_years=yrs,
                             p_success_1yr=1 - math.exp(-rate * 365.25 * 86400 / 2 ** t)))
    pd.DataFrame(rows).to_csv(os.path.join(OUT, "paper_tabF_forgery.csv"), index=False)

    pd.set_option("display.width", 220); pd.set_option("display.max_columns", 20)
    for f in ("paper_tabB_budget", "paper_sensitivity", "paper_tabC_overlay", "paper_tabD_lifetime",
              "paper_tabE_capacity", "paper_tabF_forgery"):
        print("==", f); print(pd.read_csv(os.path.join(OUT, f + ".csv")).round(4).to_string(index=False))
    print("== PDR MC vs analytic, max abs diff:",
          (pdr.pdr_mc - pdr.pdr_analytic).abs().max().round(4))


if __name__ == "__main__":
    main()
