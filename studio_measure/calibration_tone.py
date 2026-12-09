"""Bounded 1 kHz tone for provisional phone SPL alignment; never applies calibration."""
from __future__ import annotations

import argparse
import time
from pathlib import Path

from studio_runner.analysis import level_value
from studio_runner.rew import StudioREW, MeasurementError, decode_response
from studio_runner.workflow import load_config, now, save_json

import numpy as np


def wait_for_playing(c, timeout=5):
    deadline = time.monotonic() + timeout
    while not c._get('/generator/status').get('playing'):
        if time.monotonic() > deadline:
            raise MeasurementError('发生器未在规定时间内进入播放状态。')
        time.sleep(.1)


def stop_and_confirm(c, pending_start=False):
    """Repeat Stop through pending asynchronous startup, then verify an idle interval."""
    start = time.monotonic()
    idle_since = None
    while time.monotonic() - start < 8:
        c._post('/generator/command', {'command': 'Stop'})
        playing = c._get('/generator/status').get('playing')
        current = time.monotonic()
        if playing:
            idle_since = None
        elif idle_since is None:
            idle_since = current
        if (idle_since is not None and current - idle_since >= .5
                and (not pending_start or current - start >= 3)):
            return
        time.sleep(.15)
    raise MeasurementError('未能确认测试音停止；请在 REW 点 Stop。')


def play(level_dbfs, seconds, output):
    if not -80 <= level_dbfs <= -20 or not 5 <= seconds <= 30:
        raise ValueError("校准音仅接受 −80 至 −20 dBFS、5 至 30 秒。")
    folder = Path(output)
    folder.mkdir(parents=True, exist_ok=False)
    cfg = load_config('config.local.json')
    c = StudioREW(cfg['api_url'], timeout=4)
    snapshot = c.snapshot()
    if snapshot['/audio/java/input-device'].get('device') != 'Yamaha DM3' or snapshot['/audio/java/input-channel'].get('channel') != 9:
        raise MeasurementError('校准输入必须为 DM3 USB 9。')
    if snapshot['/audio/java/output-device'].get('device') != 'Yamaha DM3' or snapshot['/audio/java/output-channel'].get('channel') != 'L':
        raise MeasurementError('校准输出必须为已确认的 DM3 L。')
    mapping = snapshot['/audio/java/output-channel-mapping']['mapping']
    if not any(v['index'] == 1 and v['hardwareChannel'] == 1 for v in mapping):
        raise MeasurementError('L 尚未映射到已确认的 USB 输出 1。')
    if c._get('/generator/status').get('playing') or c._get('/rta/status').get('running'):
        raise MeasurementError('已有播放或采集正在运行。')
    old_rta = c._get('/rta/configuration')
    protection = c._get('/generator/protection')
    record = {'started': now(cfg), 'level_dbfs': level_dbfs, 'frequency_hz': 1000,
              'requested_seconds': seconds, 'snapshot': snapshot, 'level_samples': [], 'complete': False}
    save_json(folder/'tone.json', record)
    try:
        c._post('/generator/signal', {'signal': 'sine'})
        c._post('/generator/signals/sine/configuration', {'frequency': 1000., 'lockFrequencyToRTAFFT': False,
                  'addHarmonicDistortion': False, 'addDither': False, 'ditherBits': 24})
        c._post('/generator/level', {'value': level_dbfs, 'unit': 'dBFS'})
        c._post('/generator/protection', {**protection, 'clippingAbort': True})
        c._post('/rta/configuration', {**old_rta, 'mode': 'Spectrum', 'averaging': 'None',
                                     'stopAt': False, 'calcDistortionEnabled': False})
        c._post('/rta/command', {'command': 'Start'})
        deadline = time.monotonic() + 10
        while not c._get('/rta/status').get('running'):
            if time.monotonic() > deadline: raise MeasurementError('输入监视器未启动。')
            time.sleep(.2)
        if 'Play' not in c._get('/generator/commands'):
            raise MeasurementError('发生器未提供 Play 命令。')
        record['play_requested'] = True
        record['play_response'] = c._post('/generator/command', {'command': 'Play'})
        wait_for_playing(c)
        record['tone_on_time'] = now(cfg)
        start = time.monotonic()
        print(f'TONE ON: 1 kHz, {level_dbfs:g} dBFS, auto-stop after {seconds:g} s', flush=True)
        while time.monotonic() - start < seconds:
            if not c._get('/generator/status').get('playing'):
                raise MeasurementError('校准音提前停止，本轮不用于校准。')
            elapsed = time.monotonic() - start
            values = c._get('/rta/levels', unit='dBFS')
            if len(values) != 1: raise MeasurementError('需要单输入电平。')
            sample = {'elapsed_seconds': elapsed, **values[0]}
            record['level_samples'].append(sample)
            peak = level_value(sample.get('peakLevel'))
            if elapsed >= 2 and peak is not None and peak > -3:
                raise MeasurementError('输入电平过高，已停止。')
            time.sleep(min(1., max(.01, seconds-(time.monotonic()-start))))
        stop_and_confirm(c)
        record['complete'] = True
        raw = c._get('/rta/captured-data', unit='dBFS')
        save_json(folder/'last_spectrum.json', raw)
        f, m = decode_response(raw)
        around_tone = (f >= 950) & (f <= 1050)
        if np.any(around_tone):
            record['peak_near_1khz_hz'] = float(f[around_tone][np.argmax(m[around_tone])])
            record['peak_near_1khz_dbfs'] = float(np.max(m[around_tone]))
        stable = [level_value(v.get('rmsLevelAWeighted')) for v in record['level_samples'] if v['elapsed_seconds'] >= 4]
        stable = np.asarray([v for v in stable if v is not None])
        if len(stable) >= 3:
            record['stable_a_weighted_dbfs'] = float(10*np.log10(np.mean(10**(stable/10))))
            record['stable_a_weighted_range_db'] = float(np.ptp(stable))
    except BaseException as error:
        record['error'] = str(error) or type(error).__name__
        raise
    finally:
        try:
            stop_and_confirm(c, pending_start=record.get('play_requested', False)
                             and 'tone_on_time' not in record)
            record['generator_stop_confirmed'] = True
        finally:
            try:
                c._post('/rta/command', {'command': 'Stop'})
                c._post('/rta/configuration', old_rta)
                c._post('/generator/protection', protection)
            finally:
                record['finished'] = now(cfg)
                save_json(folder/'tone.json', record)
    print('TONE OFF', flush=True)
    print({k:v for k,v in record.items() if k not in ('snapshot','level_samples')}, flush=True)


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--level',type=float,default=-60)
    p.add_argument('--seconds',type=float,default=20)
    p.add_argument('--output',required=True)
    a=p.parse_args()
    play(a.level,a.seconds,a.output)
