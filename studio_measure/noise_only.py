"""Silent, single-input REW noise capture. Never enters the sweep/EQ workflow."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from studio_runner.analysis import level_value, noise_metrics
from studio_runner.report import esc, number, table
from studio_runner.rew import MeasurementError, StudioREW
from studio_runner.workflow import load_config, new_session, now, save_json

import matplotlib.pyplot as plt


def make_report(folder, session):
    stage = session["stages"]["before"]
    data, cfg = stage["noise"], session["config"]
    metrics = data["analysis"]
    assets = folder / "assets"
    assets.mkdir(exist_ok=True)
    fig, ax = plt.subplots(figsize=(9, 4), layout="constrained")
    ax.semilogx(data["frequency_hz"], data["dbfs"], "o-", color="#2563eb")
    ax.axvspan(data["frequency_hz"][0] * .85, 20, color="#94a3b8", alpha=.18,
               label="Below 20 Hz (outside microphone's specified band)")
    ax.axvline(20, color="#64748b", linewidth=1, linestyle=":")
    ax.set_xticks([4, 8, 16, 31.5, 63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000])
    ax.set_xticklabels(["4", "8", "16", "31.5", "63", "125", "250", "500", "1k", "2k", "4k", "8k", "16k"])
    ax.set(xlabel="Octave-band centre frequency (Hz)", ylabel="dBFS (SPL uncalibrated)",
           title=f"DM3 USB {cfg['hardware']['input_usb_channel']} · {data['duration_seconds']:g} s background noise")
    ax.grid(True, alpha=.2)
    ax.legend(fontsize=8)
    fig.savefig(assets / "noise.png", dpi=150)
    plt.close(fig)
    rows = [[f"{data['duration_seconds']:g} s", "Yamaha DM3",
             cfg["hardware"]["input_usb_channel"], number(metrics["rms_level"], " dBFS"),
             number(level_value(data["levels_dbfs"].get("rmsLevelInBand")), " dBFS"),
             number(metrics["peak_dbfs"], " dBFS"), metrics["nc_status"]]]
    report = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{data['duration_seconds']:g} 秒底噪实测</title>
<style>body{{font:16px/1.65 system-ui,sans-serif;background:#f3f5f8;color:#172338;margin:0}}
main{{max-width:1000px;margin:auto;padding:30px 22px}}section{{background:white;padding:22px;border-radius:12px;margin:20px 0}}
img{{width:100%;height:auto}}table{{border-collapse:collapse;width:100%;font-size:14px}}td,th{{padding:10px;text-align:left;border-bottom:1px solid #ddd}}
.scroll{{overflow:auto}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px}}a{{color:#2563eb}}</style>
<main><h1>背景噪声实测 · {data['duration_seconds']:g} 秒</h1><p>{esc(stage['started'])} · C414 XLS / DM3</p>
<section><h2>测量结果</h2>{table(['采集时长','设备','USB 输入','末次全带宽 RMS','末次带内 RMS（22.4 Hz–22.4 kHz）','末次 RTA 峰值','NC 解释范围'],rows)}
<p>频谱为本轮采集期间的功率平均。表中的 RMS 和峰值是末次 RTA 数据块的读数，不是整段的 LAeq 或 Lmax。</p>
<p>本轮未作绝对声压校准；结果包含话筒、话放和转换器的噪声，不能与手机 dBA 直接比较，也不判断 NC 是否达标。</p></section>
<section><h2>倍频程噪声频谱</h2><img src="assets/noise.png" alt="实测倍频程噪声，单位 dBFS">
<p>各点表示整个倍频程内的能量，低频较高不等同于存在同等幅度的窄带嗡声。</p></section>
<section><h2>20 Hz 以下的解释范围</h2><p>灰色区域低于 C414 XLS 标注的 20 Hz–20 kHz 工作频带（<a href="https://www.akg.com/C414XLS.html">AKG 官方规格</a>）。这一部分不能直接解释为可听噪声或房间声压；若明显高于其他频段，应进一步区分气流、机械振动和测量链的极低频漂移，来源尚未确认。</p></section>
<section><h2>现场条件与输入设置</h2><pre>{esc(json.dumps({'conditions':session.get('conditions'), 'hardware':cfg['hardware'], 'snapshot':stage['snapshot']},ensure_ascii=False,indent=2))}</pre></section>
<section><h2>原始数据</h2><p><a href="before/noise.json">频谱与原始 API JSON</a> · <a href="session.json">完整会话和设置</a></p>
<p>本轮没有播放测试音、测 IR 或生成音箱 EQ；保存的是频谱数据，不含环境声音 WAV。</p></section></main></html>"""
    (folder / "report.html").write_text(report, encoding="utf-8")


def capture_noise_only(output, config="config.local.json", input_channel=9, seconds=60,
                       settle_seconds=5, conditions="门、空调、设备状态由现场操作者确认；未自动读取",
                       render=True):
    if not 1 <= seconds <= 3600 or not 0 <= settle_seconds <= 60:
        raise ValueError("采集时长应为 1–3600 秒，准备时间应为 0–60 秒。")
    cfg = load_config(config)
    # This entry point deliberately uses relative levels until acoustic calibration is verified.
    if cfg["calibration"]["spl_verified"]:
        raise MeasurementError("此独立入口只用于未校准的 dBFS 初测；已校准采集请使用主工作流。")
    client = StudioREW(cfg["api_url"])
    snapshot = client.snapshot()
    device = snapshot["/audio/java/input-device"]
    channel = snapshot["/audio/java/input-channel"]
    if device.get("device") != "Yamaha DM3" or channel.get("channel") != input_channel:
        raise MeasurementError("当前输入与指定的 DM3 USB 通道不一致；未启动采集。")
    if client._get("/generator/status").get("playing") or client._get("/rta/status").get("running"):
        raise MeasurementError("已有 REW 播放或采集正在运行；未启动本轮采集。")
    cfg["hardware"]["input_usb_channel"] = input_channel
    cfg["hardware"]["gain_note"] = "上次用户报告话放增益 0 dB；本轮未从 DM3 读取实际增益，复测需现场核对并固定。"
    cfg["noise_seconds"] = seconds
    folder, session = new_session(output, cfg)
    session.update(measurement_scope="noise_only", conditions=conditions)
    stage = {"started": now(cfg), "complete": False, "snapshot": snapshot,
             "measurements": [], "noise": None, "errors": []}
    session["stages"]["before"] = stage
    save_json(folder / "session.json", session)
    try:
        print(f"{settle_seconds:g} 秒后开始；请保持安静，不移动话筒。", flush=True)
        time.sleep(settle_seconds)
        stage["capture_started"] = now(cfg)
        data = client.noise(seconds, False)
        data["analysis"] = noise_metrics(data, cfg["calibration"])
        stage["noise"] = data
        save_json(folder / "before/noise.json", data)
        stage.update(complete=True, finished=now(cfg))
        save_json(folder / "session.json", session)
        if render:
            make_report(folder, session)
        print("RESULT " + json.dumps(data["analysis"], ensure_ascii=False), flush=True)
        print(f"REPORT {folder / 'report.html'}" if render else f"DATA {folder}", flush=True)
        return folder
    except BaseException as error:
        stage["errors"].append(str(error) or type(error).__name__)
        save_json(folder / "session.json", session)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--config", default="config.local.json")
    parser.add_argument("--input-channel", type=int, default=9)
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--settle-seconds", type=float, default=5)
    parser.add_argument("--conditions", default="门、空调、设备状态未自动读取；需以现场状态为准")
    args = parser.parse_args()
    capture_noise_only(args.output, args.config, args.input_channel, args.seconds,
                       args.settle_seconds, args.conditions)
