"""Overlay independent noise sessions using one saved provisional phone reference."""
from __future__ import annotations

import argparse
import csv
import json
import shutil
from pathlib import Path

from phone_alignment import NC15, NC20, NC_FREQUENCIES, NC_SOURCE, estimate_session
from studio_runner.report import esc, table
from studio_runner.workflow import save_json

import matplotlib.pyplot as plt
import numpy as np


def overlay(paths, labels, output, reference_path):
    if len(paths) != len(labels) or len(paths) < 2:
        raise ValueError('会话与标签须一一对应，至少两轮。')
    reference = json.loads(Path(reference_path).read_text())
    records, sessions = [], []
    nominal = np.array([31.5,63,125,250,500,1000,2000,4000,8000,16000.])
    raw_frequency = None
    for i,(path,label) in enumerate(zip(paths,labels),1):
        path=Path(path);s=json.loads((path/'session.json').read_text());sessions.append(s)
        estimate=estimate_session(s,reference)
        noise=s['stages']['before']['noise']
        f=np.asarray(noise['frequency_hz']);m=np.asarray(noise['dbfs'])
        if raw_frequency is None: raw_frequency=f
        elif f.shape!=raw_frequency.shape or not np.allclose(f,raw_frequency):
            raise ValueError('原始频率轴不一致。')
        if not np.all(np.isfinite(m)):raise ValueError('存在无效频谱数值。')
        indices=[int(np.argmin(np.abs(np.log(f/v)))) for v in nominal]
        records.append({'id':f'R{i}','label':label,'source':str(path.resolve()),'estimate':estimate,
            'raw_dbfs':m.tolist(),'converted_nominal_frequency_hz':nominal.tolist(),
            'converted_source_frequency_hz':f[indices].tolist(),
            'estimated_spl_db':(m[indices]+reference['spl_minus_dbfs_offset_db']).tolist(),
            'repeat_series_id':s.get('repeat_series_id'),'capture_started':s['stages']['before'].get('capture_started'),
            'capture_finished':s['stages']['before'].get('finished'),
            'rew_input_cal':s['stages']['before']['snapshot']['/audio/input-cal']})
    groups={}
    for r in records:
        if r['repeat_series_id']:groups.setdefault(r['repeat_series_id'],[]).append(r)
    repeatability={}
    for name,group in groups.items():
        if len(group)<2:continue
        levels=np.array([r['estimate']['estimated_octave_spl_db'] for r in group])
        span=np.ptp(levels,axis=0);index=int(np.argmax(span))
        a=np.array([r['estimate']['estimated_a_weighted_level_dba'] for r in group])
        repeatability[name]={'rounds':[r['id'] for r in group], 'band_span_db':span.tolist(),
            'frequency_hz':NC_FREQUENCIES.tolist(),'maximum_band_span_db':float(span[index]),
            'maximum_band_span_frequency_hz':float(NC_FREQUENCIES[index]),
            'a_weighted_span_db':float(np.ptp(a)),
            'one_to_eight_khz_maximum_span_db':float(np.max(span[NC_FREQUENCIES>=1000])),
            'note':'仅对明确保持同一设备状态的组计算；这是短期重复性，未验证绝对精度。'}
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    sources=output/'sources';sources.mkdir()
    for r,s in zip(records,sessions):save_json(sources/f"{r['id']}_session.json",s)
    shutil.copy2(reference_path,output/'phone_reference.json')
    result={'reference':reference,'raw_frequency_hz':raw_frequency.tolist(),'rounds':records,
            'repeatability':repeatability,'all_formal_nc_verdicts':None,
            'method':'每轮均从原始 dBFS 加同一个手机偏移量一次；允许采集前后存入了同一参考的 REW 校准参数。',
            'limitation':'依赖话筒、指向、模拟与数字增益保持不变。不同音箱电源状态不合并为重复样本。'}
    save_json(output/'all_rounds.json',result)
    for filename,freq,key,unit in (('raw_dbfs.csv',raw_frequency,'raw_dbfs','dBFS'),
                                    ('estimated_spl.csv',nominal,'estimated_spl_db','estimated_dBSPL')):
        with (output/filename).open('w',newline='',encoding='utf-8-sig') as stream:
            writer=csv.writer(stream)
            writer.writerow(['centre_frequency_hz',*[f"{r['id']}_{unit}" for r in records]])
            writer.writerows(zip(freq,*[r[key] for r in records]))
    colours=['#2563eb','#d97706','#059669','#7c3aed'];markers=['o','o','^','s']
    short_labels=['R1: original ON','R2: speakers OFF','R3: speaker 1 ON','R4: speaker 1 ON']
    for converted,name in ((True,'four_rounds_estimated_spl.png'),(False,'four_rounds_raw_dbfs.png')):
        fig,ax=plt.subplots(figsize=(10,5),layout='constrained')
        for i,r in enumerate(records):
            values=r['estimated_spl_db'] if converted else r['raw_dbfs']
            f=nominal if converted else raw_frequency
            ax.semilogx(f,values,marker=markers[i%4],color=colours[i%4],
                        linestyle='--' if i==3 else '-',linewidth=1.6,
                        markersize=5,label=short_labels[i] if i<4 else r['id'])
        if converted:
            ax.semilogx(NC_FREQUENCIES,NC15,':',color='#64748b',label='NC15 (63 Hz–8 kHz)')
            ax.semilogx(NC_FREQUENCIES,NC20,':',color='#334155',label='NC20 (63 Hz–8 kHz)')
            ax.fill_between(NC_FREQUENCIES,NC15,NC20,color='#e2e8f0',alpha=.35)
            ax.set_xticks(nominal,['31.5','63','125','250','500','1k','2k','4k','8k','16k'])
        else:
            ax.axvspan(raw_frequency[0]*.85,20,color='#94a3b8',alpha=.18)
            ax.axvline(20,color='#64748b',linestyle=':',linewidth=1)
            ax.set_xticks([4,8,16,31.5,63,125,250,500,1000,2000,4000,8000,16000],
                          ['4','8','16','31.5','63','125','250','500','1k','2k','4k','8k','16k'])
        ax.set(xlabel='Octave-band centre frequency (Hz, approximately)',
               ylabel='Estimated dB SPL' if converted else 'dBFS',
               title='Four 60 s noise captures · same phone reference' if converted else 'Four 60 s noise captures · digital levels')
        ax.grid(True,alpha=.18);ax.legend(fontsize=8,ncol=2)
        fig.savefig(output/name,dpi=150);plt.close(fig)
    rows=[[r['id'],r['label'],f"{r['estimate']['duration_seconds']:g} s",
           f"{r['estimate']['estimated_a_weighted_level_dba']:.1f}",r['estimate']['nc']['label']] for r in records]
    repeat_text=[]
    for group in repeatability.values():
        repeat_text.append(f"<p>{esc(' / '.join(group['rounds']))}：A 计权粗估相差 {group['a_weighted_span_db']:.2f} dB；"
           f"63 Hz–8 kHz 各倍频程最大差 {group['maximum_band_span_db']:.2f} dB，位于 {group['maximum_band_span_frequency_hz']:g} Hz；"
           f"1–8 kHz 各频段最大差 {group['one_to_eight_khz_maximum_span_db']:.2f} dB。</p>")
    raw_links=' · '.join(f"<a href='sources/{r['id']}_session.json'>{r['id']} 原始会话</a>" for r in records)
    band_rows=[[f'{freq:g}',*[f"{r['estimate']['estimated_octave_spl_db'][i]:.1f}" for r in records]]
               for i,freq in enumerate(NC_FREQUENCIES)]
    html=f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>四轮底噪叠加与手机参考声压估算</title><style>body{{font:16px/1.65 system-ui,sans-serif;background:#f3f5f8;color:#172338;margin:0}}main{{max-width:1100px;margin:auto;padding:30px 22px}}section{{background:white;padding:22px;border-radius:12px;margin:20px 0}}img{{width:100%;height:auto}}table{{border-collapse:collapse;width:100%;font-size:14px}}td,th{{padding:10px;text-align:left;border-bottom:1px solid #ddd}}.scroll{{overflow:auto}}a{{color:#2563eb}}</style>
<main><h1>四轮底噪叠加与手机参考声压估算</h1><p>四轮均为 C414 XLS / DM3 USB 9 / 48 kHz，每轮 60 秒；统一采用 NIOSH SLM / iPhone 17 Pro 的 64.2 dBA、1 kHz 临时参考。</p>
<section><h2>各轮结果</h2>{table(['轮次','音箱状态','时长','A 计权声级粗估 dBA','NC 粗估'],rows)}<p>R1 的原始音箱开机数量未记录；R3、R4 明确仅 1 号音箱开机。重复性只比较后两轮。A 计权数值由平均倍频程能量近似合成，非标准宽带 LAeq 实测。</p></section>
<section><h2>统一换算后的四轮曲线</h2><img src="four_rounds_estimated_spl.png" alt="四轮估算声压曲线与 NC15、NC20 参考线"><p>展示 31.5 Hz–16 kHz 中心频段的估算声压；NC 限值比较采用传统 63 Hz–8 kHz 范围。四条曲线均从 dBFS 使用同一偏移量换算一次，后两轮没有重复叠加已存入 REW 的参考值。</p></section>
<section><h2>新增两轮的短期重复性</h2>{''.join(repeat_text)}<p>重复测量可检验当前条件下的一致程度，不能消除手机临时标定的系统误差。话筒位置、指向、话放增益和环境状态须保持一致；物理设置未自动读取。</p></section>
<section><h2>原始数字频谱</h2><img src="four_rounds_raw_dbfs.png" alt="四轮完整 dBFS 频谱"><p>20 Hz 以下灰区保留供排查，不作为本报告的声压或 NC 判定依据。</p></section>
<section><h2>NC 频段数据 · 估算 dB SPL</h2>{table(['Hz',*[r['id'] for r in records]],band_rows)}<p>NC15／20 之间使用线性插值；低于 NC15 时不继续外推。曲线依据：<a href="{NC_SOURCE}">NC 参考表</a>。所有绝对声级和 NC 均为手机参考下的估算，未给出达标验收结论。</p></section>
<section><h2>下载</h2><p><a href="estimated_spl.csv">换算声压 CSV</a> · <a href="raw_dbfs.csv">原始 dBFS CSV</a> · <a href="all_rounds.json">四轮数据与重复性 JSON</a> · <a href="phone_reference.json">手机参考</a></p><p>{raw_links}</p></section></main></html>"""
    (output/'report.html').write_text(html,encoding='utf-8')
    print(json.dumps({'repeatability':repeatability,'report':str((output/'report.html').resolve())},ensure_ascii=False),flush=True)
    return output


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sessions',nargs='+',required=True);p.add_argument('--labels',nargs='+',required=True)
    p.add_argument('--output',required=True);p.add_argument('--reference',required=True)
    a=p.parse_args();overlay(a.sessions,a.labels,a.output,a.reference)
