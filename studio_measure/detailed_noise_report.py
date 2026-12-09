"""Create a portable, evidence-linked record of the four real noise captures."""
from __future__ import annotations

import base64
import csv
import html
import json
import shutil
import zipfile
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, PageBreak, Paragraph, SimpleDocTemplate,
                               Spacer, Table, TableStyle)


ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
SOURCE = ROOT / "runs/four_round_noise_overlay_20261207_01"
PACKET = PROJECT / "output/studio_noise_four_rounds_2026-12-07"
PDF = PROJECT / "output/pdf/studio_noise_four_rounds_2026-12-07.pdf"
DATA = json.loads((SOURCE / "all_rounds.json").read_text())
ROUNDS = DATA["rounds"]
SESSIONS = [json.loads((PROJECT / r["source"] / "session.json").read_text()) for r in ROUNDS]
REFERENCE = DATA["reference"]
WIDTH = A4[0] - 88

pdfmetrics.registerFont(TTFont("Heiti", "/System/Library/Fonts/STHeiti Light.ttc", subfontIndex=0))
pdfmetrics.registerFont(TTFont("HeitiBold", "/System/Library/Fonts/STHeiti Medium.ttc", subfontIndex=0))
STYLES = {
    "title": ParagraphStyle("title", fontName="HeitiBold", fontSize=23, leading=32,
                            textColor=colors.HexColor("#132c46"), spaceAfter=10),
    "h1": ParagraphStyle("h1", fontName="HeitiBold", fontSize=17, leading=24,
                         textColor=colors.HexColor("#132c46"), spaceAfter=12),
    "h2": ParagraphStyle("h2", fontName="HeitiBold", fontSize=11.5, leading=17,
                         textColor=colors.HexColor("#176c76"), spaceBefore=10, spaceAfter=5),
    "body": ParagraphStyle("body", fontName="Heiti", fontSize=9, leading=15.2,
                           wordWrap="CJK", spaceAfter=7),
    "small": ParagraphStyle("small", fontName="Heiti", fontSize=7.7, leading=12,
                            wordWrap="CJK", spaceAfter=5, textColor=colors.HexColor("#42566c")),
    "cell": ParagraphStyle("cell", fontName="Heiti", fontSize=8, leading=12,
                           wordWrap="CJK"),
    "headcell": ParagraphStyle("headcell", fontName="HeitiBold", fontSize=8, leading=12,
                               textColor=colors.white, wordWrap="CJK"),
}


def p(value, style="body"):
    return Paragraph(value, STYLES[style])


def table(rows, widths, font_size=None):
    formatted = [[p(html.escape(str(x)).replace("\n", "<br/>"), "headcell" if i == 0 else "cell")
                  for x in row] for i, row in enumerate(rows)]
    t = Table(formatted, colWidths=widths, hAlign="LEFT", repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#183b56")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#f0f5f8"), colors.white]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LINEBELOW", (0, -1), (-1, -1), .5, colors.HexColor("#d6e1e9")),
    ]))
    return t


PAGES = []
PAGE_HTML = []


def page(title, subtitle=None):
    if PAGES:
        PAGES.append(PageBreak())
    PAGES.append(p(title, "title" if not PAGE_HTML else "h1"))
    PAGE_HTML.append([f"<h1>{html.escape(title).replace('&lt;br/&gt;', '<br>')}</h1>"])
    if subtitle:
        text(subtitle, "small")


def text(value, style="body"):
    PAGES.append(p(value, style))
    PAGE_HTML[-1].append(f'<p class="{style}">{value}</p>')


def heading(value):
    PAGES.append(p(value, "h2"))
    PAGE_HTML[-1].append(f"<h2>{html.escape(value)}</h2>")


def add_table(rows, widths):
    PAGES.append(table(rows, widths))
    PAGES.append(Spacer(1, 8))
    PAGE_HTML[-1].append("<table>" + "".join(
        "<tr>" + "".join(f"<{'th' if i == 0 else 'td'}>{html.escape(str(x)).replace(chr(10), '<br>')}</{'th' if i == 0 else 'td'}>"
                         for x in row) + "</tr>" for i, row in enumerate(rows)) + "</table>")


def add_image(name, caption):
    source = SOURCE / name
    PAGES.append(Image(str(source), width=WIDTH, height=WIDTH / 2))
    encoded = base64.b64encode(source.read_bytes()).decode()
    PAGE_HTML[-1].append(f'<img alt="{html.escape(caption)}" src="data:image/png;base64,{encoded}">')
    text(caption, "small")


def level(session, key):
    return session["stages"]["before"]["noise"]["levels_dbfs"][key]["value"]


def build():
    PACKET.mkdir(parents=True, exist_ok=True)
    PDF.parent.mkdir(parents=True, exist_ok=True)

    page("录音空间背景噪声\n四轮测量记录".replace("\n", "<br/>"),
         "2026-12-07 | America/Los_Angeles (UTC-08:00) | 固定测点 P1 | 真实硬件采集")
    text("完成四个约 60 秒计时窗口的倍频程背景噪声采集，并用同一次手机参考统一换算。第三、四轮是明确保持同一音箱电源状态的重复测量。")
    rows = [["轮次 / 条件", "采集时间", "A 计权估计", "传统 NC 估计"]]
    short = ["R1 音箱开机\n数量未记录", "R2 音箱全关", "R3 仅 1 号音箱开", "R4 仅 1 号音箱开"]
    nc = ["约 NC18", "约 NC15 或更低", "约 NC19", "约 NC19"]
    for i, r in enumerate(ROUNDS):
        rows.append([short[i], r["capture_started"][11:19] + " -\n" + r["capture_finished"][11:19],
                     f'{r["estimate"]["estimated_a_weighted_level_dba"]:.1f} dBA', nc[i]])
    add_table(rows, [173, 113, 102, WIDTH - 388])
    add_image("four_rounds_estimated_spl.png", "四条曲线统一采用手机参考偏移量。图例 ON/OFF 指音箱电源；采集时均无测试音或音乐播放。")
    text("这些 dBA 和 NC 是临时估算。手机绝对误差、C414 频响及整条测量链自噪尚未验证，因此没有作出 NC 达标结论。A 计权值由平均倍频程能量合成，不是标准宽带 LAeq 仪器读数。", "small")

    page("01 共同设置与自动化范围")
    heading("房间与信号链")
    add_table([
        ["项目", "本次记录 / 核实程度"],
        ["房间尺寸", "用户提供宽 200、长 240、高 100 inch；即 5.080 × 6.096 × 2.540 m，约 78.66 m³。房间正式名称未确认。"],
        ["录入路径", "AKG C414 XLS → Yamaha DM3 → USB 输入 9 → REW。DM3 设备、输入 9、48 kHz 已由 API 核实。"],
        ["麦克风与增益", "预定全指向、低切关闭、PAD 0 dB；物理开关不能由 API 读取。用户较早报告增益 0 dB，未从 DM3 核对实际话放、数字 trim 或通道处理。"],
        ["麦位", "P1 固定测点；按要求保持位置、朝向和增益不变。胶囊坐标、高度、与音箱距离未记录。"],
        ["环境与设备", "四轮测量均需电脑和 DM3 工作。门、空调、人员位置、温湿度未逐轮记录；不能假定完全一致。"],
        ["软件", "REW V5.40 Beta 155 API；Python 控制脚本使用 rew-iqc 1.4.1 的 REWClient，本机 API 端口 4735。"],
    ], [95, WIDTH - 95])
    heading("程序实际做了什么")
    text("1. 读取设备、输入通道、采样率和 REW 校准状态，保存设置快照。<br/>"
         "2. 停止测试音，将 RTA 设为 1/1 倍频程、Forever 能量平均，每轮重新清零平均。<br/>"
         "3. 确认 RTA 实际开始后计时 60 秒，期间监测是否提前停止。<br/>"
         "4. 停止采集，读取平均频谱与最后一次 RTA 电平快照，保存 JSON，再恢复 RTA 设置。<br/>"
         "5. 从四轮原始 dBFS 各加同一个 111.3291 dB 偏移量一次，生成估计 SPL、传统 NC 曲线对照、重复性统计及报告。")
    heading("仍由现场人员完成的部分")
    text("开关音箱、话筒摆位、话放设置、保持安静，以及读取 NIOSH 手机数值都由现场人员完成。程序没有控制 DM3 物理话放或读取房间环境状态。")
    text("输出记录包含平均频谱、设置与计算依据；这四轮没有保存连续的环境声音 WAV，所以不能回听或重新剔除某个瞬态事件。RTA 的最后一个 RMS/peak 快照也不等于整段 LAeq/Lmax。", "small")

    page("02 四轮条件、时间与原始结果")
    notes = [
        "R1：原始音箱开机基线。用户之后确认采集时有音箱开着；开机数量没有记录。无播放。此轮发生在手机参考之前，保留原始 dBFS 后统一回算。",
        "R2：用户确认已将监听音箱关闭后采集；电脑与 DM3 仍需工作。无播放。此轮同样发生在手机参考之前。没有单独重新核实空调、门和人员状态。",
        "R3：用户明确确认仅校准用的 1 号音箱开机、不播放，并要求新增两轮保持此状态。手机参考已写入 REW，但本报告仍从原始 dBFS 只换算一次。",
        "R4：紧接 R3，仍为仅 1 号音箱开机、不播放。与 R3 归为同一重复测量组。60 秒为程序计时目标，结束时间还包括停止及取数，故墙钟显示约 61 秒。",
    ]
    for i, r in enumerate(ROUNDS):
        heading(f'{r["id"]}  {r["capture_started"][11:19]} - {r["capture_finished"][11:19]}')
        text(notes[i])
        a = r["estimate"]
        if i == 1:
            result = "8 kHz 估计 10.55 dB SPL，比 NC15 的 11 dB 低约 0.45 dB；余量很小，手机参考不足以确认跨过这条边界。"
        else:
            limit = a["estimated_octave_spl_db"][-1]
            result = f"8 kHz 为此次传统 NC 比较的限制频带，估计 {limit:.2f} dB SPL；A 计权估计 {a['estimated_a_weighted_level_dba']:.2f} dBA。"
        text(result, "small")
    heading("保留的 RTA 最后一次电平快照")
    rows = [["轮次", "宽带 RMS\ndBFS", "A 计权 RMS\ndBFS", "带内 RMS\ndBFS", "peak\ndBFS"]]
    for r, s in zip(ROUNDS, SESSIONS):
        rows.append([r["id"]] + [f"{level(s, k):.2f}" for k in
                     ("rmsLevel", "rmsLevelAWeighted", "rmsLevelInBand", "peakLevel")])
    add_table(rows, [43] + [(WIDTH - 43) / 4] * 4)
    text("以上四列只描述 REW 停止时返回的电平块；与首页从整段平均倍频程合成的 A 计权估计用途不同。宽带 RMS 受很低频的能量影响，不能直接解释为可听背景声级；peak 不能称为整段 Lmax。", "small")

    page("03 手机参考如何得到声压估计")
    heading("唯一采用的有效参考")
    add_table([
        ["项目", "记录"],
        ["手机与 App", "iPhone 17 Pro，NIOSH Sound Level Meter；使用内置麦克风。"],
        ["摆放与路由", "按要求把手机麦克风放在 C414 胶囊附近、同高度但不接触。1 号音箱播放，REW 输出 L 映射至 DM3 USB 1；C414 仍从 USB 9 录入。"],
        ["参考信号", "1 kHz 正弦，REW 输出 -60 dBFS，约 20 秒。有效采集时间约 17:18:47 - 17:19:09，结束已确认停止。"],
        ["现场手机读数", "用户报告测试音稳定时顶部实时 A 计权读数 64.2 dBA。此前 61.8 的读数没有用于此参考。"],
        ["匹配的 C414 电平", "选取启动后 4.04 - 12.11 秒的连续稳定段，共 9 个电平快照；跨度约 8.07 秒，波动 0.064 dB，平均 A 计权输入 -47.1291 dBFS。"],
    ], [106, WIDTH - 106])
    heading("计算与应用")
    text("在 1 kHz，A 计权修正约为 0 dB。本次先把两套仪器在这个参考音上的电平对齐：")
    add_table([
        ["计算", "数值"],
        ["参考偏移量", "64.2 - (-47.1291) = 111.3291 dB"],
        ["每个频带的估计", "估计 dB SPL = 原始频带 dBFS + 111.3291"],
        ["写入 REW 的输入参数", "dBFSAt94dBSPL = 94 - 111.3291 = -17.3291 dBFS"],
        ["A 计权合成", "10 log10 Σ 10^((频带估计 SPL + A 计权修正) / 10)，使用约 31.5 Hz - 16 kHz 的平均倍频程能量。"],
    ], [130, WIDTH - 130])
    text("前两轮采集时 REW 中还是旧的未验证输入参数，后两轮已写入此手机参考。本报告始终读取四轮原始 dBFS，并统一加一次偏移量，没有重复校正。", "small")
    heading("单独保留的最早手机观察")
    text("在关闭调音台等设备的早期手机观察中，用户报告 LAeq 23.3 dBA、Lmax 26.7 dBA、LCpeak 45.7 dBC。该次持续时长和环境条件没有完整记录，且测量链与四轮 REW 不同；它没有参与本次标定，也不与 16.9 - 19.8 dBA 直接比较。")
    text("这是一点电平对齐：手机绝对精度、C414 各频带频响、两支麦克风的位置差以及测量链自噪均未量化。软件中的正式声压、话筒频响、自噪验证标记均保留为 false。", "small")

    page("04 每个频带的原始值与换算值")
    text("每格格式为「原始 dBFS / 手机估计 dB SPL」。表中使用近似标称中心频率，CSV 同时保留 API 重建的频率轴，例如约 63.70、127.39、254.79 Hz；本次不声称标准滤波器符合性。", "small")
    rows = [["频带 Hz", "R1", "R2", "R3", "R4", "NC15", "NC20"]]
    nc15 = [47, 36, 29, 22, 17, 14, 12, 11]
    nc20 = [51, 40, 33, 26, 22, 19, 17, 16]
    for j, f in enumerate(ROUNDS[0]["converted_nominal_frequency_hz"]):
        cells = [f"{f:g}"] + [f"{r['raw_dbfs'][j+3]:.1f} / {r['estimated_spl_db'][j]:.1f}" for r in ROUNDS]
        cells += [str(nc15[j-1]), str(nc20[j-1])] if 1 <= j <= 8 else ["-", "-"]
        rows.append(cells)
    add_table(rows, [48, 86, 86, 86, 86, 57, WIDTH - 449])
    text("NC 列单位为 dB SPL，仅比较传统 63 Hz - 8 kHz 的 NC15 / NC20 曲线。NC 是各频带上限，不是总 dBA，也不是希望噪声贴合的频谱形状。介于两曲线之间的编号是本项目线性插值并向上取整的估计；低于 NC15 时不向下外推。", "small")
    add_image("four_rounds_raw_dbfs.png", "完整数字频谱。灰色区域低于 20 Hz，超出 C414 标称频带，不据此推断可靠绝对声压或实际次声。")
    text("低于 20 Hz 的数字能量可能含声学、气流、振动或测量链成分，本次未定位来源。不能仅凭曲线判断是空调、建筑振动或电子噪声。", "small")

    page("05 能说明什么，以及怎样继续")
    heading("音箱开关的观察")
    text("R1 与 R2 相比，音箱关闭后约 2、4、8、16 kHz 的数字频带分别低 2.69、3.60、3.37、2.75 dB；A 计权合成估计低约 2.37 dB。时间和其他未记录状态也可能变化，因此这是一组开关前后观察，不能把差值全部归因于音箱。")
    text("R3、R4 的高频频带与 R1 同样比 R2 高。四轮在 63 Hz 的估计约 31 - 32 dB SPL，但传统 NC 判别最接近边界的是 8 kHz：NC15 在这里只允许 11 dB，NC20 允许 16 dB。高低频不能直接按同一个数字比较。")
    heading("只有 R3 / R4 用于同条件短期重复性")
    rep = DATA["repeatability"]["single1_20261207"]
    rows = [["频带", "R4 - R3", "解释"]]
    for j, f in enumerate(rep["frequency_hz"]):
        delta = ROUNDS[3]["estimate"]["estimated_octave_spl_db"][j] - ROUNDS[2]["estimate"]["estimated_octave_spl_db"][j]
        rows.append([f"{f:g} Hz", f"{delta:+.3f} dB", "最大带间变化" if f == 250 else ""])
    add_table(rows, [92, 106, WIDTH - 198])
    text("两轮 A 计权合成估计相差 0.128 dB；1 - 8 kHz 的最大频带差约 0.051 dB。短期重复性较好，但不能由此推得绝对误差只有这些数值。250 Hz 两轮相差约 1.58 dB，仍应保留。", "small")
    heading("本报告的判断边界")
    text("现有数据支持比较这套固定测量链在 P1 的背景频谱，以及同条件短期重复性。它尚不能认证房间达到 NC15 / NC20，也不能评价吸声或隔声材料是否老化。后者需要历史基准、重复位置和环境条件，以及相应声学或材料检查。")
    heading("下一项：1 号音箱与 P1 的响应")
    text("保持话筒及增益不变，移开校准时靠近胶囊的手机，先以低电平试扫，再作两次独立扫频。结果用于查看频响、IR / ETC 与有效频段衰减；它包含音箱、房间路径和话筒响应。EQ 建议只应在数据质量与重复性通过后生成，应用后还需实测。", "small")

    page("06 文件、方法依据与追溯")
    text("本报告只汇总四轮真实硬件底噪，不包含程序附带的模拟示例。详细的未舍入数值、条件文本和 API 设置快照均保留在数据包中。")
    heading("随附文件")
    add_table([
        ["文件", "内容"],
        ["report.html / PDF", "可独立打开的中文详细记录；HTML 图像已内嵌。"],
        ["raw_dbfs.csv", "四轮完整原始倍频程数字电平，含低于 20 Hz 的诊断数据。"],
        ["estimated_spl.csv", "约 31.5 Hz - 16 kHz 的统一手机换算结果，保留实际重建频率与标称频率。"],
        ["all_rounds.json", "四轮未舍入结果、参考偏移量、传统 NC 比较与重复性。"],
        ["sources/R1...R4_session.json", "各轮条件、起止时间、输入/校准快照与原始 API 平均频谱。"],
        ["reference/", "有效参考音的采集记录、稳定段依据与校准前后参数。"],
    ], [160, WIDTH - 160])
    heading("原始会话目录（studio_measure/runs/ 内）")
    for r in ROUNDS:
        text(f'{r["id"]}: {html.escape(Path(r["source"]).name)}', "small")
    heading("主要方法参考")
    sources = [
        ("REW API：哪些操作可由 API 控制", "https://www.roomeqwizard.com/help/help_en-GB/html/api.html"),
        ("REW RTA：频谱、倍频程和平均", "https://www.roomeqwizard.com/help/help_en-GB/html/spectrum.html"),
        ("REW 输入校准：输入电平与 SPL 对齐", "https://www.roomeqwizard.com/help/help_en-GB/html/inputcal.html"),
        ("AKG C414 XLS：标称技术参数", "https://www.akg.com/C414XLS.html"),
        ("NIOSH：手机声级计 App 与适用说明", "https://www.cdc.gov/niosh/noise/about/app.html"),
        ("Crystal Instruments：传统 NC 曲线表", "https://www.crystalinstruments.com/blog/2018/9/27/noise-criteria-nc-curves"),
    ]
    for title, url in sources:
        text(f'<link href="{url}" color="#176c76">{html.escape(title)}</link><br/>{html.escape(url)}', "small")
    text("传统 NC15/20 对照采用上述频带表；本次流程没有按完整声学标准执行或验证。因此报告不使用“标准符合性”或“已达标”作为结论。", "small")

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor("#d6e1e9"))
        canvas.line(44, 40, A4[0] - 44, 40)
        canvas.setFont("Heiti", 7)
        canvas.setFillColor(colors.HexColor("#42566c"))
        canvas.drawString(44, 27, "2026-12-07 | P1 | 手机参考估计，未经绝对精度验证")
        canvas.drawRightString(A4[0] - 44, 27, str(doc.page))
        canvas.restoreState()

    SimpleDocTemplate(str(PDF), pagesize=A4, leftMargin=44, rightMargin=44,
                      topMargin=42, bottomMargin=53, title="录音空间背景噪声：四轮测量记录",
                      author="Studio measurement log").build(PAGES, onFirstPage=footer, onLaterPages=footer)
    css = """body{font:16px/1.75 -apple-system,BlinkMacSystemFont,'PingFang SC',sans-serif;color:#162d43;max-width:1000px;margin:40px auto;padding:0 24px}h1{color:#132c46;line-height:1.35}h2{color:#176c76;font-size:20px}section{margin-bottom:60px}table{border-collapse:collapse;width:100%;font-size:14px;margin:14px 0}td,th{text-align:left;vertical-align:top;padding:10px;border-bottom:1px solid #d6e1e9}th{background:#183b56;color:white}tr:nth-child(even){background:#f0f5f8}.small{font-size:13px;color:#42566c}img{width:100%;height:auto}a{color:#176c76}@media print{section{break-after:page;margin:0}body{font-size:10px}table{font-size:9px}h1{font-size:20px}h2{font-size:13px}.small{font-size:9px}}"""
    (PACKET / "report.html").write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>四轮背景噪声测量记录</title><style>' + css + '</style><body>' + "".join('<section>' + "\n".join(page) + '</section>' for page in PAGE_HTML) + '</body></html>', encoding="utf-8")
    shutil.copy2(PDF, PACKET / PDF.name)
    for name in ["raw_dbfs.csv", "estimated_spl.csv", "all_rounds.json", "phone_reference.json", "four_rounds_estimated_spl.png", "four_rounds_raw_dbfs.png"]:
        shutil.copy2(SOURCE / name, PACKET / name)
    with (PACKET / "estimated_spl.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(["nominal_centre_frequency_hz", "api_reconstructed_centre_frequency_hz"] +
                        [f"{r['id']}_estimated_dBSPL" for r in ROUNDS])
        for j, nominal in enumerate(ROUNDS[0]["converted_nominal_frequency_hz"]):
            writer.writerow([nominal, ROUNDS[0]["converted_source_frequency_hz"][j]] +
                            [r["estimated_spl_db"][j] for r in ROUNDS])
    (PACKET / "sources").mkdir(exist_ok=True)
    for r in ROUNDS:
        shutil.copy2(PROJECT / r["source"] / "session.json", PACKET / "sources" / f'{r["id"]}_session.json')
    (PACKET / "reference").mkdir(exist_ok=True)
    estimate_root = ROOT / "runs/phone_nc_estimate_20261207_01"
    for name in ["rew_input_cal_before.json", "rew_input_cal_after.json", "alignment_verification.json", "config_before.json"]:
        shutil.copy2(estimate_root / name, PACKET / "reference" / name)
    shutil.copy2(ROOT / "field_notes/phone_noise_2026-12-07.json", PACKET / "reference/early_phone_noise.json")
    tone = PROJECT / REFERENCE["tone_source"]
    for source in tone.iterdir():
        if source.is_file() and source.suffix in {".json", ".csv"}:
            shutil.copy2(source, PACKET / "reference" / source.name)
    archive = PACKET.with_suffix(".zip")
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(PACKET.rglob("*")):
            if path.is_file():
                z.write(path, str(Path(PACKET.name) / path.relative_to(PACKET)))
    print(json.dumps({"pdf": str(PDF), "html": str(PACKET / 'report.html'), "zip": str(archive)}, ensure_ascii=False))


if __name__ == "__main__":
    build()
