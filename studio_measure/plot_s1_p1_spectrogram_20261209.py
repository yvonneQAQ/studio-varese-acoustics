"""Offline S1-P1 decay comparison from saved IRs; never controls REW."""
import os
import tempfile
os.environ.setdefault('MPLCONFIGDIR', tempfile.gettempdir() + '/studio-mpl-cache')
from pathlib import Path
import json
import numpy as np
from scipy import signal
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'output/studio_rir_six_positions_2026-12-07'
OUT = ROOT / 'output/s1_p1_decay_2026-12-09'
OUT.mkdir(exist_ok=True)
survey = json.loads((DATA / 'analysis_data.json').read_text())
pair = next(q for q in survey['pairs'] if (q['source'], q['point']) == ('S1', 'P1'))

def analyse(repeat, window_ms=100):
    path = DATA / f'raw/S1_P1/repeat_{repeat}.npz'
    z = np.load(path)
    x = z['ir'].astype(float)
    fs = int(z['sample_rate'])
    peak = int(np.argmax(np.abs(x)))
    pre = round(.25 * fs)
    n = round(window_ms / 1000 * fs)
    f, t, stft = signal.stft(x[peak-pre:], fs=fs, window='hann',
        nperseg=n, noverlap=n-round(.005*fs), nfft=4*n,
        boundary=None, padded=False)
    t -= pre/fs
    power = np.abs(stft)**2
    curves, metrics = {}, {}
    for centre in [85, 125, 160, 190, 220, 250]:
        # Equal-width 20 Hz bands, not octave-band RT60 estimates.
        p = power[(f >= centre-10) & (f <= centre+10)].mean(axis=0)
        early = (t >= 0) & (t <= .12)
        peak_idx = int(np.argmax(np.where(early, p, 0)))
        db = 10*np.log10(np.maximum(p/p[peak_idx], 1e-30))
        baseline = 10*np.log10(np.median(p[(t >= 1) & (t <= 1.5)])/p[peak_idx])
        cross = np.flatnonzero((np.arange(len(t)) > peak_idx) & (db <= -20))
        curves[centre] = db
        metrics[str(centre)] = {
            'frequency_band_hz': [centre-10, centre+10],
            'windowed_peak_time_ms': float(t[peak_idx]*1000),
            'first_minus20_time_ms_from_ir_peak': float(t[cross[0]]*1000) if len(cross) else None,
            'db_at_ms': {str(ms): float(db[np.argmin(np.abs(t-ms/1000))]) for ms in [50, 100, 150, 200, 300]},
            'late_tail_baseline_db': float(baseline),
        }
    return f, t, power, curves, metrics

results = {k: analyse(k) for k in pair['primary_repeats']}
latest = pair['primary_repeats'][-1]
f, t, power, curves, _ = results[latest]
fm = (f >= 60) & (f <= 350)
tm = (t >= 0) & (t <= .4)
ref = np.max(power[np.ix_(fm, (t >= 0) & (t <= .12))])
db_map = 10*np.log10(np.maximum(power[np.ix_(fm, tm)]/ref, 1e-30))
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 11,
    'axes.spines.top': False, 'axes.spines.right': False})
fig, (ax, bx) = plt.subplots(2, 1, figsize=(11.5, 9),
    gridspec_kw={'height_ratios': [1.05, 1]})
fig.subplots_adjust(left=.10, right=.91, bottom=.13, top=.88, hspace=.42)
fig.suptitle('S1-P1 | 190 Hz decay check', fontsize=19, fontweight='bold', y=.98)
im = ax.pcolormesh(f[fm], t[tm]*1000, db_map.T,
    shading='auto', cmap='magma', vmin=-60, vmax=0, rasterized=True)
ax.set(xlim=(60,350), ylim=(400,0), xlabel='Frequency (Hz)',
    ylabel='Time after largest IR peak (ms)',
    title='Spectrogram: repeat 7 | one shared level reference across frequencies')
ax.axvline(190, color='#70e7ff', ls='--', lw=1.6)
ax.text(194, 370, '190 Hz', color='#a5f1ff', fontsize=12, fontweight='bold',
    bbox={'facecolor': '#111111', 'alpha': .6, 'edgecolor': 'none', 'pad': 3})
ax.set_xticks([63,85,125,160,190,220,250,300,350])
cb=fig.colorbar(im, ax=ax, pad=.015, fraction=.035)
cb.set_label('Relative level (dB; not SPL)')

colors = {85:'#ca6500',125:'#177cb4',190:'#8e35a8',250:'#168153'}
for centre in [85,125,190,250]:
    for k in pair['primary_repeats']:
        _, tt, _, cc, _ = results[k]
        bx.plot(tt*1000, cc[centre], color=colors[centre],
            lw=(2.7 if centre==190 else 1.8) if k==latest else 1.2,
            ls='-' if k==latest else ':', alpha=1 if k==latest else .65,
            label=f'{centre} Hz (+/-10 Hz)' if k==latest else None)
bx.axhline(-20, color='#8f9ca7', lw=.8, ls='--')
cross=results[latest][4]['190']['first_minus20_time_ms_from_ir_peak']
bx.scatter([cross],[-20],color=colors[190],s=48,zorder=5)
bx.annotate('190 Hz: about -20 dB at 130 ms', xy=(cross,-20), xytext=(170,-12),
    arrowprops={'arrowstyle':'->','color':colors[190]}, color=colors[190],fontsize=10)
bx.set(xlim=(0,350),ylim=(-60,2),xlabel='Time after largest IR peak (ms)',
    ylabel='dB relative to EACH band\'s early peak',
    title='Decay comparison: each band normalized to its own early peak')
bx.grid(alpha=.22)
bx.legend(loc='lower left',ncol=2,fontsize=10)
bx.text(.98,.96,'Solid: repeat 7 | dotted: repeat 6\nNearly overlapping curves indicate repeatability',
    transform=bx.transAxes,ha='right',va='top',fontsize=9,color='#495768')
fig.text(.07,.027,'Offline analysis of exported REW IRs | 100 ms Hann window, 5 ms hop (nominal 10 Hz resolution).\n'
    'Windowing blurs time by roughly +/-50 ms. These are windowed level decays, not RT60 or absolute travel times.',
    fontsize=9,color='#495768')
fig.savefig(OUT/'s1_p1_spectrogram_decay.png',dpi=190,facecolor='white')
plt.close(fig)

summary = {
    'source':'S1','receiver':'P1','primary_repeats':pair['primary_repeats'],
    'primary_uuids':pair['primary_uuids'],
    'method':'STFT of each exported IR, aligned to its largest peak; 100 ms periodic Hann; 5 ms hop; nfft 4x window (zero padding does not improve true resolution).',
    'spectrogram_reference':'single maximum across 60-350 Hz and 0-120 ms, repeat 7',
    'decay_curve_reference':'each 20 Hz band normalized to its own maximum during 0-120 ms; repeats analysed separately, no waveform averaging',
    'timing_note':'window centre relative to largest IR peak; no acquisition timing reference; approximately +/-50 ms window support; not physical flight time',
    'interpretation_note':'not RT60; apparent persistence depends on frequency/time resolution; late-tail baseline is not a calibrated room-noise measurement',
    'metrics_by_repeat':{str(k):v[4] for k,v in results.items()},
    'window_sensitivity_190_hz':{str(w):{str(k):analyse(k,w)[4]['190'] for k in pair['primary_repeats']} for w in [80,120]},
}
(OUT/'analysis.json').write_text(json.dumps(summary,indent=2,allow_nan=False))
print('PNG',OUT/'s1_p1_spectrogram_decay.png')
for k,v in results.items():
    print('REPEAT',k, {str(c): {'minus20_ms':v[4][str(c)]['first_minus20_time_ms_from_ir_peak'],
          'db_at_200ms':round(v[4][str(c)]['db_at_ms']['200'],1)} for c in [85,125,190,250]})
for w, rec in summary['window_sensitivity_190_hz'].items():
    print('WINDOW',w,{k:round(v['first_minus20_time_ms_from_ir_peak'],1) for k,v in rec.items()})
