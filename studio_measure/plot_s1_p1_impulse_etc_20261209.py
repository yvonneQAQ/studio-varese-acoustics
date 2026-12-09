"""Plot the saved S1-P1 primary IRs. Offline only; originals stay unchanged."""
import os
import tempfile
os.environ.setdefault('MPLCONFIGDIR',tempfile.gettempdir() + '/studio-mpl-cache')
from pathlib import Path
import json
import numpy as np
from scipy import signal, ndimage
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parent.parent
DATA=ROOT/'output/studio_rir_six_positions_2026-12-07'
OUT=ROOT/'output/s1_p1_impulse_etc_2026-12-09'
OUT.mkdir(exist_ok=True)
survey=json.loads((DATA/'analysis_data.json').read_text())
pair=next(q for q in survey['pairs'] if (q['source'],q['point'])==('S1','P1'))
curves={}
for repeat in pair['primary_repeats']:
    with np.load(DATA/f'raw/S1_P1/repeat_{repeat}.npz') as z:
        x=z['ir'].astype(float)
        fs=int(z['sample_rate'])
    peak=int(np.argmax(abs(x)))
    t=(np.arange(len(x))-peak)/fs*1000
    y=signal.sosfiltfilt(signal.butter(4,[100,10000],fs=fs,btype='bandpass',output='sos'),x)
    # Identical band, RMS envelope and main-peak reference as the survey analysis.
    power=ndimage.uniform_filter1d(abs(signal.hilbert(y))**2,max(1,int(.00015*fs)))
    env=10*np.log10(np.maximum(power,1e-30))
    env-=max(env[max(0,peak-48):peak+int(.003*fs)])
    curves[repeat]={'t':t,'ir':x/max(abs(x)),'etc':env,'peak':peak}

latest=pair['primary_repeats'][-1]
c=curves[latest]
events=[]
for name,lo,hi in [('A',2.1,2.9),('B',4.1,4.95),('C',13.3,14.1),('D',20.0,20.9)]:
    values=[]
    for repeat in pair['primary_repeats']:
        a=curves[repeat]
        ids=np.flatnonzero((a['t']>=lo)&(a['t']<=hi))
        i=int(ids[np.argmax(a['etc'][ids])])
        values.append({'repeat':repeat,'delay_ms_from_largest_peak':float(a['t'][i]),
            'relative_envelope_db':float(a['etc'][i])})
    events.append({'label':name,'search_window_ms':[lo,hi],'repeat_values':values})

plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,
    'axes.spines.top':False,'axes.spines.right':False})
fig,axs=plt.subplots(2,1,figsize=(11,7.8),sharex=True,
    gridspec_kw={'height_ratios':[.9,1.1]})
fig.subplots_adjust(left=.105,right=.975,bottom=.17,top=.85,hspace=.42)
fig.suptitle('S1-P1 | Impulse response and early arrivals',fontsize=19,fontweight='bold',y=.97)
fig.text(.5,.91,'Time zero = largest IR peak | Solid: repeat 7 | Dotted: repeat 6',ha='center',fontsize=11,color='#48586a')
for repeat in pair['primary_repeats']:
    a=curves[repeat]
    mask=(a['t']>=-1)&(a['t']<=50)
    axs[0].plot(a['t'][mask],a['ir'][mask],color='#1677a6' if repeat==latest else '#dc8b34',
        lw=1.1 if repeat==latest else .85,ls='-' if repeat==latest else ':',
        label=f'Repeat {repeat}',alpha=1 if repeat==latest else .85)
    axs[1].plot(a['t'][mask],a['etc'][mask],color='#1677a6' if repeat==latest else '#dc8b34',
        lw=1.5 if repeat==latest else 1,ls='-' if repeat==latest else ':',
        alpha=1 if repeat==latest else .85)
axs[0].set(ylim=(-1.08,1.08),ylabel='Normalized amplitude',title='Impulse: signed waveform (full exported bandwidth)')
axs[0].axhline(0,color='#7e8b97',lw=.7)
axs[0].annotate('Main peak: 0 ms',xy=(0,float(c['ir'][c['peak']])),xytext=(7,.65),
    arrowprops={'arrowstyle':'->','color':'#283b4b'},color='#283b4b',fontsize=11)
axs[0].legend(loc='upper right',ncol=2,fontsize=10)
axs[1].set(ylim=(-50,3),ylabel='Envelope level relative to main peak (dB)',
    xlabel='Time after largest IR peak (ms)',title='ETC: 100 Hz-10 kHz envelope, 0.15 ms RMS smoothing')
axs[1].axhline(0,color='#7e8b97',lw=.7)
for event in events:
    v=event['repeat_values'][-1]
    x,y=v['delay_ms_from_largest_peak'],v['relative_envelope_db']
    axs[1].plot(x,y,'o',color='#b54732',ms=5,zorder=5)
    axs[1].annotate(event['label'],(x,y),xytext=(0,8),textcoords='offset points',
        ha='center',va='bottom',color='#9e3827',fontsize=12,fontweight='bold')
for ax in axs:
    ax.axvline(0,color='#7e8b97',lw=.7,ls='--')
    ax.set_xlim(-1,50)
    ax.set_xticks([0,5,10,15,20,25,30,35,40,45,50])
    ax.grid(alpha=.19)
fig.text(.105,.055,'ETC labels (repeat 7): A 2.52 ms / -16.9 dB; B 4.58 ms / -13.5 dB; C 13.71 ms / -20.8 dB; D 20.44 ms / -19.5 dB.\n'
    'Exported REW IRs, offline plot. Later peaks are candidate arrivals, not identified walls. No absolute timing reference; levels are not dBA.',
    fontsize=9,color='#48586a')
fig.savefig(OUT/'s1_p1_impulse_etc.png',dpi=190,facecolor='white')
plt.close(fig)

summary={'source':'S1','receiver':'P1','primary_repeats':pair['primary_repeats'],
    'primary_uuids':pair['primary_uuids'],
    'impulse':'Full exported IR, signed amplitude divided by each record absolute maximum, aligned to that maximum.',
    'etc':'4th-order Butterworth 100 Hz-10 kHz bandpass, zero-phase sosfiltfilt of full IR; squared Hilbert envelope averaged over 7 samples (0.146 ms at 48 kHz); 10 log10 power; re-referenced to envelope maximum within -1 to +3 ms of raw IR maximum.',
    'display_range_ms':[-1,50],'events':events,
    'limits':['No absolute timing reference; all delays relative to largest raw IR peak.',
        'Largest peak is a plotting reference, not independently confirmed direct arrival.',
        'Band-limited ETC levels depend on filtering and smoothing and are not an exact REW GUI rendering.',
        'Peaks include room, loudspeaker and signal-chain effects; not all are proven individual wall reflections.',
        'No physical geometry or wall attribution inferred. No acceptance thresholds applied.',
        'The survey postpeak summary searched 5-50 ms; this plot additionally shows the 4.58 ms peak outside that earlier search interval.']}
(OUT/'analysis.json').write_text(json.dumps(summary,indent=2,allow_nan=False))
print('OUT',OUT)
for e in events:print(e['label'],[(v['repeat'],round(v['delay_ms_from_largest_peak'],3),round(v['relative_envelope_db'],2)) for v in e['repeat_values']])
