"""Compare FIT IoT-LAB serial logs of the hardware firmware with the ISS prediction.
Usage: python3 hw/compare_hw.py <serial_log_Os.txt> [<serial_log_O2.txt>]
Accepts raw `nc` output or serial_aggregator lines ("<time>;<node>;R,...").
Hardware cycles of bench() are calibrated as  raw - raw_noop + iss_noop  (cancels the
SysTick read / call overhead)."""
import csv, os, re, sys, statistics as st
ROOT = os.path.join(os.path.dirname(__file__), "..")
MODES = {0: "16 MHz, 0 WS", 1: "32 MHz, 1 WS, prefetch on", 2: "32 MHz, 1 WS, prefetch off"}


def parse(path):
    best = {}
    for line in open(path, errors="replace"):
        m = re.search(r"R,(\d),(\d+),(\d+),(\d+),(\d+),([0-9a-f]{8})", line)
        if m:
            mode, s, n, raw, noop, h = m.groups()
            best.setdefault((int(mode), int(s), int(n)), []).append((int(raw), int(noop), h))
    return best


def compare(log, opt):
    pred = {(int(r["scheme"]), int(r["len"])): r for r in csv.DictReader(open(os.path.join(ROOT, "out", f"hw_prediction_{opt}.csv")))}
    meas = parse(log)
    rows = []
    for (mode, s, n), vals in sorted(meas.items()):
        p = pred.get((s, n))
        if not p: continue
        hw = [raw - noop + int(p["iss_noop"]) for raw, noop, _ in vals]
        hw_med = int(st.median(hw))
        ref = int(p["iss_cycles"]) if mode == 0 else int(p["iss_1ws"])
        rows.append(dict(opt=opt, mode=mode, mode_desc=MODES[mode], scheme=s, len=n, repeats=len(vals),
                         hw_cycles=hw_med, hw_spread=max(hw) - min(hw), iss_cycles=int(p["iss_cycles"]),
                         iss_1ws_estimate=int(p["iss_1ws"]), err_pct=100 * (hw_med - ref) / ref,
                         hw_over_iss0=hw_med / int(p["iss_cycles"]),
                         hash_ok=all(h == p["hash"] for _, _, h in vals)))
    return rows


def main():
    logs = sys.argv[1:]
    if not logs:
        print(__doc__); sys.exit(1)
    allrows = []
    for log, opt in zip(logs, ("Os", "O2")):
        allrows += compare(log, opt)
    out = os.path.join(ROOT, "out", "hw_validation.csv")
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(allrows[0])); w.writeheader(); w.writerows(allrows)
    print(f"{len(allrows)} (mode, scheme, size) cases -> {out}")
    print("functional check (hash of ciphertext+MIC/tag equals host build):",
          "ALL OK" if all(r["hash_ok"] for r in allrows) else "MISMATCHES PRESENT")
    for opt in ("Os", "O2"):
        for mode in (0, 1, 2):
            e = [r["err_pct"] for r in allrows if r["opt"] == opt and r["mode"] == mode]
            k = [r["hw_over_iss0"] for r in allrows if r["opt"] == opt and r["mode"] == mode]
            if e:
                ref = "ISS base (0 WS)" if mode == 0 else "ISS 1-WS estimate"
                print(f"{opt} M{mode} {MODES[mode]:28s} vs {ref:18s}: mean err {st.mean(e):+.2f}%  "
                      f"max |err| {max(abs(x) for x in e):.2f}%  HW/ISS0 {min(k):.3f}..{max(k):.3f}")


if __name__ == "__main__":
    main()
