"""Compare exported IRs offline. No playback, routing, or original-data changes."""
import os
import tempfile
os.environ.setdefault('MPLCONFIGDIR', tempfile.gettempdir() + '/studio-mpl-cache')
from pathlib import Path
import csv
import json
import numpy as np
from scipy import signal
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'output/studio_rir_six_positions_2026-12-07'
OUT = ROOT / 'output/85hz_all_positions_2026-12-09'
OUT.mkdir(exist_ok=True)
SURVEY = json.loads((DATA/'analysis_data.json').read_text())
CENTRES = [85, 125, 190, 250]

def power_db_mean(db, axis=0):
    return 10*np.log10(np.mean(10**(np.asarray(db)/10), axis=axis))

def analyse(source, point, repeat, window_ms=100):
    path = DATA/f'raw/{source}_{point}/repeat_{repeat}.npz'
    with np.load(path) as z:
        x = z['ir'].astype(float)
        fs = int(z['sample_rate'])
    peak = int(np.argmax(abs(x)))
    pre = round(.25*fs)
    n = round(window_ms/1000*fs)
    f, t, stft = signal.stft(x[peak-pre:], fs=fs, window='hann',
        nperseg=n, noverlap=n-round(.005*fs), nfft=4*n,
        boundary=None, padded=False)
    t -= pre/fs
    power = abs(stft)**2
    curves, metrics = {}, {}
    for c in CENTRES:
        p = power[(f >= c-10) & (f <= c+10)].mean(axis=0)
        ix = int(np.argmax(np.where((t >= 0) & (t <= .12), p, 0)))
        db = 10*np.log10(np.maximum(p/p[ix], 1e-30))
        tail = float(10*np.log10(np.median(p[(t >= 1) & (t <= 1.5)])/p[ix]))
        curves[c] = db
        metrics[str(c)] = {
            'early_peak_time_ms': float(t[ix]*1000),
            'db_at_200ms': float(db[np.argmin(abs(t-.2))]),
            'db_at_300ms': float(db[np.argmin(abs(t-.3))]),
            'late_tail_baseline_db': tail,
        }
    return t, curves, metrics

records, plot_data, sensitivity = [], {}, []
for q in SURVEY['pairs']:
    s, p = q['source'], q['point']
    reps = [analyse(s,p,k) for k in q['primary_repeats']]
    t = reps[-1][0]
    if not np.allclose(reps[0][0], t):
        raise ValueError('Repeat time grids differ')
    means = {c:power_db_mean([r[1][c] for r in reps]) for c in CENTRES}
    mask = (t >= 0) & (t <= .5)
    plot_data[(s,p)] = {'time':t[mask], 'mean':means[85][mask],
        'low':np.minimum(reps[0][1][85],reps[1][1][85])[mask],
        'high':np.maximum(reps[0][1][85],reps[1][1][85])[mask]}
    row = {'source':s,'point':p,'primary_repeats':q['primary_repeats'],
        'primary_uuids':q['primary_uuids'],'review_flag':q['review_flag'],
        'per_repeat':{str(k):r[2] for k,r in zip(q['primary_repeats'],reps)},
        'mean_normalized_band_level_db':{
            str(c):{str(ms):float(means[c][np.argmin(abs(t-ms/1000))]) for ms in [100,200,300]}
            for c in CENTRES},
        'max_repeat_difference_85_db_at_200_300ms':max(
            abs(reps[0][2]['85'][f'db_at_{ms}ms']-reps[1][2]['85'][f'db_at_{ms}ms']) for ms in [200,300]),
    }
    records.append(row)
    for w in [80,120]:
        rr = [analyse(s,p,k,w) for k in q['primary_repeats']]
        vals = {str(ms):float(power_db_mean([r[2]['85'][f'db_at_{ms}ms'] for r in rr])) for ms in [200,300]}
        sensitivity.append({'source':s,'point':p,'window_ms':w,'mean_85_db':vals})

lookup = {(r['source'],r['point']):r for r in records}
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,
    'axes.spines.top':False,'axes.spines.right':False})

# Simple summary: a fixed-time comparison avoids ambiguous first threshold crossings
# in non-monotonic, beating decay curves (notably S1-P6).
fig, axs = plt.subplots(1,2,figsize=(10.5,5.9),sharey=True)
fig.subplots_adjust(left=.10,right=.84,top=.77,bottom=.20,wspace=.24)
fig.suptitle('85 Hz region | all six positions, both sources',fontsize=18,fontweight='bold',y=.97)
fig.text(.5,.87,'Closer to 0 dB / warmer colour = more remaining energy at that time',
    ha='center',fontsize=11)
for ax,s in zip(axs,['S1','S2']):
    mat=np.array([[lookup[(s,f'P{i}')]['mean_normalized_band_level_db']['85'][str(ms)]
        for ms in [200,300]] for i in range(1,7)])
    im=ax.imshow(mat,cmap='YlOrRd',vmin=-40,vmax=-15,aspect='auto')
    for i in range(6):
        for j in range(2):
            value=mat[i,j]
            ax.text(j,i,f'{value:.1f} dB',ha='center',va='center',fontsize=13,
                fontweight='bold' if (s=='S1' and i==0) else 'normal',
                color='white' if value>-24 else '#382f29')
    ax.set_xticks([0,1],labels=['At 200 ms','At 300 ms'])
    ax.set_yticks(range(6),labels=[f'P{i}' for i in range(1,7)])
    ax.set_title(s,fontsize=15,fontweight='bold',pad=13)
    ax.tick_params(length=0)
    ax.set_xticks([-.5,.5,1.5],minor=True)
    ax.set_yticks(np.arange(-.5,6,1),minor=True)
    ax.grid(which='minor',color='white',lw=3)
    ax.tick_params(which='minor',length=0)
axs[0].add_patch(Rectangle((-.48,-.48),1.96,.96,fill=False,edgecolor='#172b3b',lw=2.6))
cax=fig.add_axes([.88,.20,.024,.57])
cb=fig.colorbar(im,cax=cax);cb.set_label('dB relative to each path\'s early band peak',fontsize=10)
fig.text(.10,.055,'Black outline: S1-P1 reference. 75-95 Hz band; two repeats per path, independently normalized then power-averaged.\n'
    '100 ms Hann window / 5 ms hop. Relative windowed levels, not SPL or RT60. S1-P5 retains its review flag.',
    fontsize=9,color='#48586a')
fig.savefig(OUT/'85hz_all_positions_summary.png',dpi=190,facecolor='white');plt.close(fig)

# Actual curves retain the temporal behaviour and illustrate threshold recrossings.
fig,axs=plt.subplots(2,1,figsize=(10.5,8.1),sharex=True,sharey=True)
fig.subplots_adjust(left=.11,right=.97,top=.87,bottom=.14,hspace=.32)
fig.suptitle('85 Hz decay curves | S1-P1 shown as the reference',fontsize=17,fontweight='bold',y=.97)
colors=['#172b3b','#d55e00','#009e73','#cc79a7','#c28a00','#168ac2']
base=plot_data[('S1','P1')]
for ax,s in zip(axs,['S1','S2']):
    for i in range(1,7):
        a=plot_data[(s,f'P{i}')]
        ax.fill_between(a['time']*1000,a['low'],a['high'],color=colors[i-1],alpha=.13,lw=0)
        ax.plot(a['time']*1000,a['mean'],color=colors[i-1],lw=2.8 if (s=='S1' and i==1) else 1.7,
            label=f'P{i}'+(' (reference)' if (s=='S1' and i==1) else ''))
    if s=='S2':
        ax.plot(base['time']*1000,base['mean'],color='#172b3b',lw=2.5,ls='--',label='S1-P1 reference')
    ax.axhline(-20,color='#8d9ba6',lw=.8,ls=':')
    for ms in [200,300]:ax.axvline(ms,color='#a9b3bc',lw=.8,ls=':')
    ax.set(xlim=(0,400),ylim=(-55,2),ylabel='Relative level (dB)',title=f'{s}: same 75-95 Hz band at P1-P6')
    ax.grid(alpha=.18)
    ax.legend(ncol=4,fontsize=9,loc='lower left')
axs[-1].set_xlabel('Time after largest IR peak (ms)')
fig.text(.11,.045,'Higher curve = more remaining energy relative to that path\'s own early peak. Shading: two-repeat range.\n'
    '100 ms Hann analysis window blurs time by about +/-50 ms; no absolute propagation timing or RT60 is inferred.',
    fontsize=9,color='#48586a')
fig.savefig(OUT/'85hz_all_positions_curves.png',dpi=190,facecolor='white');plt.close(fig)

summary={'date':'2026-12-09','scope':'S1/S2 x P1-P6; same 24 primary IRs as six-position report',
    'reference_path':'S1-P1','band_hz':[75,95],
    'method':'STFT: periodic Hann 100 ms, hop 5 ms, nfft 4x window; arithmetic mean of spectral powers within equal-width bands. Normalize each repeat to its 0-120 ms band-power maximum; average normalized powers of the two repeats. No raw IR waveform averaging.',
    'timing':'window centres relative to each IR largest peak; no timing reference; about +/-50 ms window support',
    'limits':['Fixed-time relative levels do not give RT60 or decay constants.',
        'Normalization removes initial level differences: these values do not compare absolute loudness at the positions.',
        'Non-monotonic decays may cross a threshold more than once; do not rank using the first -20 dB crossing.',
        '75-95 Hz is not a uniquely identified 85 Hz mode.',
        'Late-tail baseline is an IR-analysis baseline, not a calibrated room-noise level.',
        'S1-P5 review flag remains; physical pattern, geometry and absolute SPL not independently verified.'],
    'records':records,'window_sensitivity':sensitivity}
(OUT/'analysis.json').write_text(json.dumps(summary,indent=2,allow_nan=False))
with (OUT/'comparison.csv').open('w',newline='') as h:
    w=csv.writer(h);w.writerow(['source','point','relative_85_db_at_200ms','relative_85_db_at_300ms','max_repeat_difference_db','review_flag'])
    for r in records:
        a=r['mean_normalized_band_level_db']['85']
        w.writerow([r['source'],r['point'],a['200'],a['300'],r['max_repeat_difference_85_db_at_200_300ms'],r['review_flag']])
for r in records:
    print(r['source'],r['point'],{c:{ms:round(v,1) for ms,v in a.items() if ms in ['200','300']} for c,a in r['mean_normalized_band_level_db'].items()},
          'repeat diff',round(r['max_repeat_difference_85_db_at_200_300ms'],2))
print('SENSITIVITY max abs difference at 200/300ms',max(abs(r['mean_85_db'][ms]-lookup[(r['source'],r['point'])]['mean_normalized_band_level_db']['85'][ms]) for r in sensitivity for ms in ['200','300']))
print('OUT',OUT)
