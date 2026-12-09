"""Evidence-linked Chinese PDF and HTML report for the completed real RIR survey."""
from pathlib import Path
import base64,csv,html,json,math,shutil,statistics,zipfile
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image,PageBreak,Paragraph,SimpleDocTemplate,Spacer,Table,TableStyle

ROOT=Path(__file__).resolve().parent;PROJECT=ROOT.parent
OUT=PROJECT/'output/studio_rir_six_positions_2026-12-07';FIG=OUT/'figures'
PDF=PROJECT/'output/pdf/studio_rir_six_positions_2026-12-07.pdf'
S=json.loads((OUT/'analysis_data.json').read_text());PAIR={(q['source'],q['point']):q for q in S['pairs']}
W=A4[0]-88
pdfmetrics.registerFont(TTFont('Heiti','/System/Library/Fonts/STHeiti Light.ttc',subfontIndex=0))
pdfmetrics.registerFont(TTFont('HeitiBold','/System/Library/Fonts/STHeiti Medium.ttc',subfontIndex=0))
STYLE={
 'title':ParagraphStyle('title',fontName='HeitiBold',fontSize=23,leading=31,textColor=colors.HexColor('#173951'),spaceAfter=12),
 'h1':ParagraphStyle('h1',fontName='HeitiBold',fontSize=16,leading=23,textColor=colors.HexColor('#173951'),spaceAfter=10),
 'h2':ParagraphStyle('h2',fontName='HeitiBold',fontSize=10.5,leading=16,textColor=colors.HexColor('#176c76'),spaceBefore=8,spaceAfter=5),
 'body':ParagraphStyle('body',fontName='Heiti',fontSize=9,leading=15,wordWrap='CJK',spaceAfter=7),
 'small':ParagraphStyle('small',fontName='Heiti',fontSize=7.7,leading=11.7,wordWrap='CJK',spaceAfter=5,textColor=colors.HexColor('#42566c')),
 'cell':ParagraphStyle('cell',fontName='Heiti',fontSize=7.8,leading=11.5,wordWrap='CJK'),
 'headcell':ParagraphStyle('headcell',fontName='HeitiBold',fontSize=7.8,leading=11.5,wordWrap='CJK',textColor=colors.white)}
STORY=[];HTML=[]
def para(v,style='body'):return Paragraph(v,STYLE[style])
def text(v,style='body'):
 STORY.append(para(v,style));HTML[-1].append(f'<p class="{style}">{v}</p>')
def page(title,sub=None):
 if HTML:STORY.append(PageBreak())
 STORY.append(para(title,'title' if not HTML else 'h1'));HTML.append([f'<h1>{html.escape(title)}</h1>'])
 if sub:text(sub,'small')
def heading(v):STORY.append(para(v,'h2'));HTML[-1].append(f'<h2>{html.escape(v)}</h2>')
def table(rows,widths,pad=5):
 cells=[[para(html.escape(str(x)).replace('\n','<br/>'),'headcell' if i==0 else 'cell') for x in row] for i,row in enumerate(rows)]
 t=Table(cells,colWidths=widths,repeatRows=1,hAlign='LEFT');t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#183b56')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.HexColor('#f1f5f8'),colors.white]),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),pad),('BOTTOMPADDING',(0,0),(-1,-1),pad),('LINEBELOW',(0,-1),(-1,-1),.4,colors.HexColor('#d5e1e8'))]));STORY.extend([t,Spacer(1,7)])
 HTML[-1].append('<table>'+''.join('<tr>'+''.join(f'<{"th" if i==0 else "td"}>{html.escape(str(x)).replace(chr(10),"<br>")}</{"th" if i==0 else "td"}>' for x in row)+'</tr>' for i,row in enumerate(rows))+'</table>')
def image(name,caption='',max_h=None):
 from PIL import Image as PILImage
 path=FIG/name;im=PILImage.open(path);width=W;height=W*im.height/im.width
 if max_h and height>max_h:width*=max_h/height;height=max_h
 STORY.append(Image(str(path),width=width,height=height,hAlign='CENTER'))
 enc=base64.b64encode(path.read_bytes()).decode();HTML[-1].append(f'<img alt="{html.escape(caption)}" src="data:image/png;base64,{enc}">')
 if caption:text(caption,'small')
def num(v,d=2):return '-' if v is None else f'{v:.{d}f}'
def delta(v):return '<0.01' if v<.01 else f'{v:.2f}'
def tval(q,c):return num(q['band_decay'][str(c)]['t20']['seconds'],3)
def q95(q,band):return q['repeat_shape_difference'][band]['p95_db']
def build():
 OUT.mkdir(parents=True,exist_ok=True);PDF.parent.mkdir(parents=True,exist_ok=True)
 page('录音空间 RIR · 六麦位报告','2026-12-07 | America/Los_Angeles | 2 个固定声源位置 × 6 个接收位置 | 真实硬件数据')
 text('完成 12 组声源-接收点路径的初轮采集，共保存 <b>34 条</b>真实记录。主分析统一采用每组按时间排序的最后两条，共 24 条；另 10 条完整保留，供重复性与选样敏感性复核。')
 table([['关键观察','本次结果'],['已经得到的结果','34 条实测 IR / WAV、12 组频响；48 个中高频路径-频带组合中，28 个保留成对通过的 T20 工程估计。'],['低频位置差异明显','扣除各点参考电平后，60-300 Hz 同频跨点极差的中位数：S1 约 9.4 dB，S2 约 9.2 dB。'],['可拟合的中高频衰减较短','通过本项目筛选的 500 Hz-4 kHz T20 工程估计约 0.116-0.244 s；未通过的格子留空。'],['主要复核项','S1-P5 中高频重复性弱于大多数组；按用户选择保留原数据并暂缓补测。'],['EQ 线索','S1 在约 192 Hz 有跨点峰；仅列小幅试调候选与数学预测，未修改硬件或完成 EQ 后复测。']],[115,W-115])
 image('lf_heatmap.png','六点相对低频频响。每个点以自身 300-1000 Hz 中位数为参考；这张图用于比较谱形。',max_h=270)
 text('本次得到的是音箱、房间传播路径、话筒与音频链共同的响应。绝对声压沿用早先手机参考的粗估；没有给出 NC15/20 达标、ISO 验收或吸声材料老化结论。','small')

 page('01 共同条件与核实程度')
 table([['项目','记录与边界'],['房间','用户提供宽 200、长 240、高 100 inch，即 5.080 × 6.096 × 2.540 m，约 78.66 m³。房间正式名称、表面材料和空房几何未另行核验。'],['录入链','AKG C414 XLS → Yamaha DM3 → USB 输入 9 → REW。各组检查确认输入 9、48 kHz；未独立测量整链自噪。'],['话筒状态','计划全指向、PAD 0、HPF 关闭。全轮执行的朝向协议为正对前墙 0°、直立、高度不变；这些物理状态不能从 REW API 读取。'],['DM3 增益与处理','用户早先报告话放增益 0 dB；已讨论旁路话筒、播放通道和实际输出路径上的 EQ/HPF/DYN。实际话放、trim、推子、48 V 和全部旁路状态未从 DM3 独立回读。'],['声源与路由','S1 型号由用户确认为 Dynaudio LYD 7，播放 USB 1 / L。S2 为第二只已就位音箱，播放 USB 4 / LFE；其具体型号和两只音箱输入灵敏度一致性未独立确认。'],['LFE 标签','这里 LFE 是 Java 驱动第 4 通道的标签；已读回关闭额外 -10 dB 和 LFE 专用截止，实际记录均覆盖约 20 Hz-20 kHz。'],['扫频设置','各阶段软件回读为 -45 dBFS、20 Hz-20 kHz、256k、48 kHz；每次手动 Start。256k/48k 的扫频长度约 5.46 s。历史每次按钮按下瞬间的电平未单独记录。'],['保存的 IR','每条 131072 点，约 2.731 s，最大峰后约 1.731 s；线性浮点 WAV 与 NPZ 保留导出的原尺度。没有用图上的峰值归一化覆盖文件；WAV 的峰索引与前置段见 JSON，文件起点不是直达声时刻。'],['时标与校准','全部显示 No timing reference；图中按最大峰对齐。无话筒/声卡频响校准文件，没有独立输入录音的削波审计。']],[93,W-93],pad=4)
 heading('手机参考的使用')
 text('此前 iPhone 17 Pro / NIOSH SLM 对 1 kHz 参考音报告 64.2 dBA，与 C414 的稳定数字电平配对，得到 111.3291 dB 的临时参考偏移。本报告直接采用 REW API 已返回的 SPL 列，不再重复相加；绝对图和参考电平表均标为粗估。单点对齐未验证手机绝对误差、各频段响应或本次硬件增益的独立准确性。','small')
 text('不同声源与距离下的参考电平用于追溯。S1、S2 没有独立的声级匹配记录，绝对电平差不用于判定两只音箱性能。各组没有同步记录门、空调、人员位置、温湿度及支架振动。','small')

 page('02 点位图与坐标记录','坐标原点为左前角地面；x 距左墙，y 距前墙，z 为振膜/声轴离地高度。单位 inch。')
 image('room_plan.png','图与表沿用原始测量方案，实际摆位由用户完成并声明就绪；坐标精度未通过实测回填。交互图的拖动值也不直接视为现场坐标。',max_h=290)
 rows=[['位置','距左墙 x','距前墙 y','高度 z','朝向协议 / 计划']]
 for pt in S['coordinate_plan']['points_inches']:
  rows.append([pt['id'],f'{pt["x"]:.1f}',f'{pt["y"]:.1f}',f'{pt["z"]:.1f}',f'{pt["yaw"]:.1f}°（音箱计划）' if pt['id'].startswith('S') else '0° 正对前墙（本轮协议）'])
 table(rows,[43,75,75,70,W-263],pad=3.5)
 text('实际采集顺序为 P1 → P2 → P3 → P6 → P5 → P4；每个麦位分别测 S1 与 S2，音箱位置和朝向按要求固定。麦位顺序改变不影响按正确标签归档。原始提案曾写“话筒朝向当前声源”，本轮按对话明确采用固定朝前墙 0°，本报告以该实际协议解释。','small')

 page('03 数据范围、选择方法与重复性')
 text('主分析选每组最新两条，使 12 组都按相同重复数比较。对用户报“两次”但窗口实际新增三条的组，这是一条可重现的暂定选择规则；原记录全部保留，尚未逐条向现场人员确认哪两条是最终意图。选样没有按 SNR 高低挑选。','small')
 rows=[['路径','保存/主分析','参考差\ndB','60-300 Hz\n差 P95/dB','1-10 kHz\n差 P95/dB','早期 IR\n相关系数','主分析\nSNR/dB']]
 for q in S['pairs']:
  rows.append([q['source']+'-'+q['point']+(' *' if q['review_flag'] else ''),f'{q["capture_count"]} / 2',delta(q['reference_repeat_span_db']),f'{q95(q,"60-300"):.2f}',f'{q95(q,"1000-10000"):.2f}',f'{q["early_ir_correlation"]:.4f}',f'{min(q["primary_snr_db"]):.1f}-{max(q["primary_snr_db"]):.1f}'])
 table(rows,[55,58,48,89,89,72,W-411],pad=4)
 heading('怎样读这张表')
 text('参考差：300-1000 Hz 中位数的两次差值。差 P95：先逐条扣除各自参考电平，再计算同频点两次绝对差的第 95 百分位；不是最坏误差。输入频响为 REW 的 1/48 倍频程平滑、96 点/倍频程。早期 IR 相关性：各条按最大峰对齐，经 100 Hz-10 kHz 带通，比较峰后 0-50 ms 波形。','small')
 text('* S1-P5：最近两次 1-10 kHz 差异中位数约 0.62 dB、P95 约 2.10 dB、个别频点约 4 dB，早期 IR 相关系数约 0.983。原因未确定；支架、位置变化和现场扰动都没有独立记录，不能归因。用户选择暂缓补测。其余组也保留实际差异，没有统一标成“合格”。','small')
 text('完整 34 条记录的 UUID、REW 原时间、主分析标记、SNR、参考电平和文件 SHA-256 在 measurement_register.csv。更早的试扫与 18:50 单次记录未混入本组六点统计。','small')

 for s in ['S1','S2']:
  page(('04' if s=='S1' else '05')+f' {s} 的六点频响')
  image(f'frequency_{s}.png','主图与低频细节采用 1/12 倍频程功率平滑；每个点先以自身 300-1000 Hz 中位数归零。深色线为六个点等权的功率平均。',max_h=325)
  rows=[['麦位','参考约 dB SPL','60-300 Hz\nP95-P05 跨度/dB','该带最高峰\nHz / 相对 dB','该带最低谷\nHz / 相对 dB']]
  for i in range(1,7):
   q=PAIR[(s,f'P{i}')];pk=q['relative_lf_peak'];dip=q['relative_lf_dip'];rows.append([q['point'],f'{q["reference_provisional_spl_db"]:.1f}',f'{q["lf_p95_p05_span_db"]:.1f}',f'{pk["frequency_hz"]:.1f} / {pk["level_db"]:+.1f}',f'{dip["frequency_hz"]:.1f} / {dip["level_db"]:+.1f}'])
  table(rows,[40,94,127,122,W-383],pad=4)
  if s=='S1':
   text('S1：约 192 Hz 的峰在六点均存在；1/12 倍频程平滑后，六点平均约 +7.1 dB，最低的点也约 +3.5 dB（相对各点参考带）。约 128、170、298 Hz 的平均峰具有更强位置依赖性。60-300 Hz 跨位置同频极差中位数约 9.4 dB、P95 约 13.7 dB。','small')
  else:
   text('S2：六点平均的局部峰包括约 85、190、217、279 Hz；不同位置的峰谷和宽度差异明显。60-300 Hz 跨位置同频极差中位数约 9.2 dB、P95 约 13.1 dB。自动共同峰/预测误差检查未给出 S2 的滤波器，先保留这些频段作后续摆位与实际用途验证。','small')
  text('单点 P95-P05 跨度描述本次组合响应的起伏，不是录音室合格界限。测点参考电平归零也意味着这些图不显示距离造成的整体响度变化。高频差异同时包含音箱偏轴与话筒方向响应。','small')

 page('06 低频衰减与几何线索')
 image('lf_decay.png','各点最新一条 IR 的 125 / 250 Hz 倍频程原始能量衰减曲线；未做噪声扣除。相对于 IR 最大峰计时，图上低频行为用于比较，不作为低频 RT60。',max_h=315)
 text('低频的频率起伏与时间衰减一起看更有意义。20-30 Hz 在多组重复中变化大，且现场没有记录音箱 Bass Extension 状态。LYD 7 官方资料显示可调低频扩展；本报告将 60 Hz 以下保留为诊断数据，不在该段自动生成 EQ。[3]','small')
 rows=[['轴向假设','前几阶理论频率 / Hz','使用方式'],['长 6.096 m','28.1、56.3、84.4、112.5、140.7','矩形刚性边界、声速假设 343 m/s'],['宽 5.080 m','33.8、67.5、101.3、135.0、168.8','按 n × c / (2L) 计算'],['高 2.540 m','67.5、135.0、202.6、270.1','与宽向部分阶次接近，提供排查线索']]
 table(rows,[85,215,W-300],pad=5)
 text('这些是理想几何计算；温度、有效边界、门洞、吸声结构与实际形状未知。不能把某个实测峰直接命名为某面墙或某一阶模态。REW 对小空间低频同样建议结合衰减、水瀑或频谱图查看。[1]','small')

 page('07 中高频衰减：哪些数值可以保留')
 image('t20_matrix.png','仅显示两次独立拟合都通过、且两次时间相对差不超过 20% 的 T20 工程估计。NA 表示没有满足筛选条件，不表示没有混响。',max_h=325)
 rows=[['频带','有效路径 / 12','T20 范围 / s','有效值中位数 / s']]
 for band in [500,1000,2000,4000]:
  vals=[q['band_decay'][str(band)]['t20']['seconds'] for q in S['pairs']];vals=[v for v in vals if v is not None];rows.append([f'{band} Hz',str(len(vals)),f'{min(vals):.3f}-{max(vals):.3f}',f'{statistics.median(vals):.3f}'])
 table(rows,[75,125,155,W-355],pad=5)
 text('T20 从能量衰减的 -5 至 -25 dB 区间拟合，再按斜率外推到 60 dB；EDT 使用初始 0 至 -10 dB。这里并没有直接观测到每条曲线完整下降 60 dB。小空间、定向音箱和较强直达成分会影响这些数值的代表性。[1]','small')
 text('项目筛选：每条倍频程拟合 R² ≥ 0.98；末端功率高于估计尾噪 10 dB；拟合未碰到保存尾端，估计值在 0.02-5 s；随后要求同组两次均通过且相差 ≤20%。这是工程筛选规则，未声称 ISO 3382 符合性。完整 EDT/T20、R² 和单条值均在 analysis_data.json。','small')
 text('现有有效值显示多条路径的中高频衰减较快；尚不能据此给房间一个统一 RT 或判定“太干/太湿”。S2-P6 虽然早期 IR 重复性很高，各频带仍未通过单一直线拟合筛选，说明重复性与衰减模型适用性是两项检查。','small')

 notes={
 'P1':'S1 在本点保存了 7 条，用于较早的支架重复性观察；主分析为其中最新两条。S1 的低频起伏跨度在其六点中较小，S2 在此仍有明显起伏。当前数据支持主要响应可重复，支架影响来源仍未被独立分离。',
 'P2':'两条声源路径的主要响应重复性较高。S1 的 500 Hz、1 kHz、2 kHz、4 kHz 都得到成对通过的 T20；S2 的 500 Hz 与 1 kHz 未通过拟合。应按声源路径和频段保留结果。',
 'P3':'S1 的 500 Hz T20 约 0.244 s，位于本组可保留结果的高端；S2 同点的可用中高频数值分布不同。图中的跨声源差异包含距离、音箱偏轴与传播路径变化，未定位到某个具体墙面。',
 'P4':'这是最后完成的麦位。S2 最近两次主要频响重复性较好；其 60-300 Hz 起伏跨度约 22.4 dB，在 S2 六点中较大。结合频响与低频衰减检查位置依赖，保留图中的峰谷供后续实际用途验证。',
 'P5':'本点保留 S1 待复核标记。其最新两条的中高频变化比大多数组明显；S2 后续两条主要频段重复性有所改善。用户已选择先完成全房间采集，S1 的补测尚未进行，原三条均保留。',
 'P6':'两条路径的早期 IR 都有很高重复性。按计划坐标，P6 更接近 S2；相对直达成分和后续能量的比例会随路径变化。S2 在此未得到成对通过的 T20，数值留空并保留原始 EDC。'}
 for i in range(1,7):
  pt=f'P{i}';a,b=PAIR[('S1',pt)],PAIR[('S2',pt)];coord=next(x for x in S['coordinate_plan']['points_inches'] if x['id']==pt)
  page(f'{7+i:02d} {pt} | 两条声源路径',f'计划坐标 x {coord["x"]:.1f}、y {coord["y"]:.1f}、z {coord["z"]:.1f} inch；本轮话筒朝向协议 0°。实际坐标与角度未独立核验。')
  rows=[['声源/保存数','参考约\ndB SPL','重复参考差\ndB','1-10 kHz\n差 P95/dB','早期 IR\n相关系数','主分析\nSNR/dB']]
  for q in [a,b]:rows.append([q['source']+f' / {q["capture_count"]}',f'{q["reference_provisional_spl_db"]:.1f}',delta(q['reference_repeat_span_db']),f'{q95(q,"1000-10000"):.2f}',f'{q["early_ir_correlation"]:.4f}',f'{min(q["primary_snr_db"]):.1f}-{max(q["primary_snr_db"]):.1f}'])
  table(rows,[75,74,90,97,83,W-419],pad=4)
  image(f'point_{pt}.png','频响为两条主分析记录的均值与重复线；IR 显示最新条；包络和 1 kHz 原始 EDC 显示两次。各图按最大峰对齐，保留 IR 原符号。',max_h=338)
  text('T20 工程估计 / s（- 为成对拟合未通过）：','small')
  table([['声源','500 Hz','1 kHz','2 kHz','4 kHz']]+[[q['source']]+[tval(q,c) for c in [500,1000,2000,4000]] for q in [a,b]],[75]+[(W-75)/4]*4,pad=3.5)
  text(notes[pt],'small')

 page('14 EQ：先保留候选，再按实际用途验证')
 text('本轮是两个固定声源位置的空间采样，尚未定义最终监听三角形或录音任务的声源位置。因此 EQ 部分只提供当前测量摆位下的试调线索与数学预测；本次没有更改 DM3 / 音箱 EQ，没有 EQ 后实测。')
 table([['路径','保守试调候选','状态'],['S1','PK 191.6 Hz，-2.0 dB，Q 3.0','RBJ peaking 定义；待复核与现场试验'],['S2','暂不列滤波器','共同峰与预测误差筛选未输出参数']],[55,235,W-290],pad=5)
 image('eq_trial.png','实线为六点等权的相对功率平均与套用候选后的数学预测。零线是本项目参考目标；预测线不是复测结果。',max_h=260)
 rows=[['S1 麦位','试调前相对 RMSE / dB','预测 RMSE / dB','预测变化 / dB']]
 for r in S['eq_screen']['S1']['per_point_prediction']:rows.append([r['point'],f'{r["before_relative_rmse_db"]:.2f}',f'{r["predicted_relative_rmse_db"]:.2f}',f'{r["change_db"]:+.2f}'])
 table(rows,[60,170,150,W-380],pad=3.5)
 text('RMSE 使用 60-300 Hz、相对 300-1000 Hz 的零参考目标。它是候选筛选量，不是主观音质或行业合格分数。预测收益有限，P2 还有约 0.02 dB 的轻微恶化；实际滤波器参数与响应需在硬件上核对。','small')
 text('原自动拟合的宽度会随是否纳入 P5 而变化；报告因此仅保留 -2 dB 的小幅候选。优先复核 S1-P5，并在实际使用的声源和话筒/听音范围重新采样；应用后保持同一电平、同一坐标做前后对照。深凹陷与明显位置依赖峰谷先通过摆位、反射路径和声学处理评估。','small')

 page('15 自动化范围、限制与后续使用')
 table([['环节','本轮实际完成'],['现场操作','用户移动话筒、固定支架、准备音箱、保持环境状态，并点击 REW Start。话筒/DM3 物理设置由用户完成。'],['软件自动化','通过 localhost API 读取设备、通道与设置；按新 UUID 识别新测量；切换 S1/S2 输出并回读；保存 34 条频响、IR 与元数据。'],['离线分析','按统一选样规则整理 12 组；计算重复性、相对频响、IR/ETC、分频段 EDC 和有筛选的 EDT/T20，完成图表与报告。'],['rew-iqc 用途','使用其 REWClient 解码与本机接口、LimitMask 作项目相对目标检查。项目参考目标不等同录音室标准或 NC 曲线。'],['扫频控制限制','当前 REW 的扫频自动控制接口曾返回 Pro 授权要求；本轮由用户手动启动，软件负责读数、路由、归档与分析。属于半自动流程。[5]']],[92,W-92],pad=5)
 heading('如何继续使用这份基准')
 text('1. 需要进一步收紧误差时，优先复核 S1-P5；该项已按用户选择暂缓。复核时保留相同振膜坐标、朝向、增益与环境状态，并记录支架是否稳固、人员是否走动。<br/>2. 需要最终监听 EQ 时，先明确实际音箱摆位、监听中心和邻近采样范围；候选应用后进行同条件复测。<br/>3. 需要可溯源的声压 / NC 判断时，补齐声压校准、频响文件和整条测量链的分频噪声验证。')
 heading('材料老化与 NC 的关系')
 text('本次是单次测量基准，未包含材料安装日期、历史 IR、吸声系数或隔声传递测量，不能据此给吸音棉、隔声层或装修材料判定老化年限。后续在同样坐标和硬件状态下复测，并结合材料外观、固定状况及维护记录比较，才能讨论变化。')
 text('早先四轮底噪另有独立报告；本轮扫频没有重新测量背景 NC。IR / T20 与背景噪声描述不同维度，不能把较短衰减直接换算成 NC15 或 NC20。此前手机参考形成的声压 / NC 估算仍保留其校准与自噪限制。','small')

 page('16 文件追溯与方法来源')
 rows=[['路径','保存数','REW 时间窗口','主分析序号']]
 for q in S['pairs']:rows.append([q['source']+'-'+q['point'],q['capture_count'],q['date_first'][-8:]+' - '+q['date_last'][-8:],', '.join(str(x) for x in q['primary_repeats'])])
 table(rows,[70,58,235,W-363],pad=3)
 text('日期均为 2026-12-07，表内保留 REW 显示时间，按现场 America/Los_Angeles 时区记录。34 条记录、12 组路径、24 条主分析、10 条附加记录，全部可通过 UUID 和 SHA-256 对照。更早 18:50 单次记录和已排除试扫不计入这 34 条。','small')
 text('数据包：report.pdf / report.html；measurement_register.csv；pair_summary.csv；analysis_data.json（含 EDT/T20、R²、选样与 EQ 预测）；analysis_curves.npz；figures/；raw/（34 条 NPZ、线性 IR WAV、频响 CSV、元数据）；复算脚本与源代码说明。CSV 与 JSON 保留未舍入数值，页面显示值经舍入。','small')
 heading('方法与设备的原始资料')
 refs=[('[1] REW - RT60 Graph','https://www.roomeqwizard.com/help/help_en-GB/html/graph_rt60.html','T20 / EDT 定义、小空间低频的适用边界。'),('[2] REW - Making Measurements / Impulse Graph','https://www.roomeqwizard.com/help/help_en-GB/html/makingmeasurements.html','扫频电平、时间参考和通道选项；IR / ETC 另见下列链接。'),('REW - Impulse Graph','https://www.roomeqwizard.com/help/help_en-GB/html/graph_impulse.html','IR 整链响应、包络与相对时间解释。'),('[3] Dynaudio - LYD 7','https://dynaudio.com/professional-audio/lyd/lyd-7','Bass Extension / Position / Sound Balance 控制。'),('[4] AKG - C414 XLS / XLII Manual','https://www.akg.com/on/demandware.static/-/Sites-masterCatalog_Harman/default/dw2c49da55/pdfs/AKG_C414XLS_C414XLII_Manual.pdf','指向选择、48 V 和 H85 防震安装。'),('[5] REW - API','https://www.roomeqwizard.com/help/help_en-GB/html/api.html','数据读取与自动扫频控制的授权边界。')]
 for label,url,note in refs:text(f'<link href="{url}" color="#176b99">{html.escape(label)}</link> | {html.escape(note)}','small')
 text('访问日期：2026-12-07。上述资料用于解释方法和设备功能；本报告的数值结论来自随附实测文件。本报告不套用未指定用途的“理想录音室”单一目标。','small')

 def footer(canvas,doc):
  canvas.saveState();canvas.setStrokeColor(colors.HexColor('#d4e0e8'));canvas.line(44,35,A4[0]-44,35);canvas.setFont('Heiti',7);canvas.setFillColor(colors.HexColor('#536879'));canvas.drawString(44,23,'ROOM RESPONSE | 2026-12-07 | 工程测量记录');canvas.drawRightString(A4[0]-44,23,str(doc.page));canvas.restoreState()
 doc=SimpleDocTemplate(str(PDF),pagesize=A4,rightMargin=44,leftMargin=44,topMargin=36,bottomMargin=46,title='录音空间 RIR 六麦位报告 - 2026-12-07',author='Studio measurement workflow')
 doc.build(STORY,onFirstPage=footer,onLaterPages=footer)
 shutil.copy2(PDF,OUT/'report.pdf')
 css='body{font:15px/1.7 system-ui,"PingFang SC",sans-serif;color:#173147;max-width:1050px;margin:30px auto;padding:0 22px}section{margin:40px 0;padding-bottom:25px;border-bottom:1px solid #d6e1e9}h1{font-size:26px;line-height:1.4}h2{font-size:18px;color:#176c76}.small{font-size:13px;color:#42566c}table{border-collapse:collapse;width:100%;margin:15px 0}th,td{text-align:left;vertical-align:top;padding:8px;border-bottom:1px solid #d6e1e9}th{background:#183b56;color:white}tr:nth-child(even){background:#f1f5f8}img{width:100%;height:auto}a{color:#176b99}@media print{section{break-before:page;border:0;margin:0}section:first-child{break-before:auto}body{font-size:10pt}}'
 (OUT/'report.html').write_text('<!doctype html><html lang="zh"><meta charset="utf-8"><title>录音空间 RIR 六麦位报告</title><style>'+css+'</style>'+''.join('<section>'+''.join(page)+'</section>' for page in HTML)+'</html>')
 print('REPORT',PDF,'PLANNED_SECTIONS',len(HTML))
if __name__=='__main__':build()
