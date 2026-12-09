"""Analyse the real six-position RIR survey; never starts playback or edits REW."""
from __future__ import annotations
import argparse,csv,json,hashlib,shutil
from pathlib import Path
import numpy as np
from scipy import signal,ndimage
from studio_runner.analysis import ir_metrics,eq_suggestion,filter_response
from studio_runner.workflow import save_json

ROOT=Path(__file__).resolve().parent
RUN=ROOT/'runs/rir_survey_20261207_01'
OUT=ROOT.parent/'output/studio_rir_six_positions_2026-12-07'
FREQ_BANDS=[(20,30),(30,60),(60,300),(300,1000),(1000,10000)]

def power_mean(x,axis=0):return 10*np.log10(np.mean(10**(np.asarray(x)/10),axis=axis))
def smooth_db(x,ppo=96,width=1/12):
 return 10*np.log10(ndimage.gaussian_filter1d(10**(np.asarray(x)/10),ppo*width/2.35482,axis=-1))
def band_curve(ir,fs,centre):
 # Same forward filtering and tail integration used by studio_runner.analysis.ir_metrics.
 tail=ir[int(np.argmax(abs(ir))):]
 y=signal.sosfilt(signal.butter(4,[centre/np.sqrt(2),centre*np.sqrt(2)],fs=fs,btype='bandpass',output='sos'),tail)
 en=np.cumsum((y*y)[::-1])[::-1]
 return np.arange(len(y))/fs,10*np.log10(np.maximum(en/en[0],1e-15))
def early_envelope(ir,fs):
 z=signal.sosfiltfilt(signal.butter(4,[100,10000],fs=fs,btype='bandpass',output='sos'),ir)
 peak=int(np.argmax(abs(ir)));env=np.abs(signal.hilbert(z));norm=max(env[max(0,peak-48):peak+int(.003*fs)])
 sm=ndimage.uniform_filter1d(env**2,max(1,int(.00015*fs)))
 db=10*np.log10(np.maximum(sm/(norm*norm),1e-15))
 # Re-reference smoothed envelope, including a narrow interval around the main peak.
 db-=np.max(db[max(0,peak-48):peak+int(.003*fs)])
 return (np.arange(len(ir))-peak)/fs,db,z

def build():
 OUT.mkdir(parents=True,exist_ok=True);(OUT/'raw').mkdir(exist_ok=True)
 records=[];pairs=[];curves={};grid=None
 for s in ['S1','S2']:
  for n in range(1,7):
   pt=f'P{n}';folder=RUN/('repeat_check_7' if (s,pt)==('S1','P1') else f'{s}_{pt}');files=sorted(folder.glob('repeat_*.npz'),key=lambda x:int(x.stem.split('_')[-1]))
   if len(files)<2:
    folder=OUT/'raw'/f'{s}_{pt}';files=sorted(folder.glob('repeat_*.npz'),key=lambda x:int(x.stem.split('_')[-1]))
   if len(files)<2:raise ValueError(f'Missing repeats: {s} {pt}')
   rows=[];arrays=[];dst=OUT/'raw'/f'{s}_{pt}';dst.mkdir(exist_ok=True)
   for i,path in enumerate(files,1):
    z=np.load(path);f=z['frequency_hz'];mag=z['magnitude_db'];ir=z['ir'];fs=float(z['sample_rate']);meta=json.loads((folder/f'repeat_{i}_metadata.json').read_text());m=meta['measurement']
    if grid is None:grid=f.copy()
    if not np.allclose(f,grid):raise ValueError('Frequency grids differ; explicit resampling required')
    if fs!=48000 or not np.isfinite(ir).all() or np.max(abs(ir))<=0:raise ValueError('Invalid IR')
    im,_=ir_metrics(ir,fs,float(z['start_time']));ref=float(np.median(mag[(f>=300)&(f<=1000)]));primary=i>len(files)-2
    raw_name=f'{s}_{pt}/repeat_{i}.npz'
    for suffix in ['.npz','_fr.csv','_ir.wav','_metadata.json']:
     source=folder/f'repeat_{i}{suffix}'
     if source.exists() and source.resolve()!=(dst/source.name).resolve():shutil.copy2(source,dst/source.name)
    row={'source':s,'point':pt,'repeat_in_group':i,'uuid':m['uuid'],'date_local':m['date'],'primary_latest_two':primary,'snr_db':m.get('signalToNoisedB'),'reference_300_1000_hz_provisional_spl_db':ref,'ir_samples':len(ir),'sample_rate_hz':fs,'ir_start_time_seconds':float(z['start_time']),'raw_npz':'raw/'+raw_name,'npz_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'measurement_metadata':m,'ir_metrics':im}
    records.append(row);rows.append(row);arrays.append({'frequency_hz':f,'magnitude_db':mag,'ir':ir,'fs':fs,'start_time':float(z['start_time'])})
   primary=arrays[-2:];fr=power_mean([a['magnitude_db'] for a in primary]);ref=float(np.median(fr[(f>=300)&(f<=1000)]));shape=fr-ref;sm=smooth_db(shape)
   a_ref=np.array([r['reference_300_1000_hz_provisional_spl_db'] for r in rows[-2:]]);rep_shape=np.array([a['magnitude_db'] for a in primary])-a_ref[:,None];diff=np.abs(rep_shape[1]-rep_shape[0]);aligned=[];etc_info=[]
   for a in primary:
    tt,env,z=early_envelope(a['ir'],a['fs']);j=int(np.argmax(abs(a['ir'])));aligned.append(z[j:j+int(.05*a['fs'])]);mask=(tt>=.005)&(tt<=.05);idx=np.flatnonzero(mask)[int(np.argmax(env[mask]))];etc_info.append({'postpeak_envelope_max_5_50ms_db':float(env[idx]),'postpeak_envelope_max_delay_ms':float(tt[idx]*1000)})
   spread={f'{lo}-{hi}':{'median_db':float(np.median(diff[(f>=lo)&(f<hi)])),'p95_db':float(np.percentile(diff[(f>=lo)&(f<hi)],95)),'max_db':float(max(diff[(f>=lo)&(f<hi)]))} for lo,hi in FREQ_BANDS}
   band_times={}
   for centre in [500,1000,2000,4000]:
    band_times[str(centre)]={}
    for label in ['edt','t20']:
     fits=[next(b for b in r['ir_metrics']['bands'] if b['centre_hz']==centre) for r in rows[-2:]];values=[b[label+'_seconds'] for b in fits];accepted=all(v is not None for v in values) and abs(values[0]-values[1])/np.mean(values)<=.2
     band_times[str(centre)][label]={'seconds':float(np.mean(values)) if accepted else None,'repeat_values_seconds':values,'r_squared':[b[label+'_r_squared'] for b in fits],'acceptance':'both individual fits accepted, repeat relative difference <=20%' if accepted else 'not accepted; see individual fit values/quality'}
   mask=(f>=60)&(f<=300);inds=np.flatnonzero(mask);imax=inds[np.argmax(sm[mask])];imin=inds[np.argmin(sm[mask])]
   q={'source':s,'point':pt,'capture_count':len(files),'primary_repeats':[len(files)-1,len(files)],'primary_uuids':[r['uuid'] for r in rows[-2:]],'date_first':rows[0]['date_local'],'date_last':rows[-1]['date_local'],'reference_provisional_spl_db':ref,'reference_repeat_span_db':float(np.ptp(a_ref)),'primary_snr_db':[r['snr_db'] for r in rows[-2:]],'early_ir_correlation':float(np.corrcoef(aligned)[0,1]),'repeat_shape_difference':spread,'relative_lf_peak':{'frequency_hz':float(f[imax]),'level_db':float(sm[imax])},'relative_lf_dip':{'frequency_hz':float(f[imin]),'level_db':float(sm[imin])},'lf_p95_p05_span_db':float(np.percentile(sm[mask],95)-np.percentile(sm[mask],5)),'postpeak_envelope':etc_info,'band_decay':band_times,'review_flag':s=='S1' and pt=='P5','review_note':'User deferred recheck after higher mid/high-frequency variation' if s=='S1' and pt=='P5' else ''}
   pairs.append(q);curves[(s,pt)]={'f':f,'response':fr,'shape':shape,'shape_smooth':sm,'all':arrays,'records':rows,'primary':primary}
 spatial={};eqs={};eqcfg=json.loads((ROOT/'config.rir_survey.json').read_text())['eq']
 for s in ['S1','S2']:
  cs=[curves[(s,f'P{n}')] for n in range(1,7)];shapes=np.array([a['shape_smooth'] for a in cs]);spread=np.ptp(shapes,axis=0);mean=power_mean(shapes);peaks,_=signal.find_peaks(mean,distance=12);peak_idx=sorted([i for i in peaks if 60<=grid[i]<=300],key=lambda i:mean[i],reverse=True)[:4]
  spatial[s]={'spread_60_300_median_db':float(np.median(spread[(grid>=60)&(grid<=300)])),'spread_60_300_p95_db':float(np.percentile(spread[(grid>=60)&(grid<=300)],95)),'mean_shape_peak_candidates':[{'frequency_hz':float(grid[i]),'mean_db':float(mean[i]),'minimum_across_points_db':float(min(shapes[:,i]))} for i in peak_idx]}
  eqrecords=[{'source':s,'point':f'P{n}','frequency_hz':a['frequency_hz'],'magnitude_db':a['magnitude_db']} for n in range(1,7) for a in curves[(s,f'P{n}')]['primary']]
  proposal=eq_suggestion(eqrecords,eqcfg);eqs[s]={'automatic_relative_target_screen':proposal,'status':'exploratory prediction only; no hardware change, not final listening-position EQ'}
  if proposal['filters']:
   first=proposal['filters'][0];candidate=[{'type':'PK','frequency_hz':first['frequency_hz'],'gain_db':-2.0,'q':3.0}];resp=filter_response(candidate,grid,48000);ix=(grid>=60)&(grid<=300);perf=[]
   for n,c in enumerate(cs,1):
    b=float(np.sqrt(np.mean(c['shape'][ix]**2)));a=float(np.sqrt(np.mean((c['shape'][ix]+resp[ix])**2)));perf.append({'point':f'P{n}','before_relative_rmse_db':b,'predicted_relative_rmse_db':a,'change_db':a-b})
   without=eq_suggestion([r for r in eqrecords if r['point']!='P5'],eqcfg);allrep=eq_suggestion([{'source':s,'point':f'P{n}','frequency_hz':curves[(s,f'P{n}')]['f'],'magnitude_db':power_mean([a['magnitude_db'] for a in curves[(s,f'P{n}')]['all']])} for n in range(1,7)],eqcfg)
   eqs[s].update({'limited_trial_candidate':candidate,'per_point_prediction':perf,'max_point_rmse_worsening_db':max(x['change_db'] for x in perf),'sensitivity_excluding_P5_filters':without['filters'],'sensitivity_all_repeats_filters':allrep['filters']})
 summary={'date':'2026-12-07','timezone':'America/Los_Angeles','record_count':len(records),'primary_record_count':sum(r['primary_latest_two'] for r in records),'additional_record_count':sum(not r['primary_latest_two'] for r in records),'pair_count':len(pairs),'selection_policy':'Uniform latest two chronological records per source/receiver group for primary analysis; 10 additional records retained. Latest two are a reproducible provisional convention, not user-confirmed intended pair for groups with >2 records. Equal weight per receiver; never average IRs across positions.','room':json.loads((ROOT/'config.rir_survey.json').read_text())['room_dimensions'],'coordinate_plan':json.loads((ROOT/'field_notes/rir_survey_plan_2026-12-07.json').read_text()),'actual_microphone_orientation_policy':'Fixed front-wall facing, yaw 0 degrees; this supersedes original face-source planning text. Actual microphone pattern intended omni, not remotely verified.','records':records,'pairs':pairs,'spatial_summary':spatial,'eq_screen':eqs,'quality_note':'No independent calibrated SPL, no mic FR calibration, no input waveform clipping audit, no timing reference; no NC or ISO compliance rating. S1P5 recheck was deferred by user.'}
 save_json(OUT/'analysis_data.json',summary)
 fields=['source','point','repeat_in_group','uuid','date_local','primary_latest_two','snr_db','reference_300_1000_hz_provisional_spl_db','raw_npz','npz_sha256']
 with open(OUT/'measurement_register.csv','w',newline='') as h:
  w=csv.DictWriter(h,fields,extrasaction='ignore');w.writeheader();w.writerows(records)
 with open(OUT/'pair_summary.csv','w',newline='') as h:
  fields=['source','point','capture_count','reference_provisional_spl_db','reference_repeat_span_db','early_ir_correlation','lf_p95_p05_span_db','review_flag']
  w=csv.DictWriter(h,fields,extrasaction='ignore');w.writeheader();w.writerows(pairs)
 shutil.copy2(ROOT/'config.rir_survey.json',OUT/'config_planned_not_actual.json')
 if (RUN/'survey_progress.json').exists():shutil.copy2(RUN/'survey_progress.json',OUT/'survey_progress.json')
 np.savez_compressed(OUT/'analysis_curves.npz',frequency_hz=grid,**{f'{s}_{p}_relative_db':c['shape'] for (s,p),c in curves.items()})
 print('COUNTS',len(records),len(pairs),sum(r['primary_latest_two'] for r in records));print('SPATIAL',json.dumps(spatial))
 for s,e in eqs.items():print('EQ',s,json.dumps({k:v for k,v in e.items() if k!='automatic_relative_target_screen'}),e['automatic_relative_target_screen']['filters'])
 print('T20')
 for q in pairs:print(q['source'],q['point'],{k:round(v['t20']['seconds'],3) if v['t20']['seconds'] else None for k,v in q['band_decay'].items()},'LFspan',round(q['lf_p95_p05_span_db'],1),'corr',round(q['early_ir_correlation'],4))
 return summary,curves
if __name__=='__main__':build()
