"""Full measured-band frequency plot for step-by-step reading; saved data only."""
from pathlib import Path
import json,os
import tempfile
os.environ.setdefault('MPLCONFIGDIR',tempfile.gettempdir() + '/studio-mpl-cache')
import numpy as np
from scipy.ndimage import gaussian_filter1d
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import NullFormatter
root=Path(__file__).resolve().parent.parent
packet=root/'output/studio_rir_six_positions_2026-12-07'
s=json.loads((packet/'analysis_data.json').read_text())
colors=['#0072B2','#D55E00','#009E73','#CC79A7','#E69F00','#56B4E9']
curves={}
for n in range(1,7):
 q=next(q for q in s['pairs'] if q['source']=='S1' and q['point']==f'P{n}')
 z=[np.load(packet/'raw'/f'S1_P{n}'/f'repeat_{k}.npz') for k in q['primary_repeats']]
 f=z[0]['frequency_hz'];fr=10*np.log10(np.mean(10**(np.array([a['magnitude_db'] for a in z],dtype=float)/10),axis=0))
 ref=np.median(fr[(f>=300)&(f<=1000)]);curve=10*np.log10(gaussian_filter1d(10**((fr-ref)/10),96/12/2.35482));curves[n]=curve
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'axes.spines.top':False,'axes.spines.right':False})
fig,ax=plt.subplots(figsize=(12.2,5.7));ax.axvspan(20,60,color='#dfe5e9',alpha=.6);ax.axvspan(300,1000,color='#eef3ed',alpha=.8)
for n in range(2,7):ax.semilogx(f,curves[n],color=colors[n-1],alpha=.38,lw=1,label=f'P{n}')
ax.semilogx(f,curves[1],color=colors[0],lw=2.6,label='P1 (focus)',zorder=5)
ax.axhline(0,color='#52616b',ls='--',lw=1)
mask=(f>=150)&(f<=230);idx=np.flatnonzero(mask)[np.argmax(curves[1][mask])];xp,yp=float(f[idx]),float(curves[1][idx]);ax.scatter([xp],[yp],s=35,color=colors[0],zorder=6);ax.annotate(f'P1: {xp:.0f} Hz, {yp:+.1f} dB',xy=(xp,yp),xytext=(110,22),arrowprops={'arrowstyle':'->','color':colors[0]},color=colors[0],ha='left',fontsize=10)
mask=(f>=65)&(f<=90);idx=np.flatnonzero(mask)[np.argmin(curves[1][mask])];xd,yd=float(f[idx]),float(curves[1][idx]);ax.scatter([xd],[yd],s=35,color=colors[0],zorder=6);ax.annotate(f'P1: {xd:.0f} Hz, {yd:+.1f} dB',xy=(xd,yd),xytext=(90,-23),arrowprops={'arrowstyle':'->','color':colors[0]},color=colors[0],ha='left',fontsize=10)
ax.text(27,22,'Diagnostic\nlow-frequency range',fontsize=9,color='#536573',ha='left')
ax.text(540,22,'Reference band\n300-1000 Hz',fontsize=9,color='#536573',ha='center')
ax.set(xlim=(20,20000),ylim=(-45,29),title='Full-range frequency response: speaker S1 at microphone positions P1-P6',xlabel='Frequency (Hz) — logarithmic scale',ylabel='Relative level (dB)')
ticks=[20,40,80,160,315,630,1250,2500,5000,10000,20000];ax.set_xticks(ticks,labels=['20','40','80','160','315','630','1.25k','2.5k','5k','10k','20k']);ax.xaxis.set_minor_formatter(NullFormatter());ax.set_yticks([-40,-30,-20,-10,0,10,20]);ax.grid(alpha=.2)
handles,labels=ax.get_legend_handles_labels();ax.legend([handles[-1]]+handles[:-1],[labels[-1]]+labels[:-1],ncol=6,loc='lower center',fontsize=9,framealpha=.95)
fig.text(.5,.015,'0 dB = each position\'s 300-1000 Hz median before additional smoothing. Latest two sweeps averaged; 1/12-octave Gaussian power smoothing.\nMeasured 2026-12-07. Curves include the loudspeaker, room path and microphone response.',ha='center',fontsize=9,color='#536573')
fig.tight_layout(rect=[0,.08,1,1]);path=root/'output/rir_explainer_s1_fullband_2026-12-08.png';fig.savefig(path,dpi=180);plt.close(fig)
print('FIGURE',path);print('P1_PEAK',xp,yp,'P1_DIP',xd,yd);print('FREQUENCY_RANGE',float(f[0]),float(f[-1]),'MIN_LEVEL',min(float(min(c)) for c in curves.values()))
