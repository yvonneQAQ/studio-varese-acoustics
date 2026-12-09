"""Static figures for the six-position report, using only saved real data."""
import os,json
from pathlib import Path
import tempfile
os.environ.setdefault('MPLCONFIGDIR',tempfile.gettempdir() + '/studio-mpl-cache')
import numpy as np
from scipy import ndimage
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.ticker import NullFormatter
from analyse_rir_survey import OUT,power_mean,smooth_db,band_curve,early_envelope
from studio_runner.analysis import filter_response
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':8.3,'axes.titlesize':9,'axes.labelsize':8.4,'legend.fontsize':7.4,'xtick.labelsize':7.5,'ytick.labelsize':7.5,'axes.spines.top':False,'axes.spines.right':False,'savefig.facecolor':'white'})
S=json.loads((OUT/'analysis_data.json').read_text());F=OUT/'figures';F.mkdir(exist_ok=True)
C=['#0072B2','#D55E00','#009E73','#CC79A7','#E69F00','#56B4E9'];SC={'S1':'#176b99','S2':'#c25725'};P={}
for q in S['pairs']:
 key=(q['source'],q['point']);allz=[np.load(OUT/'raw'/f'{key[0]}_{key[1]}'/f'repeat_{k}.npz') for k in range(1,q['capture_count']+1)];z=allz[-2:];f=z[0]['frequency_hz'];fr=power_mean([a['magnitude_db'] for a in z]);ref=np.median(fr[(f>=300)&(f<=1000)]);P[key]={'z':z,'f':f,'shape':fr-ref,'sm':smooth_db(fr-ref),'q':q}
def done(fig,name):
 for ax in fig.axes:
  if ax.get_xscale()=='log':ax.xaxis.set_minor_formatter(NullFormatter())
 fig.tight_layout();fig.savefig(F/name,dpi=200);plt.close(fig)
# Room plan: all coordinates remain proposed, not measured distances.
fig,ax=plt.subplots(figsize=(7.1,4.3));ax.add_patch(Rectangle((0,0),200,240,fill=False,edgecolor='#415769',lw=1.4));plan=S['coordinate_plan']
for i,p in enumerate(plan['receivers']):
 x,y=p['x']/2.54,p['y']/2.54;ax.scatter(x,y,s=85,color=C[i],edgecolor='white',zorder=3);ax.annotate(p['id'],(x,y),xytext=(8,-3),textcoords='offset points');ax.annotate('',(x,y-12),(x,y),arrowprops={'arrowstyle':'->','color':C[i]})
for p in plan['sources']:
 x,y=p['x']/2.54,p['y']/2.54;angle=np.deg2rad(p['yaw']);ax.scatter(x,y,marker='s',s=100,color=SC[p['id']],zorder=4);ax.annotate(p['id']+f' / USB {1 if p["id"]=="S1" else 4}',(x,y),xytext=(-22,14),textcoords='offset points',fontweight='bold');ax.annotate('',(x+23*np.sin(angle),y-23*np.cos(angle)),(x,y),arrowprops={'arrowstyle':'->','color':SC[p['id']],'lw':1.6})
ax.set(xlim=(-5,210),ylim=(250,-10),xlabel='Distance from left wall (inch)',ylabel='Distance from front wall (inch)',title='Coordinate plan / mic arrows fixed at 0 degrees (front wall)');ax.set_aspect('equal');ax.grid(alpha=.16);done(fig,'room_plan.png')
# Six-point relative FR per source, with spatial equal-weight mean.
for s in ['S1','S2']:
 fig,axs=plt.subplots(2,1,figsize=(7.1,4.7),gridspec_kw={'height_ratios':[1.2,1]});sh=np.array([P[(s,f'P{i}')]['sm'] for i in range(1,7)])
 for i in range(6):
  for ax in axs:ax.semilogx(f,sh[i],color=C[i],lw=.9,label=f'P{i+1}',alpha=.9)
 for ax in axs:
  ax.semilogx(f,power_mean(sh),color='#172b3b',lw=1.8,label='Spatial power mean');ax.axhline(0,color='#83919b',lw=.6);ax.grid(alpha=.2);ax.set_ylabel('Relative dB')
 axs[0].set(xlim=(60,16000),ylim=(-24,19),title=f'{s}: six receivers / each referenced to 300-1000 Hz');axs[0].legend(ncol=4,loc='lower right')
 axs[1].set(xlim=(60,300),ylim=(-22,18),xlabel='Frequency (Hz)',title='Low-frequency detail (1/12-octave power smoothing)');axs[1].set_xticks([63,80,100,125,160,200,250,300],labels=['63','80','100','125','160','200','250','300']);done(fig,f'frequency_{s}.png')
# LF heatmap, per-point-normalised, not an absolute sound pressure map.
fig,ax=plt.subplots(figsize=(7.1,4.2));lo=(f>=60)&(f<=500);matrix=np.array([P[(s,f'P{i}')]['sm'][lo] for s in ['S1','S2'] for i in range(1,7)]);xx=np.log2(f[lo]);edges=np.r_[xx[0]-(xx[1]-xx[0])/2,(xx[:-1]+xx[1:])/2,xx[-1]+(xx[-1]-xx[-2])/2];im=ax.pcolormesh(edges,np.arange(13)-.5,matrix,cmap='RdBu_r',vmin=-15,vmax=15,shading='flat');ax.invert_yaxis();ax.set_yticks(range(12),labels=[f'{s}-P{i}' for s in ['S1','S2'] for i in range(1,7)]);ax.set_xticks(np.log2([63,80,100,125,160,200,250,315,400,500]),labels=['63','80','100','125','160','200','250','315','400','500']);ax.axhline(5.5,color='white',lw=2);ax.set(title='Relative low-frequency response across positions',xlabel='Frequency (Hz)');fig.colorbar(im,ax=ax,label='Relative dB');done(fig,'lf_heatmap.png')
# Frequency-specific uncorrected EDC: no RT claim at 125 Hz.
fig,axs=plt.subplots(2,2,figsize=(7.1,4.6))
for row,s in enumerate(['S1','S2']):
 for col,band in enumerate([125,250]):
  ax=axs[row,col]
  for i in range(1,7):
   z=P[(s,f'P{i}')]['z'][-1];t,ed=band_curve(z['ir'],float(z['sample_rate']),band);ax.plot(t*1000,ed,color=C[i-1],lw=.9,label=f'P{i}')
  ax.set(xlim=(0,600),ylim=(-60,1),title=f'{s} / {band} Hz octave',xlabel='ms from IR peak',ylabel='Raw EDC (dB)');ax.grid(alpha=.2)
axs[0,0].legend(ncol=3,loc='lower left');done(fig,'lf_decay.png')
# Accepted pair T20 only, NA is intentionally different from zero.
fig,ax=plt.subplots(figsize=(7.1,4.6));vals=np.array([[q['band_decay'][str(c)]['t20']['seconds'] or np.nan for c in [500,1000,2000,4000]] for q in S['pairs']]);masked=np.ma.masked_invalid(vals);cmap=plt.get_cmap('viridis').copy();cmap.set_bad('#eef1f4');im=ax.imshow(masked,aspect='auto',vmin=.10,vmax=.26,cmap=cmap)
for i in range(12):
 for j in range(4):ax.text(j,i,'NA' if not np.isfinite(vals[i,j]) else f'{vals[i,j]:.3f}',ha='center',va='center',color='#526574' if not np.isfinite(vals[i,j]) else ('white' if vals[i,j]<.20 else '#13212c'),fontsize=8)
ax.set_yticks(range(12),labels=[q['source']+'-'+q['point'] for q in S['pairs']]);ax.set_xticks(range(4),labels=['500 Hz','1 kHz','2 kHz','4 kHz']);ax.set(title='Screened T20 estimates (seconds) / both repeats must qualify');fig.colorbar(im,ax=ax,label='seconds');done(fig,'t20_matrix.png')
# Per-receiver comparison: keep source distinction; do not average IR across sources.
for i in range(1,7):
 pt=f'P{i}';fig,axs=plt.subplots(2,2,figsize=(7.1,4.8))
 for s in ['S1','S2']:
  c=P[(s,pt)];color=SC[s];z=c['z'][-1]
  for rep in c['z']:
   ref=np.median(rep['magnitude_db'][(f>=300)&(f<=1000)]);axs[0,0].semilogx(f,smooth_db(rep['magnitude_db']-ref),color=color,alpha=.32,lw=.7)
  axs[0,0].semilogx(f,c['sm'],color=color,lw=1.2,label=s)
  ir=z['ir'];fs=float(z['sample_rate']);j=np.argmax(abs(ir));tt=(np.arange(len(ir))-j)/fs*1000;axs[0,1].plot(tt,ir/max(abs(ir)),color=color,lw=.7,label=s)
  for k,rep in enumerate(c['z']):
   t,e,_=early_envelope(rep['ir'],float(rep['sample_rate']));axs[1,0].plot(t*1000,e,color=color,alpha=.4 if k==0 else 1,lw=.7,label=s if k else None)
   t,ed=band_curve(rep['ir'],float(rep['sample_rate']),1000);axs[1,1].plot(t*1000,ed,color=color,alpha=.4 if k==0 else 1,lw=.8,label=s if k else None)
 axs[0,0].set(xlim=(60,16000),ylim=(-25,18),title='Relative frequency response',xlabel='Hz',ylabel='Relative dB');axs[0,0].legend()
 axs[0,1].set(xlim=(-1,25),ylim=(-1.05,1.05),title='Peak-aligned IR (latest record)',xlabel='ms',ylabel='Normalised amplitude')
 axs[1,0].set(xlim=(0,100),ylim=(-55,2),title='100 Hz-10 kHz envelope / 0.15 ms RMS',xlabel='ms from largest IR peak',ylabel='Relative dB')
 axs[1,1].set(xlim=(0,350),ylim=(-65,2),title='1 kHz octave / raw EDC',xlabel='ms from largest IR peak',ylabel='Relative dB')
 for ax in axs.flat:ax.grid(alpha=.2)
 fig.suptitle(f'{pt}: S1 and S2 paths / original data, no EQ applied',fontsize=10);done(fig,f'point_{pt}.png')
# Limited mathematical EQ candidate. Still a prediction, no hardware action.
e=S['eq_screen']['S1'];candidate=e.get('limited_trial_candidate',[])
if candidate:
 fig,axs=plt.subplots(2,1,figsize=(7.1,4.2),gridspec_kw={'height_ratios':[2,1]});mean=power_mean([P[('S1',f'P{i}')]['sm'] for i in range(1,7)]);resp=filter_response(candidate,f,48000)
 axs[0].semilogx(f,mean,color=SC['S1'],lw=1.5,label='Measured spatial mean');axs[0].semilogx(f,mean+resp,color='#009E73',lw=1.5,label='Predicted with trial filter');axs[0].axhline(0,color='#71808b',ls='--',lw=.7);axs[0].set(xlim=(60,300),ylim=(-10,15),ylabel='Relative dB',title='S1: limited trial candidate / prediction only');axs[0].legend()
 axs[1].semilogx(f,resp,color='#7047a5',lw=1.5);axs[1].set(xlim=(60,300),ylim=(-2.5,.3),xlabel='Hz',ylabel='Filter gain (dB)',title='191.6 Hz / -2.0 dB / Q 3.0 (RBJ peaking)')
 for ax in axs:ax.grid(alpha=.2);ax.set_xticks([63,80,100,125,160,200,250,300],labels=['63','80','100','125','160','200','250','300'])
 done(fig,'eq_trial.png')
print('FIGURES',len(list(F.glob('*.png'))),str(F))
