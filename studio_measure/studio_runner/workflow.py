from __future__ import annotations

import copy
import csv
import json
import re
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
from scipy import signal
from scipy.io import wavfile

from .analysis import (aggregate, eq_suggestion, filter_response, ir_metrics,
                       noise_metrics, repeat_quality, valid_curve)
from .rew import MeasurementError, StudioREW


ROOT = Path(__file__).resolve().parents[1]


def plain(value):
    if isinstance(value, np.ndarray):
        return plain(value.tolist())
    if isinstance(value, np.generic):
        return plain(value.item())
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


def save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(plain(data), ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    temporary.replace(path)


def load_config(path):
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(cfg.get("points"), list) or not cfg["points"] or len(set(cfg["points"])) != len(cfg["points"]):
        raise ValueError("points 必须是非空、唯一的测点名称列表。")
    if any(not isinstance(v, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", v) for v in cfg["points"]):
        raise ValueError("测点名仅允许字母、数字、短横线、下划线，最多 40 字符。")
    speakers = cfg.get("speakers", [])
    if not speakers or len({s["name"] for s in speakers}) != len(speakers):
        raise ValueError("需要至少一个名称唯一的 speaker。")
    if any(not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", s["name"]) for s in speakers):
        raise ValueError("speaker 名称仅允许字母、数字、短横线、下划线。")
    if len({s["output_channel"] for s in speakers}) != len(speakers):
        raise ValueError("每个 speaker 必须使用不同的输出通道。")
    if cfg["noise_position"] not in cfg["points"]:
        raise ValueError("noise_position 必须在 points 中。")
    if not isinstance(cfg["repeats"], int) or not 2 <= cfg["repeats"] <= 5:
        raise ValueError("repeats 应为 2–5，每点至少独立测两遍。")
    if not 1 <= cfg["noise_seconds"] <= 3600:
        raise ValueError("noise_seconds 应为 1–3600 秒。")
    sweep, eq = cfg["sweep"], cfg["eq"]
    if not 20 <= sweep["start_hz"] < sweep["end_hz"] <= 22000:
        raise ValueError("扫频范围不合理。请按音箱有效频带设置。")
    if not -60 <= sweep["level_dbfs"] <= -20:
        raise ValueError("第一版仅接受 -60 至 -20 dBFS 的扫频设置；实际声压仍须现场试播核对。")
    if not 10 <= sweep["timeout_seconds"] <= 600:
        raise ValueError("扫频超时应为 10–600 秒。")
    if not sweep["start_hz"] <= eq["min_hz"] < eq["max_hz"] <= min(sweep["end_hz"], 500):
        raise ValueError("第一版 EQ 限于实测范围内的低频，最高 500 Hz。")
    if not sweep["start_hz"] <= eq["reference_band_hz"][0] < eq["reference_band_hz"][1] <= sweep["end_hz"]:
        raise ValueError("扫频必须覆盖 EQ 的参考频带。")
    if not 0 < eq["max_cut_db"] <= 6 or not 1 <= eq["max_filters"] <= 4:
        raise ValueError("每个滤波器最多削减 6 dB，最多 4 个滤波器。")
    if not .3 <= eq["min_q"] <= eq["max_q"] <= 10 or eq["min_peak_db"] <= 0 or eq["tolerance_db"] <= 0:
        raise ValueError("EQ 的 Q、峰值阈值和目标容差不合理。")
    calibration = cfg["calibration"]
    for key in ("spl_verified", "mic_response_verified", "noise_floor_verified"):
        if not isinstance(calibration.get(key), bool):
            raise ValueError(f"calibration.{key} 必须为 true 或 false。")
    if calibration["spl_verified"] and not calibration.get("spl_reference", "").strip():
        raise ValueError("声压已校准时必须填写 spl_reference，记录参考仪器与固定增益。")
    ZoneInfo(cfg["timezone"])
    return cfg


def now(cfg):
    return datetime.now(ZoneInfo(cfg["timezone"])).isoformat(timespec="seconds")


def new_session(path, cfg, demo=False):
    path = Path(path).resolve()
    if (path / "session.json").exists():
        raise ValueError(f"{path} 已有测量；请用新目录，或使用 after 复测。")
    path.mkdir(parents=True, exist_ok=True)
    session = {"format_version": 1, "created": now(cfg), "demo": demo, "config": copy.deepcopy(cfg),
               "upstream": json.loads((ROOT / "studio_runner/_vendor/UPSTREAM.json").read_text()),
               "stages": {}, "eq": {}}
    save_json(path / "session.json", session)
    return path, session


def read_session(path):
    path = Path(path).resolve()
    return path, json.loads((path / "session.json").read_text(encoding="utf-8"))


def store_sweep(path, stage, point, speaker, repeat, frequency, magnitude, ir, fs,
                start_time=0, identifier="", raw=None, warnings=None):
    valid_curve(frequency, magnitude)
    metrics, _ = ir_metrics(ir, fs, start_time)
    stem = f"{stage}/{point}_{speaker}_{repeat:02d}"
    destination = path / stem
    destination.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(str(destination) + ".npz", frequency_hz=frequency, magnitude_db=magnitude,
                        ir=ir, sample_rate=fs, ir_start_time=start_time)
    np.savetxt(str(destination) + "_fr.csv", np.column_stack([frequency, magnitude]),
               delimiter=",", header="frequency_hz,rew_magnitude_db", comments="")
    # Float WAV is an IR analysis asset, not calibrated pressure or a recording of the room noise.
    wavfile.write(str(destination) + "_ir.wav", int(round(fs)), np.asarray(ir, np.float32))
    if raw is not None:
        save_json(str(destination) + "_api.json", raw)
    return {"point": point, "speaker": speaker, "repeat": repeat, "uuid": identifier,
            "frequency_hz": np.asarray(frequency).tolist(), "magnitude_db": np.asarray(magnitude).tolist(),
            "sample_rate": fs, "ir_start_time": start_time, "ir_metrics": metrics,
            "npz": stem + ".npz", "ir_wav": stem + "_ir.wav", "fr_csv": stem + "_fr.csv",
            "rew_warnings": warnings or []}


def refresh_analysis(path, session):
    cfg = session["config"]
    session["eq"] = {}
    before = session["stages"].get("before", {})
    for stage in session["stages"].values():
        if stage.get("noise"):
            stage["noise"]["analysis"] = noise_metrics(stage["noise"], cfg["calibration"])
    if before.get("complete"):
        for speaker in cfg["speakers"]:
            name = speaker["name"]
            records = [m for m in before["measurements"] if m["speaker"] == name]
            problems = repeat_quality(records, cfg["eq"])
            expected = len(cfg["points"]) * cfg["repeats"]
            if len(records) != expected or any(m.get("rew_warnings") for m in records):
                problems.append("测量缺失或 REW 有新告警，需要检查原始数据")
            if problems:
                session["eq"][name] = {"blocked": problems, "filters": []}
            else:
                session["eq"][name] = eq_suggestion(records, cfg["eq"], records[0]["sample_rate"])
    after = session["stages"].get("after", {})
    session["comparison"] = {"available": False, "reasons": []}
    if before.get("complete") and after.get("complete"):
        critical = ("/audio/samplerate", "/audio/java/input-device", "/audio/java/output-device",
                    "/audio/java/input-channel", "/audio/java/output-channel-mapping", "/audio/input-cal")
        reasons = [f"前后设置变化：{key}" for key in critical
                   if before.get("snapshot", {}).get(key) != after.get("snapshot", {}).get(key)]
        comparisons = {}
        for speaker in cfg["speakers"]:
            name = speaker["name"]
            records = [m for m in after["measurements"] if m["speaker"] == name]
            if len(records) != len(cfg["points"]) * cfg["repeats"]:
                reasons.append(f"{name} 复测数据缺失")
                continue
            reasons.extend(repeat_quality(records, cfg["eq"]))
            if any(m.get("rew_warnings") for m in records):
                reasons.append(f"{name} 复测有 REW 告警")
            try:
                result = eq_suggestion(records, cfg["eq"], records[0]["sample_rate"])
                baseline = session["eq"].get(name, {})
                if "before_rmse_db" in baseline:
                    comparisons[name] = {"frequency_hz": result["frequency_hz"],
                                         "measured_relative_db": result["measured_relative_db"],
                                         "actual_rmse_db": result["before_rmse_db"],
                                         "improvement_db": baseline["before_rmse_db"] - result["before_rmse_db"],
                                         "reference_level_change_db": float(np.mean(result["reference_levels_rew_db"]) - np.mean(baseline["reference_levels_rew_db"]))}
                else:
                    reasons.append(f"{name} 基线数据未通过检查")
            except ValueError as error:
                reasons.append(f"{name}: {error}")
        session["comparison"] = {"available": not reasons and bool(comparisons), "reasons": reasons, "speakers": comparisons}
    export_eq(path, session)
    save_json(path / "session.json", session)


def export_eq(path, session):
    save_json(path / "eq_suggestions.json", session["eq"])
    with (path / "eq_suggestions.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(["speaker", "filter", "type", "frequency_hz", "gain_db", "Q"])
        for name, item in session["eq"].items():
            for i, eq in enumerate(item.get("filters", []), 1):
                writer.writerow([name, i, eq["type"], eq["frequency_hz"], eq["gain_db"], eq["q"]])
    lines = ["Studio PEQ suggestions — generic RBJ peaking filters; apply ONLY to the monitor path.",
             "Predictions are not retest results. Preserve original settings and verify by remeasurement."]
    for name, item in session["eq"].items():
        lines.append(f"\n[{name}]")
        if item.get("blocked"):
            lines.append("BLOCKED: " + "; ".join(item["blocked"]))
        for i, eq in enumerate(item.get("filters", []), 1):
            lines.append(f"Filter {i}: ON PK Fc {eq['frequency_hz']} Hz Gain {eq['gain_db']} dB Q {eq['q']}")
    (path / "eq_suggestions.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def prompt(message):
    response = input(message + "\n回车继续；输入 q 退出：").strip().lower()
    if response == "q":
        raise KeyboardInterrupt


def capture(path, session, stage_name, manual=False, eq_note=""):
    cfg = session["config"]
    if session["demo"]:
        raise MeasurementError("模拟会话不能混入真实复测；请新建真实会话。")
    if stage_name in session["stages"]:
        raise MeasurementError(f"{stage_name} 已存在，原始数据不会覆盖；请新建会话。")
    if stage_name == "after" and not session["stages"].get("before", {}).get("complete"):
        raise MeasurementError("需要先完成 before，才能进行 after。")
    client = StudioREW(cfg["api_url"])
    if not client.ping():
        raise MeasurementError("REW API 未响应。打开支持 API 的 REW，Preferences → API → Start；默认端口 4735。")
    client.check_hardware(cfg["hardware"]["device_name_contains"])
    snapshot = client.snapshot()
    print(json.dumps({k: snapshot[k] for k in ("/audio/java/input-device", "/audio/java/input-channel",
                                             "/audio/java/output-device", "/audio/samplerate")}, ensure_ascii=False, indent=2))
    prompt("确认 DM3 路由已经低音量试播，C414 全指向／低切关／PAD 0，处理关闭、话放增益固定。\n"
           "实测中只允许指定音箱播放，麦克风通道不回送音箱。\n" + cfg["hardware"]["gain_note"])
    stage = {"started": now(cfg), "complete": False, "snapshot": snapshot, "measurements": [],
             "noise": None, "eq_note": eq_note, "errors": []}
    session["stages"][stage_name] = stage
    save_json(path / "session.json", session)
    try:
        client.stop_audio()
        prompt(f"将麦克风放回噪声测点 {cfg['noise_position']}，记录门和空调状态，停止讲话及测试音。")
        stage["noise"] = client.noise(cfg["noise_seconds"], cfg["calibration"]["spl_verified"])
        save_json(path / stage_name / "noise.json", stage["noise"])
        save_json(path / "session.json", session)
        client.configure_sweep(cfg["sweep"])
        for point in cfg["points"]:
            prompt(f"固定麦克风于 {point}。保持朝向和高度；复测时与 before 的胶带标记一致。")
            for speaker in cfg["speakers"]:
                client.set_output(speaker["output_channel"])
                for repeat in range(1, cfg["repeats"] + 1):
                    print(f"{stage_name} · {point} · {speaker['name']} · {repeat}/{cfg['repeats']}", flush=True)
                    existing = {m["uuid"] for m in client.list_measurements().values()}
                    try:
                        old_warnings = client._get("/application/warnings") or []
                    except Exception:
                        old_warnings = []
                    if manual:
                        prompt("在 REW 手动完成一遍扫频，完成后回来继续。")
                        identifier = client.get_selected_uuid()
                        if identifier in existing:
                            raise MeasurementError("选中的测量不是刚才新建的扫频，不会把旧数据当成新测量。")
                    else:
                        identifier = client.new_sweep(cfg["sweep"]["timeout_seconds"])
                    frequency, magnitude, _ = client.get_frequency_response(identifier)
                    valid_curve(frequency, magnitude, cfg["eq"]["min_hz"], max(cfg["eq"]["max_hz"], cfg["eq"]["reference_band_hz"][1]))
                    ir, fs, start_time, raw_ir = client.get_ir(identifier)
                    summary = client.get_measurement(identifier)
                    try:
                        warnings = client._get("/application/warnings") or []
                        new_warnings = [w for w in warnings if w not in old_warnings]
                    except Exception:
                        new_warnings = []
                    record = store_sweep(path, stage_name, point, speaker["name"], repeat,
                                         frequency, magnitude, ir, fs, start_time, identifier,
                                         {"measurement": summary, "impulse_response": raw_ir}, new_warnings)
                    stage["measurements"].append(record)
                    save_json(path / "session.json", session)
        stage["complete"] = True
        stage["finished"] = now(cfg)
    except BaseException as error:
        stage["errors"].append(str(error) or type(error).__name__)
        # An interrupted sweep must not continue playing after this runner exits.
        try:
            available = client._get("/measure/commands")
            from .rew import choices
            cancel = next((c for c in choices(available) if "cancel" in c.lower()), None)
            if cancel:
                client._post("/measure/command", {"command": cancel})
        except Exception:
            pass
        raise
    finally:
        client.stop_audio()
        stage["restore_errors"] = client.restore(snapshot)
        refresh_analysis(path, session)
        from .report import render_report
        render_report(path, session)


def demo(path, cfg):
    """Known synthetic room + exact digital PEQ; never a substitute for hardware validation."""
    path, session = new_session(path, cfg, demo=True)
    rng = np.random.default_rng(414)
    fs = 48000
    f = 20 * 2 ** (np.arange(480) / 48)
    base = 75 + 8 * np.exp(-.5 * (np.log2(f / 115) / .13) ** 2) + 5 * np.exp(-.5 * (np.log2(f / 235) / .17) ** 2)
    base -= 9 * np.exp(-.5 * (np.log2(f / 65) / .055) ** 2)
    # Generate a physical linear impulse with a 0.30 s diffuse tail and a delayed reflection.
    t = np.arange(fs) / fs
    x = .012 * rng.normal(size=len(t)) * np.exp(-np.log(1000) * t / .30)
    x[0] += 1
    x[int(.008 * fs)] += .12
    for stage_name in ("before", "after"):
        nf = 15.625 * 2 ** np.arange(12)
        noise = {"frequency_hz": nf.tolist(), "dbfs": (-74 - 4 * np.log2(nf / 125)).tolist(),
                 "spl_db": None, "rew_levels": {"rmsLevel": {"value": -65, "unit": "dBFS"}},
                 "levels_dbfs": {"peakLevel": {"value": -55}}, "duration_seconds": 60,
                 "unit": "dBFS", "synthetic": True}
        stage = {"complete": True, "started": now(cfg), "finished": now(cfg), "noise": noise,
                 "snapshot": {"synthetic": True}, "measurements": [], "errors": [],
                 "eq_note": "SIMULATED digital PEQ" if stage_name == "after" else "SIMULATED baseline"}
        session["stages"][stage_name] = stage
        save_json(path / stage_name / "noise.json", noise)
        for point_i, point in enumerate(cfg["points"]):
            for speaker_i, speaker in enumerate(cfg["speakers"]):
                filters = session["eq"].get(speaker["name"], {}).get("filters", []) if stage_name == "after" else []
                eq_response = filter_response(filters, f, fs)
                adjusted_ir = x.copy()
                from .analysis import peaking_sos
                for item in filters:
                    adjusted_ir = signal.sosfilt(peaking_sos(item["frequency_hz"], item["gain_db"], item["q"], fs), adjusted_ir)
                for repeat in range(1, cfg["repeats"] + 1):
                    mag = base + speaker_i * .5 + point_i * .2 + .05 * rng.normal(size=len(f)) + eq_response
                    stage["measurements"].append(store_sweep(path, stage_name, point, speaker["name"], repeat,
                                                             f, mag, adjusted_ir, fs, identifier=f"DEMO-{stage_name}-{point}-{speaker['name']}-{repeat}"))
        if stage_name == "before":
            refresh_analysis(path, session)
    refresh_analysis(path, session)
    from .report import render_report
    render_report(path, session)
    return path
