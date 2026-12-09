"""Compare two complete, silent REW noise sessions without starting audio."""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from studio_runner.report import esc, number, table
from studio_runner.workflow import save_json

import matplotlib.pyplot as plt
import numpy as np


def compare_noise(on_folder, off_folder, output):
    on_folder, off_folder, output = map(Path, (on_folder, off_folder, output))
    sessions = [json.loads((p / "session.json").read_text()) for p in (on_folder, off_folder)]
    stages = [s["stages"]["before"] for s in sessions]
    if not all(s["complete"] and s.get("noise") for s in stages):
        raise ValueError("两轮均须完成有效的底噪采集。")
    critical = ("/audio/samplerate", "/audio/java/input-device", "/audio/java/input-channel", "/audio/input-cal")
    differences = [key for key in critical if stages[0]["snapshot"].get(key) != stages[1]["snapshot"].get(key)]
    if differences:
        raise ValueError("前后软件输入设置不同，暂不生成可比结论：" + ", ".join(differences))
    a, b = [s["noise"] for s in stages]
    f, on, off = np.asarray(a["frequency_hz"]), np.asarray(a["dbfs"]), np.asarray(b["dbfs"])
    if f.shape != np.asarray(b["frequency_hz"]).shape or not np.allclose(f, b["frequency_hz"]):
        raise ValueError("倍频程频率轴不一致。")
    if not np.all(np.isfinite(on)) or not np.all(np.isfinite(off)):
        raise ValueError("频谱包含无效数值。")
    output.mkdir(parents=True, exist_ok=False)
    delta = on - off
    mask = (f >= 20) & (f <= 20000)
    energy = lambda values: float(10 * np.log10(np.sum(10 ** (values[mask] / 10))))
    result = {
        "comparison": "speakers_on_vs_off", "frequency_hz": f.tolist(),
        "on_dbfs": on.tolist(), "off_dbfs": off.tolist(), "on_minus_off_db": delta.tolist(),
        "sign_convention": "positive means the speakers-off measurement was lower",
        "software_input_settings_equal": True,
        "manual_conditions": "按仅音箱电源状态改变解释；话放增益、话筒位置和指向、门和空调状态未自动核实。",
        "on_source": str(on_folder.resolve()), "off_source": str(off_folder.resolve()),
        "on_duration_seconds": a["duration_seconds"], "off_duration_seconds": b["duration_seconds"],
        "summed_bands_centred_20_to_20000_hz": {
            "on_dbfs": energy(on), "off_dbfs": energy(off), "on_minus_off_db": energy(on) - energy(off)},
        "nc_verdict": None,
        "note": "单次开关机前后比较；频谱差不能单独证明噪声来源。未作绝对声压校准，不报告 NC 或房间 dBA。",
    }
    save_json(output / "comparison.json", result)
    sources = output / "sources"
    sources.mkdir()
    for label, source in (("on", on_folder), ("off", off_folder)):
        shutil.copy2(source / "session.json", sources / f"{label}_session.json")
        shutil.copy2(source / "before/noise.json", sources / f"{label}_noise.json")
    fig, (ax, difference_ax) = plt.subplots(2, 1, figsize=(10, 7), layout="constrained")
    ax.semilogx(f, on, "o-", color="#2563eb", label="Speakers ON (no playback)")
    ax.semilogx(f, off, "o-", color="#d97706", label="Speakers OFF")
    ax.axvspan(f[0] * .85, 20, color="#94a3b8", alpha=.18, label="Below 20 Hz")
    ax.axvline(20, color="#64748b", linestyle=":", linewidth=1)
    ax.set(ylabel="Octave-band level (dBFS)", title="60 s background noise · DM3 USB 9 · same software input settings")
    ticks = [4, 8, 16, 31.5, 63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
    labels = ["4", "8", "16", "31.5", "63", "125", "250", "500", "1k", "2k", "4k", "8k", "16k"]
    ax.set_xticks(ticks, labels)
    ax.legend(fontsize=8)
    difference_ax.semilogx(f[mask], delta[mask], "o-", color="#059669")
    difference_ax.axhline(0, color="#64748b", linewidth=1)
    difference_ax.set_xticks(ticks[3:], labels[3:])
    difference_ax.set(xlabel="Octave-band centre frequency (Hz, approximately)", ylabel="ON minus OFF (dB)",
                      title="Positive = lower noise with speakers switched off")
    for x, value in zip(f[mask], delta[mask]):
        difference_ax.annotate(f"{value:+.1f}", (x, value), xytext=(0, 8), textcoords="offset points",
                               ha="center", fontsize=8)
    difference_ax.margins(y=.25)
    for axis in (ax, difference_ax):
        axis.grid(True, alpha=.18)
    fig.savefig(output / "comparison.png", dpi=150)
    plt.close(fig)
    rows = [[f"{hz:.0f}", f"{x:.1f}", f"{y:.1f}", f"{d:+.1f}"] for hz, x, y, d in zip(f, on, off, delta)]
    title = "音箱开机／关机 · 60 秒底噪对比"
    html = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>body{{font:16px/1.65 system-ui,sans-serif;background:#f3f5f8;color:#172338;margin:0}}main{{max-width:1050px;margin:auto;padding:30px 22px}}section{{background:white;padding:22px;border-radius:12px;margin:20px 0}}img{{width:100%;height:auto}}table{{border-collapse:collapse;width:100%;font-size:14px}}td,th{{padding:10px;text-align:left;border-bottom:1px solid #ddd}}.scroll{{overflow:auto}}a{{color:#2563eb}}</style>
<main><h1>{title}</h1><p>上一轮：音箱开机、不播放 · 新一轮：音箱关闭；两轮各采集 60 秒。</p>
<section><h2>怎样读这张图</h2><p>上图是两轮平均倍频程频谱。下图按“开机 − 关机”计算：正数表示关机后该频段降低，负数表示关机后反而升高。数值是相对变化 dB，不是房间 dBA。</p><img src="comparison.png" alt="音箱开启和关闭的噪声频谱及差值"></section>
<section><h2>测量条件</h2><p>已核对两轮的采样率、输入设备、输入通道和 REW 输入校准设置一致。实际话放增益、话筒位置与指向、门和空调状态未自动读取；按其余条件保持一致进行比较。单次前后比较仍可能受到环境波动影响。</p><p>20 Hz 以下的灰色部分低于 <a href="https://www.akg.com/C414XLS.html">C414 XLS 标称频带</a>，应另行排查。尚未进行声压校准，不判断 NC 等级。</p></section>
<section><h2>逐频段数据</h2>{table(['中心频率约 Hz','音箱开 dBFS','音箱关 dBFS','开 − 关 dB'],rows)}<p>所选可听频段（中心频率 20 Hz–20 kHz）的倍频程能量合计变化：{energy(on)-energy(off):+.2f} dB。该合计容易受低频能量影响，应同时查看各频段。</p></section>
<section><h2>原始数据</h2><p><a href="comparison.json">完整比较 JSON</a> · <a href="sources/on_noise.json">开机原始频谱</a> · <a href="sources/off_noise.json">关机原始频谱</a> · <a href="sources/on_session.json">开机会话</a> · <a href="sources/off_session.json">关机会话</a></p></section></main></html>"""
    (output / "report.html").write_text(html, encoding="utf-8")
    print(output.resolve() / "report.html")
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--on", required=True)
    parser.add_argument("--off", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    compare_noise(args.on, args.off, args.output)
