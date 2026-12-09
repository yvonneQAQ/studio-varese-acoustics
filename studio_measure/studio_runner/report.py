from __future__ import annotations

import html
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .analysis import ir_metrics


def esc(value):
    return html.escape(str(value))


def number(value, unit="", digits=2):
    return "—" if value is None else f"{value:.{digits}f}{unit}"


def table(headers, rows):
    return "<div class='scroll'><table><thead><tr>" + "".join(f"<th>{esc(h)}</th>" for h in headers) + \
        "</tr></thead><tbody>" + "".join("<tr>" + "".join(f"<td>{esc(c)}</td>" for c in row) + "</tr>" for row in rows) + "</tbody></table></div>"


def render_report(path, session):
    path = Path(path)
    assets = path / "assets"
    assets.mkdir(exist_ok=True)
    cfg, stages = session["config"], session["stages"]
    demo_prefix = "DEMO · synthetic data · " if session["demo"] else ""
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.grid": True, "grid.alpha": .16, "figure.facecolor": "white"})
    colours = {"before": "#2563eb", "after": "#d97706"}
    images = []
    # Noise is a separate, silent acquisition, never the response to the sweep.
    if any(s.get("noise") for s in stages.values()):
        fig, ax = plt.subplots(figsize=(9, 3.7), layout="constrained")
        for name, stage in stages.items():
            data = stage.get("noise")
            if not data:
                continue
            values = data["spl_db"] if data.get("spl_db") is not None else data["dbfs"]
            ax.semilogx(data["frequency_hz"], values, "o-", color=colours[name], label=name)
        ax.set(xlabel="Octave-band centre frequency (Hz)",
               ylabel="dB SPL" if cfg["calibration"]["spl_verified"] else "dBFS (uncalibrated acoustic level)",
               title=demo_prefix + "Background noise · octave bands")
        ax.legend()
        fig.savefig(assets / "noise.png", dpi=150)
        plt.close(fig)
        images.append(("noise.png", "背景噪声：固定测点，前后条件需一致"))
    if session.get("eq"):
        names = list(session["eq"])
        fig, axes = plt.subplots(len(names), 1, figsize=(9, 3.5 * len(names)), squeeze=False, layout="constrained")
        for ax, name in zip(axes.flat, names):
            item = session["eq"][name]
            if item.get("blocked"):
                ax.text(.05, .5, "EQ BLOCKED: repeatability / incomplete data", transform=ax.transAxes)
                continue
            f = item["frequency_hz"]
            ax.semilogx(f, item["measured_relative_db"], color=colours["before"], label="Before (synthetic)" if session["demo"] else "Before (measured)")
            ax.semilogx(f, item["predicted_relative_db"], "--", color="#059669", label="EQ prediction (not a retest)")
            ax.semilogx(f, item["target_relative_db"], color="#64748b", linewidth=1, label="User target")
            actual = session.get("comparison", {}).get("speakers", {}).get(name)
            if actual:
                ax.semilogx(actual["frequency_hz"], actual["measured_relative_db"], color=colours["after"], label="After (synthetic)" if session["demo"] else "After (measured)")
            ax.axvspan(cfg["eq"]["min_hz"], cfg["eq"]["max_hz"], color="#e2e8f0", alpha=.3)
            ax.set(xlim=(cfg["sweep"]["start_hz"], cfg["sweep"]["end_hz"]), ylim=(-16, 16),
                   xlabel="Frequency (Hz)", ylabel="Relative level (dB)", title=demo_prefix + f"{name} · reference-band normalised")
            ax.legend(fontsize=8, loc="upper right")
        fig.savefig(assets / "frequency_response.png", dpi=150)
        plt.close(fig)
        images.append(("frequency_response.png", "频响：实测、EQ 预测及实际复测分别标注；灰区为 EQ 处理范围"))
    records = [(name, stage["measurements"][0]) for name, stage in stages.items() if stage.get("measurements")]
    if records:
        fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), layout="constrained")
        for name, record in records:
            with np.load(path / record["npz"]) as data:
                x, fs = data["ir"], float(data["sample_rate"])
            metrics, edc = ir_metrics(x, fs)
            peak = metrics["peak_index"]
            time_ms = (np.arange(len(x)) - peak) / fs * 1000
            subset = (time_ms >= -2) & (time_ms <= 80)
            axes[0].plot(time_ms[subset], x[subset] / np.max(np.abs(x)), color=colours[name], label=f"{name} {record['point']} {record['speaker']}")
            axes[1].plot(np.arange(len(edc)) / fs * 1000, edc, color=colours[name], label=name)
        axes[0].set(xlabel="Time from largest IR peak (ms)", ylabel="Normalised linear amplitude", title=demo_prefix + "IR · first stored position / speaker")
        axes[1].set(xlabel="Time from largest IR peak (ms)", ylabel="Integrated energy decay (dB)", xlim=(0, 700), ylim=(-65, 1), title=demo_prefix + "Broadband decay")
        for ax in axes:
            ax.legend(fontsize=8)
        fig.savefig(assets / "impulse_decay.png", dpi=150)
        plt.close(fig)
        images.append(("impulse_decay.png", "IR 与宽带衰减：相对最大峰定位；每条原始 IR 可在下表下载"))
    noise_rows, decay_rows, download_rows = [], [], []
    for name, stage in stages.items():
        noise = stage.get("noise")
        if noise:
            metrics = noise.get("analysis", {})
            verdict = "待核实" if metrics.get("meets_target") is None else "满足所设 NC≤20" if metrics["meets_target"] else "超过所设 NC20"
            noise_rows.append([name, number(metrics.get("rms_level"), " " + noise["unit"]),
                               number(metrics.get("nc_estimate"), digits=0), verdict, metrics.get("nc_status", "未分析")])
        for record in stage.get("measurements", []):
            label = f"{name} / {record['point']} / {record['speaker']} / {record['repeat']}"
            for band in record["ir_metrics"]["bands"]:
                decay_rows.append([label, band["centre_hz"], number(band["edt_seconds"], " s"), number(band["t20_seconds"], " s"),
                                   number(band.get("t20_r_squared"), digits=3)])
            download_rows.append(f"<tr><td>{esc(label)}</td><td><a href='{esc(record['ir_wav'])}'>IR WAV</a> · "
                                 f"<a href='{esc(record['fr_csv'])}'>FR CSV</a> · <a href='{esc(record['npz'])}'>完整数组 NPZ</a></td>"
                                 f"<td>{esc(record.get('uuid', ''))}</td></tr>")
    eq_sections = []
    for name, item in session.get("eq", {}).items():
        if item.get("blocked"):
            eq_sections.append(f"<h3>{esc(name)}：暂停 EQ 建议</h3><p>{esc('；'.join(item['blocked']))}</p>")
            continue
        filters = item.get("filters", [])
        filter_table = table(["滤波器", "类型", "频率 Hz", "增益 dB", "Q"],
                             [[i, f["type"], f["frequency_hz"], f["gain_db"], f["q"]] for i, f in enumerate(filters, 1)]) if filters else "<p>未找到满足当前限制、且各测点共同存在的可削减峰；不建议添加 EQ。</p>"
        result = item["iqc_relative_target"]
        result_text = "通过" if result["passed"] else "未通过"
        comparison = session.get("comparison", {})
        actual = comparison.get("speakers", {}).get(name)
        actual_text = "尚未完成实际复测。"
        if actual:
            actual_text = f"复测低频目标 RMSE：{actual['actual_rmse_db']:.2f} dB；参考频带电平变化 {actual['reference_level_change_db']:+.2f} dB。"
            if comparison["available"]:
                actual_text += f" 相对基线的 RMSE 改善：{actual['improvement_db']:+.2f} dB（正数为降低，负数为恶化）。"
            else:
                actual_text += " 前后条件未通过一致性检查，不作改善结论。"
        eq_sections.append(f"<h3>{esc(name)} · 监听输出 PEQ</h3>{filter_table}"
                           f"<p>所设低频目标 RMSE：基线 {item['before_rmse_db']:.2f} dB；预测 {item['predicted_rmse_db']:.2f} dB。{esc(actual_text)}</p>"
                           f"<p class='muted'>rew-iqc 自定义相对目标检查：{result_text}；容差 ±{cfg['eq']['tolerance_db']:g} dB，范围 {cfg['eq']['min_hz']:g}–{cfg['eq']['max_hz']:g} Hz。这是用户目标，不是录音室验收标准。</p>")
    errors = []
    for name, stage in stages.items():
        errors.extend(f"{name}: {e}" for e in stage.get("errors", []) + stage.get("restore_errors", []))
    errors.extend(session.get("comparison", {}).get("reasons", []))
    banner = "模拟数据 DEMO · 未测量你的房间" if session["demo"] else "REW 现场采集 · 请结合校准状态解释结果"
    count = sum(len(s.get("measurements", [])) for s in stages.values())
    figures = "".join(f"<figure><img src='assets/{filename}' alt='{esc(caption)}'><figcaption>{esc(caption)}</figcaption></figure>" for filename, caption in images)
    errors_html = "<aside>需要处理：<ul>" + "".join(f"<li>{esc(e)}</li>" for e in errors) + "</ul></aside>" if errors else ""
    calibration_html = "<p>绝对声压：" + ("已人工核实" if cfg["calibration"]["spl_verified"] else "未校准；噪声仅用 dBFS 表示") + "；话筒频响：" + ("已核实" if cfg["calibration"]["mic_response_verified"] else "尚未核实，C414 本身响应会进入结果；EQ 仅作低频探索建议") + "。</p>"
    metadata = {"created": session["created"], "config": cfg,
                "stage_status": {k: {"complete": v["complete"], "snapshot": v.get("snapshot"), "eq_note": v.get("eq_note")} for k, v in stages.items()},
                "rew_iqc": session["upstream"]}
    html_text = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(cfg['room'])} · Studio measurement</title>
<style>body{{font:16px/1.65 system-ui,-apple-system,sans-serif;color:#172338;background:#f3f5f8;margin:0}}main{{max-width:1080px;margin:auto;padding:36px 24px 70px}}h1{{font-size:32px;margin:12px 0}}h2{{margin-top:36px}}h3{{margin-top:28px}}.badge{{display:inline-block;background:#e0e7ff;color:#2536a4;padding:6px 12px;border-radius:8px;font-weight:650}}.summary{{color:#526174}}figure,section,aside{{background:white;border-radius:12px;padding:22px;margin:20px 0}}aside{{border-left:4px solid #e89b2d}}figure img{{width:100%;height:auto}}figcaption,.muted{{color:#526174;font-size:14px}}table{{border-collapse:collapse;width:100%;font-size:14px}}td,th{{padding:10px 12px;text-align:left;border-bottom:1px solid #e6eaf0;vertical-align:top}}th{{background:#f0f4f8}}.scroll{{overflow:auto}}a{{color:#1d4ed8}}pre{{white-space:pre-wrap;word-break:break-word;font-size:12px}}details{{background:white;padding:18px;border-radius:12px}}footer{{margin-top:30px;color:#64748b;font-size:13px}}</style>
<main><span class="badge">{banner}</span><h1>{esc(cfg['room'])}</h1>
<p class="summary">Noise · Impulse response · Speaker PEQ · Before / after<br>{esc(session['created'])} · {count} 次扫频 · C414 XLS / DM3 · rew-iqc {esc(session['upstream']['version'])}</p>
{errors_html}<section><h2>校准与解释范围</h2>{calibration_html}<p>话筒与前级噪声也在噪声结果内。声压和设备分频底噪均核实时才评价 NC 目标。吸声材料老化需结合固定条件的长期复测与现场检查。</p><p>EQ 只应用于监听输出，保留干录音路径。目标频响不是房间声学标准；EQ 预测必须通过实际复测验证。</p></section>
<section><h2>背景噪声</h2>{table(['阶段','REW RTA RMS 读数','REW NC 估计','目标判断','有效性'],noise_rows)}</section>
{figures}<section><h2>Speaker EQ 建议与复测</h2>{''.join(eq_sections) or '<p>尚未完成有效基线，暂不生成 EQ。</p>'}<p><a href="eq_suggestions.csv">参数 CSV</a> · <a href="eq_suggestions.txt">参数文本</a> · <a href="eq_suggestions.json">完整 EQ 数据</a></p></section>
<section><h2>IR 分频衰减</h2><p class="muted">只列 500 Hz–4 kHz 的工程估计；拟合或信噪比不足的值留空。小房间低频不以单个 RT60 判定。</p>{table(['测量','中心频率 Hz','EDT','T20 外推','T20 拟合 R²'],decay_rows)}</section>
<section><h2>原始测量</h2><div class="scroll"><table><tr><th>测量</th><th>文件</th><th>REW UUID</th></tr>{''.join(download_rows)}</table></div><p>IR WAV 为分析用线性 IR，原始单位、起始时间和时间参考保存在同名 API JSON / NPZ；不是环境声音 WAV。</p><p><a href="session.json">完整会话与设置 JSON</a></p></section>
<details><summary>测量设置、复测说明和上游版本</summary><pre>{esc(json.dumps(metadata,ensure_ascii=False,indent=2))}</pre></details>
<footer>Built with <a href="https://github.com/audiomacgyver/rew-iqc">rew-iqc</a> (MIT) · REW 负责实测采集。DEMO 仅验证分析与报告流程。</footer></main></html>"""
    (path / "report.html").write_text(html_text, encoding="utf-8")
    return path / "report.html"
