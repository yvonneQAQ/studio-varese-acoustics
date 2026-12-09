"""All saved survey IRs overlaid offline. No REW control or original changes."""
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
OUT=ROOT/'output/all_impulse_etc_2026-12-09'
OUT.mkdir(exist_ok=True)
survey=json.loads((DATA/'analysis_data.json').read_text())
curves={}
records=[]
for q in survey['pairs']:
    key=(q['source'],q['point'])
    curves[key]=[]
    for k in range(1,q['capture_count']+1):
        with np.load(DATA/f'raw/{key[0]}_{key[1]}/repeat_{k}.npz') as z:
            x=z['ir'].astype(float)
            fs=int(z['sample_rate'])
        peak=int(np.argmax(abs(x)))
        t=(np.arange(len(x))-peak)/fs*1000
        y=signal.sosfiltfilt(signal.butter(4,[100,10000],fs=fs,btype='bandpass',output='sos'),x)
        env=ndimage.uniform_filter1d(abs(signal.hilbert(y))**2,max(1,int(.00015*fs)))
        db=10*np.log10(np.maximum(env,1e-30))
        db-=max(db[peak-48:peak+int(.003*fs)])
        # Local maxima only: do not mistake a search-window boundary for an arrival.
        ids,_=signal.find_peaks(db,distance=round(.0006*fs))
        candidates=[i for i in ids if 1<=t[i]<=50]
        candidates=sorted(candidates,key=lambda i:db[i],reverse=True)[:8]
        row={'source':key[0],'point':key[1],'repeat':k,
            'primary':k in q['primary_repeats'],
            'candidate_local_peaks_1_50ms':[
                {'delay_ms':float(t[i]),'relative_envelope_db':float(db[i])} for i in candidates]}
        records.append(row)
        mask=(t>=-1)&(t<=50)
        curves[key].append({'t':t[mask],'ir':(x/max(abs(x)))[mask],
            'etc':db[mask],'repeat':k})

plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,
    'axes.spines.top':False,'axes.spines.right':False})
C=['#172b3b','#d55e00','#009e73','#cc79a7','#c28a00','#168ac2']
def draw(ax,key,kind,label=False):
    s,p=key;i=int(p[1:])-1;color=C[i];ls='-' if s=='S1' else '--'
    for a in curves[key]:
        ax.plot(a['t'],a[kind],color=color,lw=.6,alpha=.16,ls=ls)
    a=curves[key][-1]
    ax.plot(a['t'],a[kind],color=color,lw=2.2 if p=='P1' else 1.1,
        alpha=1 if p=='P1' else .85,ls=ls,label=f'{s}-{p}' if label else None)

fig,axs=plt.subplots(2,1,figsize=(12,8.2),sharex=True,
    gridspec_kw={'height_ratios':[.8,1.2]})
fig.subplots_adjust(left=.10,right=.975,bottom=.23,top=.85,hspace=.34)
fig.suptitle('All 12 paths | Impulse and ETC overlay',fontsize=19,fontweight='bold',y=.97)
fig.text(.5,.91,'34 saved measurements: pale repeats + latest record per path | S1 solid / S2 dashed',
    ha='center',fontsize=11,color='#48586a')
for key in curves:
    draw(axs[0],key,'ir')
    draw(axs[1],key,'etc',label=True)
axs[0].set(ylim=(-1.08,1.08),ylabel='Normalized amplitude',
    title='Impulse: full exported bandwidth, each waveform aligned to its largest peak')
axs[0].axhline(0,color='#7e8b97',lw=.6)
axs[1].set(ylim=(-50,4),ylabel='Envelope relative to main peak (dB)',
    xlabel='Time after largest IR peak (ms)',title='ETC: 100 Hz-10 kHz, 0.15 ms RMS smoothing')
axs[1].axhline(0,color='#7e8b97',lw=.6)
axs[1].annotate('S1-P1: 4.58 ms / -13.5 dB',xy=(4.583,-13.46),xytext=(10,-7),
    arrowprops={'arrowstyle':'->','color':'#172b3b'},color='#172b3b',fontsize=10,
    bbox={'facecolor':'white','edgecolor':'none','alpha':.88,'pad':2})
axs[1].annotate('S2-P1: 6.92 ms / -1.9 dB',xy=(6.917,-1.87),xytext=(16,-.5),
    arrowprops={'arrowstyle':'->','color':'#172b3b'},color='#172b3b',fontsize=10,
    bbox={'facecolor':'white','edgecolor':'none','alpha':.88,'pad':2})
for ax in axs:
    ax.set_xlim(-1,50);ax.set_xticks(np.arange(0,51,5));ax.grid(alpha=.18)
    ax.axvline(0,color='#7e8b97',lw=.7,ls=':')
handles,labels=axs[1].get_legend_handles_labels()
fig.legend(handles,labels,loc='lower center',bbox_to_anchor=(.54,.08),ncol=6,fontsize=9,frameon=False)
fig.text(.10,.025,'P1 black; P2 orange; P3 green; P4 pink; P5 gold; P6 blue. Each path uses its own peak reference.\n'
    'Offline plot of saved REW IRs; no absolute arrival timing or dBA. Later peaks are not automatically identified wall reflections.',
    fontsize=9,color='#48586a')
fig.savefig(OUT/'all_impulse_etc_overlay.png',dpi=190,facecolor='white');plt.close(fig)

# A less crowded source-separated version, with the identical axes and definitions.
fig,axs=plt.subplots(2,2,figsize=(12,8.2),sharex=True,sharey='row',
    gridspec_kw={'height_ratios':[.8,1.2]})
fig.subplots_adjust(left=.095,right=.975,bottom=.18,top=.84,hspace=.37,wspace=.12)
fig.suptitle('Early-response comparison | six positions per source',fontsize=19,fontweight='bold',y=.97)
fig.text(.5,.91,'Pale lines: every saved repeat | Strong lines: latest record per path',ha='center',fontsize=11,color='#48586a')
for col,s in enumerate(['S1','S2']):
    for n in range(1,7):
        draw(axs[0,col],(s,f'P{n}'),'ir')
        draw(axs[1,col],(s,f'P{n}'),'etc',label=True)
    axs[0,col].set(title=f'{s} | Impulse',ylim=(-1.08,1.08))
    axs[1,col].set(title=f'{s} | ETC (100 Hz-10 kHz)',ylim=(-50,4),xlabel='ms after largest IR peak')
    for ax in axs[:,col]:
        ax.set_xlim(-1,50);ax.set_xticks([0,10,20,30,40,50]);ax.grid(alpha=.18)
        ax.axvline(0,color='#7e8b97',lw=.7,ls=':')
    axs[1,col].legend(ncol=3,loc='lower left',fontsize=8.8)
axs[0,0].set_ylabel('Normalized amplitude')
axs[1,0].set_ylabel('Envelope relative to main peak (dB)')
fig.text(.095,.055,'34 saved measurements in total. Same processing and axis limits for both sources; each path has its own main-peak reference.\n'
    'These are candidate early arrivals, not independently located wall reflections. S1-P5 retains the original review flag.',
    fontsize=9,color='#48586a')
fig.savefig(OUT/'impulse_etc_by_source.png',dpi=190,facecolor='white');plt.close(fig)

summary={'record_count':len(records),'path_count':len(curves),
    'method':'Same processing as S1-P1 plot: raw signed IR normalized to absolute maximum; 100-10000 Hz zero-phase 4th-order Butterworth + squared Hilbert envelope + 7-sample RMS-power smoothing; envelope normalized to its maximum within -1 to +3 ms of raw IR maximum.',
    'display':'All 34 repeats drawn pale; latest record per each of 12 paths drawn strong. No averaging across paths.',
    'source_styles':{'S1':'solid','S2':'dashed'},
    'limits':['No timing reference; peak-aligned traces do not retain physical flight time.',
        'Envelope levels are band-limited, smoothed relative values, not calibrated SPL or dBA.',
        'Local maxima are candidates, not proof of discrete wall reflections; speaker and signal-chain responses are included.',
        'All repeats displayed; only latest two per path form the existing report primary set.',
        'S1-P5 review remains pending; no treatment or new physical measurement performed.'],
    'records':records}
(OUT/'analysis.json').write_text(json.dumps(summary,indent=2,allow_nan=False))
print('OUT',OUT,'RECORDS',len(records),'PATHS',len(curves))
for q in survey['pairs']:
    rows=[r for r in records if (r['source'],r['point'])==(q['source'],q['point']) and r['primary']]
    print(q['source'],q['point'],[[round(r['candidate_local_peaks_1_50ms'][0]['delay_ms'],2),round(r['candidate_local_peaks_1_50ms'][0]['relative_envelope_db'],1)] for r in rows])
