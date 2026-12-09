"""Provisional phone SPL alignment and retrospective estimates; never plays audio."""
from __future__ import annotations

import argparse
import copy
import json
import shutil
from pathlib import Path

from studio_runner.report import esc, table
from studio_runner.rew import StudioREW, MeasurementError
from studio_runner.workflow import load_config, now, save_json

import matplotlib.pyplot as plt
import numpy as np


NC_FREQUENCIES = np.array([63., 125, 250, 500, 1000, 2000, 4000, 8000])
NC15 = np.array([47., 36, 29, 22, 17, 14, 12, 11])
NC20 = np.array([51., 40, 33, 26, 22, 19, 17, 16])
NC_SOURCE = 'https://www.crystalinstruments.com/blog/2018/9/27/noise-criteria-nc-curves'


def stable_plateau(tone):
    samples = [v for v in tone['level_samples'] if v['elapsed_seconds'] >= 4]
    for start in range(len(samples)):
        window = []
        for item in samples[start:]:
            proposed = window + [item]
            x = np.array([v['rmsLevelAWeighted']['value'] for v in proposed])
            if not np.all(np.isfinite(x)) or np.ptp(x) > .3:
                break
            window = proposed
        if window and window[-1]['elapsed_seconds'] - window[0]['elapsed_seconds'] >= 5:
            x = np.array([v['rmsLevelAWeighted']['value'] for v in window])
            return {'start_seconds': window[0]['elapsed_seconds'], 'end_seconds': window[-1]['elapsed_seconds'],
                    'samples': len(window), 'spread_db': float(np.ptp(x)),
                    'a_weighted_dbfs': float(10*np.log10(np.mean(10**(x/10))))}
    raise ValueError('没有持续至少 5 秒、波动不超过 0.3 dB 的稳定段。')


def nc_target_estimate(levels):
    levels = np.asarray(levels, float)
    if levels.shape != NC15.shape or not np.all(np.isfinite(levels)):
        raise ValueError('需要 63 Hz–8 kHz 的八个有效倍频程声级。')
    margins = {'margin_below_nc15_db': (NC15-levels).tolist(),
               'margin_below_nc20_db': (NC20-levels).tolist()}
    if np.all(levels <= NC15):
        return {'label': '约 NC15 或更低（手机临时估算）', 'curve_upper_bound': 15,
                'meets_target_verified': None, **margins}
    if np.all(levels <= NC20):
        # Engineering interpolation between the published NC15 and NC20 curves.
        per_band = 15 + 5*(levels-NC15)/(NC20-NC15)
        i = int(np.argmax(per_band))
        return {'label': f'约 NC{int(np.ceil(per_band[i]))}（手机临时估算）',
                'interpolated_nc': float(per_band[i]), 'limiting_band_hz': float(NC_FREQUENCIES[i]),
                'meets_target_verified': None, **margins}
    return {'label': '高于 NC20 曲线（手机临时估算）', 'meets_target_verified': None, **margins}


def calibration_matches_reference(actual, reference):
    original = reference['tone_input_snapshot']['/audio/input-cal']
    if actual == original:
        return True
    # The phone offset can already be applied to REW; digital spectra still
    # receive the offset exactly once in our estimate. Other cal changes fail.
    applied = copy.deepcopy(original)
    applied['calDataAllInputs']['dBFSAt94dBSPL'] = reference['dBFSAt94dBSPL']
    return actual == applied


def estimate_session(session, reference):
    stage = session['stages']['before']
    if not stage['complete']:
        raise ValueError('底噪会话未完成。')
    for key in ('/audio/java/input-device', '/audio/java/input-channel', '/audio/samplerate'):
        if stage['snapshot'].get(key) != reference['tone_input_snapshot'].get(key):
            raise ValueError(f'底噪与参考音的软件输入设置不同：{key}')
    if not calibration_matches_reference(stage['snapshot'].get('/audio/input-cal'), reference):
        raise ValueError('输入校准发生了参考值之外的变化，不能套用手机参考。')
    data = stage['noise']
    f, dbfs = np.asarray(data['frequency_hz']), np.asarray(data['dbfs'])
    offset = reference['spl_minus_dbfs_offset_db']
    indices = [int(np.argmin(np.abs(np.log(f/v)))) for v in NC_FREQUENCIES]
    if any(abs(np.log2(f[i]/v)) > .06 for i,v in zip(indices,NC_FREQUENCIES)):
        raise ValueError('倍频程频率轴未覆盖 NC 所需频带。')
    spl = dbfs[indices] + offset
    # A-weighted energy synthesis from the valid 31.5 Hz–16 kHz octave bands.
    centres = np.array([31.5,63,125,250,500,1000,2000,4000,8000,16000.])
    index = [int(np.argmin(np.abs(np.log(f/v)))) for v in centres]
    ra = 12194.**2*centres**4 / ((centres**2+20.6**2)
         *np.sqrt((centres**2+107.7**2)*(centres**2+737.9**2))*(centres**2+12194.**2))
    a_weight = 20*np.log10(ra)+2
    a_estimate = float(10*np.log10(np.sum(10**((dbfs[index]+offset+a_weight)/10))))
    return {'frequency_hz': NC_FREQUENCIES.tolist(), 'estimated_octave_spl_db': spl.tolist(),
            'estimated_a_weighted_level_dba': a_estimate,
            'a_level_method': '由整段平均倍频程能量合成的 A 计权近似值；非标准宽带 LAeq 实测',
            'nc': nc_target_estimate(spl), 'duration_seconds': data['duration_seconds'],
            'source_created': session['created'], 'speaker_state': session.get('speaker_power_state'),
            'assumption': '话筒、指向、模拟和数字增益从两轮底噪到参考音保持不变；物理设置未自动读取。'}


def run(tone_folder, phone_dba, on_folder, off_folder, output, apply=False):
    tone_folder, on_folder, off_folder, output = map(Path, (tone_folder,on_folder,off_folder,output))
    if not 50 <= phone_dba <= 85:
        raise ValueError('手机参考读数需在 50–85 dBA 范围，并明显高于背景声。')
    tone = json.loads((tone_folder/'tone.json').read_text())
    if not tone['complete'] or not tone.get('generator_stop_confirmed') or abs(tone.get('peak_near_1khz_hz',0)-1000)>2:
        raise ValueError('参考音未完整采集、未确认停止或未测到 1 kHz。')
    plateau = stable_plateau(tone)
    offset = phone_dba - plateau['a_weighted_dbfs']
    reference = {'kind':'phone_provisional', 'phone':'iPhone 17 Pro', 'app':'NIOSH SLM',
        'phone_reference_dba':phone_dba, 'reference_frequency_hz':1000, 'stable_plateau':plateau,
        'spl_minus_dbfs_offset_db':offset, 'dBFSAt94dBSPL':94-offset,
        'tone_source':str(tone_folder.resolve()), 'tone_input_snapshot':tone['snapshot'],
        'absolute_accuracy_verified':False, 'noise_floor_verified':False,
        'uncertainty':'手机绝对误差、话筒频响、两支麦克风位置差和测量链自噪未量化。'}
    sessions = [json.loads((p/'session.json').read_text()) for p in (on_folder,off_folder)]
    estimates = dict(zip(('speakers_on','speakers_off'),[estimate_session(s,reference) for s in sessions]))
    output.mkdir(parents=True,exist_ok=False)
    save_json(output/'phone_reference.json',reference)
    save_json(output/'estimates.json',estimates)
    if apply:
        cfg = load_config('config.local.json');c=StudioREW(cfg['api_url'])
        if c._get('/generator/status').get('playing') or c._get('/rta/status').get('running'):
            raise MeasurementError('仍有播放或采集，未写入参考值。')
        for key in ('/audio/java/input-device','/audio/java/input-channel','/audio/samplerate','/audio/input-cal'):
            if c._get(key) != reference['tone_input_snapshot'][key]:
                raise MeasurementError(f'参考音后输入设置已变：{key}')
        old=c._get('/audio/input-cal');updated=copy.deepcopy(old)
        if old['separateCalFileForEachInput']:
            raise MeasurementError('当前为逐通道校准模式，需要单独确认通道键；未更改。')
        updated['calDataAllInputs']['dBFSAt94dBSPL']=reference['dBFSAt94dBSPL']
        save_json(output/'rew_input_cal_before.json',old)
        save_json(output/'config_before.json',cfg)
        try:
            c.put('/audio/input-cal',updated)
            actual=c._get('/audio/input-cal')
            if abs(actual['calDataAllInputs']['dBFSAt94dBSPL']-reference['dBFSAt94dBSPL'])>.001:
                raise MeasurementError('写入后的灵敏度不一致。')
        except BaseException:
            c.put('/audio/input-cal',old)
            raise
        save_json(output/'rew_input_cal_after.json',actual)
        cfg['calibration']['phone_reference_estimate']={
            'status':'provisional', 'applied_to_rew':True,'valid_usb_input':9,'sample_rate_hz':48000,
            'offset_db':offset,'reference_dba':phone_dba,'record':str((output/'phone_reference.json').resolve()),
            'note':'仅在话筒、指向和增益不变时有效；不等于已核实绝对声压或 NC 达标。'}
        # Keep all formal verification flags false.
        save_json(Path('config.local.json'),cfg)
    sources=output/'sources';sources.mkdir()
    for label,p in (('on',on_folder),('off',off_folder)):
        shutil.copy2(p/'session.json',sources/f'{label}_session.json')
    fig,ax=plt.subplots(figsize=(9,4.5),layout='constrained')
    for key,label,colour in (('speakers_on','Speakers ON · phone estimate','#2563eb'),
                             ('speakers_off','Speakers OFF · phone estimate','#d97706')):
        ax.semilogx(NC_FREQUENCIES,estimates[key]['estimated_octave_spl_db'],'o-',label=label,color=colour)
    ax.semilogx(NC_FREQUENCIES,NC15,'--',color='#64748b',label='NC15 reference curve')
    ax.semilogx(NC_FREQUENCIES,NC20,'--',color='#334155',label='NC20 reference curve')
    ax.fill_between(NC_FREQUENCIES,NC15,NC20,color='#e2e8f0',alpha=.5)
    ax.set_xticks(NC_FREQUENCIES,['63','125','250','500','1k','2k','4k','8k'])
    ax.set(xlabel='Octave-band centre frequency (Hz)',ylabel='Estimated dB SPL',
           title='Phone-referenced estimate · C414 XLS / DM3 USB 9')
    ax.grid(True,alpha=.18);ax.legend(fontsize=8)
    fig.savefig(output/'nc_estimate.png',dpi=150);plt.close(fig)
    rows=[[label,f"{estimates[key]['estimated_a_weighted_level_dba']:.1f}",estimates[key]['nc']['label']]
          for key,label in (('speakers_on','音箱开机、不播放'),('speakers_off','音箱关机'))]
    band_rows=[[f'{f:g}',f'{a:.1f}',f'{b:.1f}',f'{x:g}',f'{y:g}'] for f,a,b,x,y in zip(NC_FREQUENCIES,
        estimates['speakers_on']['estimated_octave_spl_db'],estimates['speakers_off']['estimated_octave_spl_db'],NC15,NC20)]
    report=f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>手机临时标定 · 声压与 NC 估算</title><style>body{{font:16px/1.65 system-ui,sans-serif;background:#f3f5f8;color:#172338;margin:0}}main{{max-width:1050px;margin:auto;padding:30px 22px}}section{{background:white;padding:22px;border-radius:12px;margin:20px 0}}img{{width:100%;height:auto}}table{{border-collapse:collapse;width:100%;font-size:14px}}td,th{{padding:10px;text-align:left;border-bottom:1px solid #ddd}}.scroll{{overflow:auto}}a{{color:#2563eb}}</style>
<main><h1>手机临时标定 · 声压与 NC 估算</h1><p>iPhone 17 Pro / NIOSH SLM → C414 XLS / DM3 USB 9。以下均为估算，不是 NC 验收结论。</p>
<section><h2>结果</h2>{table(['设备状态','A 计权声级近似 dBA','NC 曲线位置估算'],rows)}<p>A 计权数值由原有 60 秒平均倍频程频谱合成，非标准宽带 LAeq 实测。NC15–20 之间采用参考曲线线性插值；低于 NC15 时不继续外推。</p><img src="nc_estimate.png" alt="手机参考下的估算噪声频谱与 NC15、NC20 曲线"></section>
<section><h2>参考如何取得</h2><p>1 kHz 稳定音，手机实时 A 计权读数 {phone_dba:.1f} dBA；REW 取第 {plateau['start_seconds']:.1f}–{plateau['end_seconds']:.1f} 秒连续稳定段，段内波动 {plateau['spread_db']:.3f} dB，A 计权数字电平 {plateau['a_weighted_dbfs']:.3f} dBFS。其余时段的波动未用于对齐。</p><p>换算偏移：{offset:.3f} dB；94 dB SPL 对应 {94-offset:.3f} dBFS。原始输入校准已备份；正式声压、话筒频响与设备自噪核实标记仍为 false。</p></section>
<section><h2>解释范围</h2><p>以两轮底噪与参考音之间的输入链、话筒指向和增益不变为前提。软件输入设置已比对，物理设置未自动读取。手机绝对误差、位置差、C414 频响与测量链噪声尚未量化，可能改变 NC15／20 分界判断。20 Hz 以下单独排查，不用于本表传统 63 Hz–8 kHz NC 曲线比较。</p></section>
<section><h2>倍频程声压估算</h2>{table(['中心频率 Hz','音箱开 估算 dB SPL','音箱关 估算 dB SPL','NC15 限值','NC20 限值'],band_rows)}<p>曲线依据：<a href="{NC_SOURCE}">Crystal Instruments NC 曲线表</a>。SPL 对齐依据：<a href="https://www.roomeqwizard.com/help/help_en-GB/html/inputcal.html">REW 输入校准说明</a>。</p></section>
<section><h2>记录</h2><p><a href="phone_reference.json">手机参考与稳定段</a> · <a href="estimates.json">完整估算 JSON</a> · <a href="sources/on_session.json">开机原始会话</a> · <a href="sources/off_session.json">关机原始会话</a></p></section></main></html>"""
    (output/'report.html').write_text(report,encoding='utf-8')
    print(json.dumps({k:{'estimated_dba':v['estimated_a_weighted_level_dba'],'nc':v['nc']['label']} for k,v in estimates.items()},ensure_ascii=False),flush=True)
    print(output.resolve()/'report.html',flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tone',required=True);p.add_argument('--phone-dba',required=True,type=float)
    p.add_argument('--on',required=True);p.add_argument('--off',required=True);p.add_argument('--output',required=True)
    p.add_argument('--apply',action='store_true')
    a=p.parse_args();run(a.tone,a.phone_dba,a.on,a.off,a.output,a.apply)
