"""Plot the report's screened S1-P1 T20 estimates without filling rejected bands."""

from pathlib import Path
import argparse
import json
import os

import tempfile
os.environ.setdefault("MPLCONFIGDIR", tempfile.gettempdir() + '/studio-mpl-cache')
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.ticker import MultipleLocator
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output"
SOURCE = OUT / "studio_rir_six_positions_2026-12-07/analysis_data.json"
DATA = json.loads(SOURCE.read_text())
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--source', default='S1', choices=['S1', 'S2'])
parser.add_argument('--point', default='P1', choices=[f'P{i}' for i in range(1, 7)])
parser.add_argument('--require-all', action='store_true')
args = parser.parse_args()
PAIR = next(p for p in DATA["pairs"] if p["source"] == args.source and p["point"] == args.point)
BANDS = [500, 1000, 2000, 4000]
BASE = OUT / f"rir_{args.source.lower()}_{args.point.lower()}_rt60_t20_2026-12-09"
ALL_ACCEPTED = all(PAIR['band_decay'][str(b)]['t20']['seconds'] is not None for b in BANDS)
if args.require_all:
    assert ALL_ACCEPTED, 'Selected path does not pass all four paired-band checks'
rep_a, rep_b = PAIR['primary_repeats']

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 11,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.edgecolor": "#b6c4cc", "axes.labelcolor": "#173648",
    "text.color": "#173648", "xtick.color": "#354e5c", "ytick.color": "#526570",
    "savefig.facecolor": "white", "svg.fonttype": "none",
})

fig = plt.figure(figsize=(10.0, 5.75), facecolor="white")
fig.text(0.105, 0.94, f"{args.source} → {args.point} | Reverberation-time profile", fontsize=19, weight="bold")
fig.text(0.105, 0.891, f"RT60 estimated using T20 · octave bands · primary repeats {rep_a} and {rep_b}",
         fontsize=10.5, color="#526570")
ax = fig.add_axes([0.105, 0.255, 0.85, 0.55])
xs = np.arange(4)
bar_colors = ["#087e8b"] * len(BANDS)
provenance = []
for i, band in enumerate(BANDS):
    result = PAIR["band_decay"][str(band)]["t20"]
    value = result["seconds"]
    repeats = result["repeat_values_seconds"]
    accepted_count = sum(v is not None for v in repeats)
    provenance.append({"octave_center_hz": band, "accepted_pair_t20_seconds": value,
                       "individual_accepted_t20_seconds": repeats,
                       "r_squared": result["r_squared"], "acceptance": result["acceptance"]})
    if value is None:
        ax.axvspan(i - 0.37, i + 0.37, color="#eef2f4", zorder=0)
        ax.text(i, 0.137, "NA", fontsize=20, weight="bold", color="#788a96", ha="center")
        ax.text(i, 0.105, f"{accepted_count} of 2 fits accepted", fontsize=9.5,
                color="#657a88", ha="center")
    else:
        lo, hi = min(repeats), max(repeats)
        ax.bar(i, value, width=0.55, color=bar_colors[i], zorder=3)
        ax.errorbar(i, value, yerr=np.array([[value - lo], [hi - value]]), fmt="none",
                    capsize=7, ecolor="#173648", elinewidth=1.5, capthick=1.5, zorder=4)
        ax.text(i, hi + 0.011, f"{value:.3f} s", fontsize=16, weight="bold", ha="center")
        ax.text(i, 0.023, f"R{rep_a}  {repeats[0]:.3f} s\nR{rep_b}  {repeats[1]:.3f} s",
                ha="center", va="center", fontsize=8.6, color="white", zorder=5,
                linespacing=1.5)

ax.set(xlim=(-0.62, 3.62), ylim=(0, 0.255), ylabel="Estimated RT60 from T20 (seconds)",
       xlabel="Octave-band center frequency")
ax.set_xticks(xs, labels=["500 Hz", "1 kHz", "2 kHz", "4 kHz"])
ax.set_yticks(np.arange(0, .251, .05), labels=["0.00", "0.05", "0.10", "0.15", "0.20", "0.25"])
ax.yaxis.set_minor_locator(MultipleLocator(.025))
ax.grid(axis="y", which="major", color="#dce5ea", linewidth=.8)
ax.grid(axis="y", which="minor", color="#edf1f4", linewidth=.5)
ax.set_axisbelow(True)
ax.tick_params(axis="both", length=0, pad=9)
ax.set_xlabel("Octave-band center frequency", labelpad=12)
legend = [Patch(facecolor="#087e8b", label="Both repeats accepted in all four bands" if ALL_ACCEPTED else "Accepted paired estimate")]
if not ALL_ACCEPTED:
    legend.append(Patch(facecolor="#eef2f4", label="Paired estimate unavailable"))
ax.legend(handles=legend,
          loc="upper right", bbox_to_anchor=(1.0, 1.13), ncol=2, frameon=False,
          fontsize=9, handlelength=1.3, columnspacing=1.8)

fig.text(0.105, 0.125,
         "T20: fit the decay from −5 to −25 dB, then extrapolate to a 60 dB decay time.",
         fontsize=10, color="#354e5c")
fig.text(0.105, 0.087,
         "Project checks: both fits accepted (R² ≥ 0.98), repeat difference ≤ 20%. Whiskers show repeat range." if ALL_ACCEPTED else
         "NA: a reliable paired estimate is unavailable. Whiskers show the two-repeat range.",
         fontsize=9.2, color="#526570")
fig.text(0.105, 0.048,
         "Screened estimates for this source–receiver path; whole-room RT60 remains unvalidated. Capture: 7 Dec 2026.",
         fontsize=8.4, color="#687f8c")

fig.savefig(BASE.with_suffix(".png"), dpi=300)
fig.savefig(BASE.with_suffix(".svg"))
plt.close(fig)
BASE.with_suffix(".json").write_text(json.dumps({
    "source_data": str(SOURCE), "source": args.source, "receiver": args.point,
    "primary_repeats": PAIR["primary_repeats"], "original_uuids": PAIR["primary_uuids"],
    "bands": provenance,
    "note": "Replots saved screened estimates without changing fits or interpolating rejected bands. "
            "Individual acceptance includes R squared >= 0.98 and fit/noise safeguards; "
            "paired acceptance additionally requires both fits and relative repeat difference <= 20%. "
            "These project checks do not certify ISO compliance. Only the four report bands were evaluated.",
}, indent=2))
print(BASE.with_suffix(".png"))
print(BASE.with_suffix(".svg"))
