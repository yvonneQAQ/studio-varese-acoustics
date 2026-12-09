六麦位 RIR 数据包 | 2026-12-07

1. report.pdf 是 17 页中文报告，report.html 为内嵌图像的独立阅读版本。
2. raw/ 包含 12 组 S1/S2-P1...P6 路径，共 34 条记录：NPZ（频率、幅度、相位和线性 IR）、48 kHz 浮点 IR WAV、频响 CSV、元数据 JSON。无须连接 REW 即可读取。
3. measurement_register.csv 对应全部 34 个 UUID，附主分析标记和 NPZ 的 SHA-256；primary_ir_index.csv 直接列出主分析 24 条 WAV 的相对路径与峰索引。每组采用最后两条作为统一暂定规则；有额外记录的组未逐条确认用户意图。附加 10 条没有丢弃。
4. WAV 保留原始导出的前置段和尺度，没有为绘图而额外归一化。卷积或导入软件时请先查 analysis_data.json 的 ir_metrics.peak_index、ir_start_time_seconds；文件首样本不等于到达时刻。本轮无时间参考，不能恢复绝对传播时延。图表按最大峰对齐并按需归一化。
5. 频响 CSV 的 SPL 已由 REW 换算，并继承早先 iPhone/NIOSH 的临时参考。不要再加 111.3291 dB。绝对声压未经独立校准；本报告的相对频响由各点的 300-1000 Hz 中位数归零得到。
6. analysis_data.json 含每条记录的 EDT/T20 与 R²、成对筛选结果、EQ 候选及预测。null/NA/- 表示未保留估计，不是零混响。T20 是从 -5 至 -25 dB 斜率外推的工程估计；没有声明完整测到 60 dB、NC 或 ISO 符合性。
7. S1-P5 的原三条记录保留待复核标记。用户选择暂缓补测，S1_P5_recheck_pending.json 中 status 为 deferred，不存在已完成的补测结果。
8. coordinate_plan_proposed.json 是原计划坐标；实际现场坐标与硬件角度没有独立核验。实际执行的统一话筒朝向协议为前墙 0°，优先于旧计划里的 face-active-source 文字。
9. capture_settings_observed.json 为本次观察到的共同软件参数。config_planned_not_actual.json 是旧计划的存档，里面原拟定的 60-16000 Hz / -60 dBFS 未应用，不得将其当作本次实测参数。
10. source_code/ 保存分析、绘图、报告脚本与相关项目模块，供审计。脚本采用原项目目录结构；重建请在原 studio_measure 工作目录运行 analyse_rir_survey.py、make_rir_figures.py，再用含 ReportLab/Pillow 的 Python 运行 detailed_rir_report.py。依赖见 requirements_analysis.txt，PDF 使用 macOS Heiti 字体。此包不包含 REW 安装程序或授权。
11. figures/ 为报告所有静态图。EQ 图为数学预测，硬件未应用，未完成 EQ 后复测。source_code/studio_runner/_vendor/REW_IQC_LICENSE 保留第三方许可。
12. provenance/ 保存采集边界、实际 REW 清单、试扫排除与延期记录。更早的噪声结果仅作历史上下文，不能视为本次六点 NC 测量。

绘图方法补充：smooth_db() 在功率域作对数频率轴高斯平滑，半高全宽为 1/12 倍频程；不是再次从 REW 导出 1/12 倍频程响应。EDC 图是未扣噪声的向后能量积分；T20 拟合另用尾噪扣除与筛选，故图上尾部形状和拟合数值需结合阅读。

GitHub publication addendum (2026-12-09): personal paths in text metadata were sanitized. Current source is in ../../studio_measure/; the duplicate historical source_code/ directory is omitted. Raw NPZ/WAV samples and the PDF are unchanged. The checksum manifest describes this curated snapshot.
