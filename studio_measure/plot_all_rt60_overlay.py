"""Overlay all report paths and accepted individual fits without filling NAs."""

from pathlib import Path
import json
import os

import tempfile
os.environ.setdefault("MPLCONFIGDIR", tempfile.gettempdir() + '/studio-mpl-cache')
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MultipleLocator
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output"
SOURCE = OUT / "studio_rir_six_positions_2026-12-07/analysis_data.json"
DATA = json.loads(SOURCE.read_text())
BASE = OUT / "rir_all_paths_rt60_overlay_2026-12-09"
BANDS = [500, 1000, 2000, 4000]
XS = np.arange(4)
PAIRS = {(p['source'], p['point']): p for p in DATA['pairs']}
COLORS = ['#0072b2', '#d55e00', '#009e73', '#b66098', '#9b7028', '#45a9cb']
VOLUME = DATA['room']['volume_m3']
EBU_TM = .25 * (VOLUME / 100) ** (1 / 3)
PAIR_COUNTS = [sum(p['band_decay'][str(h)]['t20']['seconds'] is not None for p in DATA['pairs'])
               for h in BANDS]
INDIVIDUAL = []
for r in DATA['records']:
    for band in r['ir_metrics']['bands']:
        INDIVIDUAL.append({
            'source': r['source'], 'point': r['point'], 'repeat': r['repeat_in_group'],
            'uuid': r['uuid'], 'primary_latest_two': r['primary_latest_two'],
            'frequency_hz': band['centre_hz'], 't20_seconds': band['t20_seconds'],
            'r_squared': band['t20_r_squared'],
        })

plt.rcParams.update({
    'font.family': 'DejaVu Sans', 'font.size': 10,
    'axes.spines.top': False, 'axes.spines.right': False,
    'axes.edgecolor': '#afc0ca', 'axes.labelcolor': '#173648',
    'text.color': '#173648', 'xtick.color': '#354e5c', 'ytick.color': '#526570',
    'svg.fonttype': 'none', 'savefig.facecolor': 'white',
})
fig = plt.figure(figsize=(12.5, 7.3), facecolor='white')
fig.text(.08, .945, 'Studio Varèse | All-path reverberation-time overlay',
         fontsize=20, weight='bold')
fig.text(.08, .901, 'Screened RT60 estimates via T20 · 78.7 m³ · 2 sources × 6 receivers · 34 sweeps retained',
         fontsize=11, color='#526570')
left = fig.add_axes([.08, .44, .30, .365])
zoom = fig.add_axes([.49, .44, .46, .365])
left.set_title('A. Use-case references for context', loc='left', fontsize=11, pad=16, weight='bold')
zoom.set_title('B. Same results, enlarged', loc='left', fontsize=11, pad=16, weight='bold')

left.axhspan(.4, .6, color='#f5e7cf', zorder=0)
left.text(1.5, .505, 'REW broad reference\n0.4–0.6 s', ha='center', va='center',
          fontsize=10, color='#7d633b', linespacing=1.5)
left.annotate(f'EBU nominal Tm ≈ {EBU_TM:.3f} s\n(listening-room guide)',
              xy=(1.25, EBU_TM), xytext=(.45, .315), fontsize=8.6,
              color='#526570', arrowprops={'arrowstyle': '-', 'color': '#526570', 'lw': .8})

for ax in (left, zoom):
    ax.axhline(EBU_TM, color='#526570', lw=1, ls=(0, (5, 3)), zorder=1)
    for i, hz in enumerate(BANDS):
        records = [r for r in INDIVIDUAL if r['frequency_hz'] == hz and r['t20_seconds'] is not None]
        # Fixed small horizontal spread is display-only; all values belong to the same octave band.
        jitter = np.linspace(-.055, .055, len(records)) if records else []
        ax.scatter(i + np.asarray(jitter), [r['t20_seconds'] for r in records],
                   s=16, facecolors='#82939c', edgecolors='white', linewidths=.25,
                   alpha=.38, zorder=2)
    for source in ('S1', 'S2'):
        for point_idx in range(1, 7):
            p = PAIRS[(source, f'P{point_idx}')]
            values = [p['band_decay'][str(h)]['t20']['seconds'] for h in BANDS]
            yy = np.array([np.nan if v is None else v for v in values])
            ax.plot(XS, yy, color=COLORS[point_idx-1],
                    ls='-' if source == 'S1' else (0, (4, 3)),
                    marker='o' if source == 'S1' else 's', ms=4.8,
                    mfc=COLORS[point_idx-1] if source == 'S1' else 'white',
                    markeredgewidth=1.1, lw=1.25, alpha=.95, zorder=3)
    ax.set_xlim(-.22, 3.22)
    ax.set_xticks(XS, labels=['500 Hz', '1 kHz', '2 kHz', '4 kHz'])
    ax.tick_params(axis='both', length=0, pad=8)
    ax.grid(axis='y', alpha=.2, lw=.65)
    ax.set_ylabel('Estimated RT60 from T20 (seconds)', labelpad=9)
    ax.set_xlabel('Octave-band center frequency', labelpad=10)
left.set_ylim(0, .65)
left.set_yticks(np.arange(0, .651, .1))
zoom.set_ylim(.105, .26)
zoom.set_yticks(np.arange(.12, .261, .02))
zoom.yaxis.set_minor_locator(MultipleLocator(.01))
zoom.grid(axis='y', which='minor', alpha=.1, lw=.5)
zoom.text(3.1, EBU_TM + .003, '0.231 s nominal guide', color='#657a88',
          ha='right', fontsize=8.2, bbox={'facecolor': 'white', 'alpha': .85, 'edgecolor': 'none', 'pad': 1})

fig.text(.08, .327,
         'Colored lines: paired path estimates. Solid circles: S1. Dashed squares: S2. Gray dots: accepted individual fits.',
         fontsize=9.3, color='#354e5c')
handles, labels = [], []
for point_idx in range(1, 7):
    for source in ('S1', 'S2'):
        p = PAIRS[(source, f'P{point_idx}')]
        n = sum(p['band_decay'][str(h)]['t20']['seconds'] is not None for h in BANDS)
        handles.append(Line2D([0], [0], color=COLORS[point_idx-1],
                               ls='-' if source == 'S1' else '--',
                               marker='o' if source == 'S1' else 's', ms=4.5,
                               mfc=COLORS[point_idx-1] if source == 'S1' else 'white', lw=1.2))
        suffix = '*' if p['review_flag'] else ''
        labels.append(f'{source}–P{point_idx}{suffix} ({n}/4)')
fig.legend(handles, labels, ncol=6, loc='upper center', bbox_to_anchor=(.52, .295),
           frameon=False, fontsize=8.8, columnspacing=1.6, handlelength=2, labelspacing=1.0)

fig.text(.08, .178,
         'Paired curves: latest two captures per path (24 records). Gray dots include the additional 10 captures; jitter is display-only.',
         fontsize=8.5, color='#526570')
fig.text(.08, .145,
         'Accepted paired estimates: 6/12 at 500 Hz, 6/12 at 1 kHz, 5/12 at 2 kHz, 11/12 at 4 kHz. Gaps remain unfilled.',
         fontsize=8.5, color='#526570')
fig.text(.08, .112,
         '*S1–P5 awaits review. S2–P6 has no accepted paired bands. All 12 paths are retained in the legend.',
         fontsize=8.5, color='#526570')
fig.text(.08, .079,
         'References: EBU Tech 3276 §2.3 (nominal Tm, not a per-band cutoff); REW RT60 Help (broad guide, not a universal recording target).',
         fontsize=8.0, color='#687f8c')
fig.text(.08, .046,
         'Only 500 Hz–4 kHz evaluated here. These selected path estimates do not establish a whole-room RT60. Captured 7 Dec 2026.',
         fontsize=8.0, color='#687f8c')

fig.savefig(BASE.with_suffix('.png'), dpi=300)
fig.savefig(BASE.with_suffix('.svg'))
plt.close(fig)
BASE.with_suffix('.json').write_text(json.dumps({
    'source_data': str(SOURCE), 'record_count': DATA['record_count'],
    'primary_record_count': DATA['primary_record_count'], 'path_count': len(PAIRS),
    'band_centers_hz': BANDS, 'accepted_paired_counts': PAIR_COUNTS,
    'pair_results': [{
        'source': p['source'], 'receiver': p['point'], 'primary_repeats': p['primary_repeats'],
        'paired_t20_seconds': [p['band_decay'][str(h)]['t20']['seconds'] for h in BANDS],
        'review_flag': p['review_flag'],
    } for p in DATA['pairs']],
    'individual_results': INDIVIDUAL,
    'room_volume_m3': VOLUME, 'ebu_nominal_tm_seconds': EBU_TM,
    'references': {
        'EBU_Tech3276': 'https://tech.ebu.ch/docs/tech/tech3276.pdf',
        'REW_RT60_help': 'https://www.roomeqwizard.com/help/help_en-GB/html/graph_rt60.html',
    },
    'note': 'No new fits or relaxed criteria. NaN gaps are not connected or replaced by zero. '
            'Gray points show only accepted single-record estimates among all 34 records; '
            'colored points require the paired project checks. Reference values are context, not compliance limits.',
}, indent=2))
print(BASE.with_suffix('.png'))
print(BASE.with_suffix('.svg'))
