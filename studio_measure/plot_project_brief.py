"""Compact static scientific figures for the one-page project handout."""

import json
import os
from pathlib import Path

import tempfile
os.environ.setdefault("MPLCONFIGDIR", tempfile.gettempdir() + '/studio-mpl-cache')
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import NullFormatter
import numpy as np
from scipy.ndimage import gaussian_filter1d

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output"
NOISE = json.loads((OUT / "studio_noise_four_rounds_2026-12-07/all_rounds.json").read_text())
CURVES = np.load(OUT / "studio_rir_six_positions_2026-12-07/analysis_curves.npz")
DEST = OUT / "studio_varese_project_brief_figures_2026-12-08.png"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8, "axes.labelsize": 8,
    "xtick.labelsize": 7, "ytick.labelsize": 7, "axes.spines.top": False,
    "axes.spines.right": False, "axes.edgecolor": "#83939c",
    "text.color": "#173648", "axes.labelcolor": "#173648",
    "xtick.color": "#526570", "ytick.color": "#526570",
    "savefig.facecolor": "white",
})

fig = plt.figure(figsize=(7.33, 2.40))
axn = fig.add_axes([0.075, 0.20, 0.385, 0.56])
axf = fig.add_axes([0.590, 0.20, 0.390, 0.56])
fig.text(0.075, 0.935, "A. Background noise: four 60 s captures", fontsize=9, weight="bold")
fig.text(0.590, 0.935, "B. S1 response at six positions", fontsize=9, weight="bold")

noise_colors = ["#9b4470", "#0072b2", "#d55e00", "#009e73"]
for i, r in enumerate(NOISE["rounds"]):
    e = r["estimate"]
    axn.semilogx(e["frequency_hz"], e["estimated_octave_spl_db"],
                 color=noise_colors[i], lw=1.2, marker=["o", "s", "^", "D"][i], ms=2.9,
                 mfc="white" if i == 3 else noise_colors[i],
                 label=f'{r["id"]} {e["estimated_a_weighted_level_dba"]:.1f} dBA')
centres = np.array([63, 125, 250, 500, 1000, 2000, 4000, 8000])
axn.semilogx(centres, [47, 36, 29, 22, 17, 14, 12, 11],
             color="#73838d", ls="--", lw=0.9, zorder=1)
axn.semilogx(centres, [51, 40, 33, 26, 22, 19, 17, 16],
             color="#173648", ls="--", lw=0.9, zorder=1)
axn.text(3100, 21, "NC20", fontsize=6.8, color="#173648",
         bbox={"facecolor": "white", "edgecolor": "none", "pad": 0.4})
axn.text(1350, 17, "NC15", fontsize=6.8, color="#657680",
         bbox={"facecolor": "white", "edgecolor": "none", "pad": 0.4})
axn.set(xlim=(60, 9000), ylim=(0, 55), ylabel="Estimated octave SPL (dB)",
        xlabel="Octave-band center (Hz)")
axn.set_xticks(centres, labels=["63", "125", "250", "500", "1k", "2k", "4k", "8k"])
axn.set_yticks([0, 10, 20, 30, 40, 50])
axn.legend(ncol=2, loc="lower left", bbox_to_anchor=(-0.025, 1.015),
           fontsize=7, frameon=False, borderaxespad=0, columnspacing=1.0,
           handlelength=1.5, handletextpad=0.4, labelspacing=0.4)

f = CURVES["frequency_hz"]
ppo = 1 / np.median(np.diff(np.log2(f)))
colors = ["#0072b2", "#d55e00", "#009e73", "#cc79a7", "#e69f00", "#56b4e9"]
for i, color in enumerate(colors, 1):
    raw = CURVES[f"S1_P{i}_relative_db"]
    smooth = 10 * np.log10(gaussian_filter1d(10 ** (raw / 10), ppo / 12 / 2.35482))
    axf.semilogx(f, smooth, color=color, lw=1.3 if i == 1 else 1.0,
                 ls="--" if i == 5 else "-", label=f"P{i}" + ("*" if i == 5 else ""))
axf.axhline(0, color="#83939c", lw=0.6)
for band in [(70, 80), (185, 200)]:
    axf.axvspan(*band, color="#dceaf0", alpha=0.7, zorder=0)
axf.text(75, -18.4, "75 Hz", ha="center", fontsize=6.8, color="#526570")
axf.text(192, 14.8, "192 Hz", ha="center", fontsize=6.8, color="#526570")
axf.set(xlim=(60, 300), ylim=(-21, 18), ylabel="Relative level (dB)", xlabel="Frequency (Hz)")
axf.set_xticks([63, 80, 100, 125, 160, 200, 250, 300],
               labels=["63", "80", "100", "125", "160", "200", "250", "300"])
axf.set_yticks([-20, -10, 0, 10])
axf.legend(ncol=3, loc="lower left", bbox_to_anchor=(-0.02, 1.015),
           fontsize=7, frameon=False, borderaxespad=0, columnspacing=1.2,
           handlelength=1.8, handletextpad=0.5, labelspacing=0.4)
for ax in (axn, axf):
    ax.xaxis.set_minor_formatter(NullFormatter())
    ax.grid(alpha=0.18, lw=0.6)
    ax.tick_params(axis="both", length=3, pad=2)

fig.savefig(DEST, dpi=350)
plt.close(fig)
print(DEST)
