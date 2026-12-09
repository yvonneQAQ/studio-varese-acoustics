"""Conservative diagnostics and cut-only PEQ. No factory or room certification masks."""
from __future__ import annotations

import numpy as np
from scipy import signal, ndimage

from ._vendor.rew_iqc import LimitMask


def valid_curve(freq, magnitude, low=None, high=None):
    f, m = np.asarray(freq, float), np.asarray(magnitude, float)
    if f.ndim != 1 or m.shape != f.shape or len(f) < 8:
        raise ValueError("频响为空或长度不匹配。")
    if not np.all(np.isfinite(f)) or not np.all(np.isfinite(m)) or np.any(f <= 0) or np.any(np.diff(f) <= 0):
        raise ValueError("频响包含非有限值、非正频率或未递增的频率。")
    if low is not None and (f[0] > low * 1.02 or f[-1] < high / 1.02):
        raise ValueError(f"实测频带 {f[0]:g}–{f[-1]:g} Hz 没有覆盖分析范围 {low:g}–{high:g} Hz。")
    return f, m


def level_value(value):
    if isinstance(value, dict):
        value = value.get("value")
    if isinstance(value, (float, int)) and np.isfinite(value):
        return float(value)
    return None


def noise_metrics(data, calibration, target=20):
    f, m = valid_curve(data["frequency_hz"], data["dbfs"], 63, 8000)
    levels = data["rew_levels"]
    calibrated = bool(calibration["spl_verified"] and calibration.get("spl_reference"))
    numeric_nc = level_value(levels.get("NC")) if calibrated else None
    if numeric_nc is not None and numeric_nc < 0:
        numeric_nc = None
    peak = level_value(data.get("levels_dbfs", {}).get("peakLevel"))
    quality_ok = peak < -1 if peak is not None else None
    valid_floor = calibrated and calibration["noise_floor_verified"] and quality_ok is True
    status = "校准且设备底噪已核实的现场估计" if valid_floor else \
             "声压已校准，设备分频底噪或输入质量尚未核实" if calibrated else "未作绝对声压校准，不判 NC"
    if quality_ok is False:
        status += "；输入峰值过高，需降低增益并重新校准后重测"
    return {
        "nc_estimate": numeric_nc,
        "target_nc": target,
        "meets_target": numeric_nc <= target if numeric_nc is not None and valid_floor else None,
        "nc_status": status,
        "rms_level": level_value(levels.get("rmsLevel")),
        "rms_unit": data["unit"],
        "peak_dbfs": peak,
        "quality_ok": quality_ok,
        "note": "NC 取自 REW 的倍频程评级；这份报告不构成标准符合性认证。",
    }


def ir_metrics(samples, fs, start_time=0):
    x = np.asarray(samples, float)
    if x.ndim != 1 or len(x) < 64 or not np.all(np.isfinite(x)) or np.max(np.abs(x)) == 0:
        raise ValueError("IR 为空、非有限或全零。")
    if not np.isfinite(fs) or fs < 8000:
        raise ValueError("IR 采样率无效。")
    peak = int(np.argmax(np.abs(x)))
    tail = x[peak:]
    energy = np.cumsum(tail[::-1] ** 2)[::-1]
    edc = 10 * np.log10(np.maximum(energy / energy[0], 1e-15))
    a, b = int(fs * .001), min(len(tail), int(fs * .05))
    reflection = 20 * np.log10(max(np.max(np.abs(tail[a:b])), 1e-15) / abs(x[peak])) if b > a else None
    bands = []
    for centre in (500, 1000, 2000, 4000):
        if centre * np.sqrt(2) >= fs / 2 or len(tail) < fs * .15:
            continue
        sos = signal.butter(4, [centre / np.sqrt(2), centre * np.sqrt(2)],
                            btype="bandpass", fs=fs, output="sos")
        y = signal.sosfilt(sos, tail)
        power = y ** 2
        noise = float(np.mean(power[-max(32, len(y) // 10):]))
        integrated = np.cumsum(power[::-1])[::-1]
        # Noise subtraction is used only for the fit; raw EDC stays available in the report.
        corrected = integrated - noise * np.arange(len(y), 0, -1)
        if corrected[0] <= 0:
            continue
        decay = 10 * np.log10(np.maximum(corrected / corrected[0], 1e-15))
        record = {"centre_hz": centre}
        for label, lo, hi, scale in (("edt", 0, -10, 6), ("t20", -5, -25, 3)):
            indices = np.flatnonzero((decay <= lo) & (decay >= hi))
            value, correlation = None, None
            if len(indices) >= 10 and decay[-1] < hi:
                # Require a contiguous fit region with enough signal above measured tail noise.
                first, last = int(indices[0]), int(indices[-1])
                endpoint_power = np.mean(power[max(first, last - int(.01 * fs)):last + 1])
                if last > first and last < len(y) - .05 * fs and endpoint_power > noise * 10:
                    t = np.arange(first, last + 1) / fs
                    slope, intercept = np.polyfit(t, decay[first:last + 1], 1)
                    predicted = slope * t + intercept
                    variance = np.sum((decay[first:last + 1] - np.mean(decay[first:last + 1])) ** 2)
                    correlation = float(1 - np.sum((decay[first:last + 1] - predicted) ** 2) / variance) if variance else 0
                    estimate = -60 / slope if slope < 0 else 0
                    if correlation >= .98 and 0.02 <= estimate <= 5:
                        value = float(estimate)
            record[label + "_seconds"] = value
            record[label + "_r_squared"] = correlation
        bands.append(record)
    return {
        "peak_time_seconds": float(start_time + peak / fs),
        "peak_index": peak,
        "tail_duration_seconds": len(tail) / fs,
        "relative_peak_1_50ms_db": float(reflection) if reflection is not None else None,
        "bands": bands,
        "note": "相对 IR 最大峰定位；未自动证明该峰就是直达声。EDT/T20 是筛选后的工程估计，非 ISO 验收；低频用衰减图判断。",
    }, edc


def peaking_sos(frequency, gain_db, q, fs):
    """RBJ peaking EQ; conventional Q, with unity gain outside the affected band."""
    amplitude = 10 ** (gain_db / 40)
    omega = 2 * np.pi * frequency / fs
    alpha = np.sin(omega) / (2 * q)
    b = np.array([1 + alpha * amplitude, -2 * np.cos(omega), 1 - alpha * amplitude])
    a = np.array([1 + alpha / amplitude, -2 * np.cos(omega), 1 - alpha / amplitude])
    return np.r_[b / a[0], a / a[0]][None, :]


def filter_response(filters, freq, fs):
    response = np.zeros(len(freq))
    for eq in filters:
        _, h = signal.sosfreqz(peaking_sos(eq["frequency_hz"], eq["gain_db"], eq["q"], fs), worN=freq, fs=fs)
        response += 20 * np.log10(np.maximum(np.abs(h), 1e-15))
    return response


def aggregate(records, eq):
    low, high = min(eq["min_hz"], eq["reference_band_hz"][0]), max(eq["max_hz"], eq["reference_band_hz"][1])
    if not records:
        raise ValueError("没有有效扫频。")
    curves = [valid_curve(r["frequency_hz"], r["magnitude_db"], low, high) for r in records]
    start, end = max(f[0] for f, _ in curves), min(f[-1] for f, _ in curves)
    grid = start * 2 ** (np.arange(int(np.log2(end / start) * 48) + 1) / 48)
    ref = (grid >= eq["reference_band_hz"][0]) & (grid <= eq["reference_band_hz"][1])
    if np.sum(ref) < 8:
        raise ValueError("参考频带覆盖不足，不能生成 EQ。")
    sampled = np.array([np.interp(np.log(grid), np.log(f), m) for f, m in curves])
    # Keep absolute levels for traceability, normalise only the EQ view.
    reference_levels = np.median(sampled[:, ref], axis=1)
    shapes = sampled - reference_levels[:, None]
    mean = 10 * np.log10(np.mean(10 ** (shapes / 10), axis=0))
    target = eq["target_tilt_db_per_octave"] * np.log2(grid / 1000)
    target -= np.median(target[ref])
    return grid, mean, target, shapes, reference_levels


def repeat_quality(records, eq):
    problems = []
    for point in sorted({r["point"] for r in records}):
        group = [r for r in records if r["point"] == point]
        if len(group) < 2:
            problems.append(f"{point}: 缺少重复扫频")
            continue
        _, _, _, shapes, levels = aggregate(group, eq)
        delta = float(np.max(np.ptp(shapes, axis=0)))
        level_delta = float(np.ptp(levels))
        if delta > 3 or level_delta > 1:
            problems.append(f"{point}: 重复性不足（谱形最大差 {delta:.1f} dB，参考电平差 {level_delta:.1f} dB）")
    return problems


def eq_suggestion(records, eq, fs=48000):
    freq, measured, target, shapes, levels = aggregate(records, eq)
    band = (freq >= eq["min_hz"]) & (freq <= eq["max_hz"])
    if np.sum(band) < 8:
        raise ValueError("EQ 频带内有效数据不足。")
    filters = []
    residual = measured - target
    for _ in range(eq["max_filters"]):
        smooth = ndimage.gaussian_filter1d(residual, 1.5)
        candidates, _ = signal.find_peaks(smooth)
        candidates = [i for i in candidates if band[i] and smooth[i] >= eq["min_peak_db"]
                      and np.min(shapes[:, i] - target[i] + filter_response(filters, freq[i:i+1], fs)[0]) >= eq["min_peak_db"] / 2
                      and all(abs(np.log2(freq[i] / p["frequency_hz"])) > 1 / 6 for p in filters)]
        if not candidates:
            break
        index = max(candidates, key=lambda i: smooth[i])
        widths = signal.peak_widths(smooth, [index], rel_height=.5)
        left = np.interp(widths[2][0], np.arange(len(freq)), freq)
        right = np.interp(widths[3][0], np.arange(len(freq)), freq)
        q = float(np.clip(freq[index] / max(right - left, 1), eq["min_q"], eq["max_q"]))
        candidate = {"type": "PK", "frequency_hz": round(float(freq[index]), 1),
                     "gain_db": round(-min(eq["max_cut_db"], float(smooth[index]) * .8), 1), "q": round(q, 2)}
        response = filter_response([*filters, candidate], freq, fs)
        proposal = measured + response - target
        if np.min(response) < -1.5 * eq["max_cut_db"] or np.mean(proposal[band] ** 2) >= np.mean(residual[band] ** 2):
            break
        filters.append(candidate)
        residual = proposal
    # Reuse actual rew-iqc limit-mask evaluation with an explicitly user-defined relative target.
    mask = LimitMask("User relative target (not a room standard)", "1",
                     freq, target + eq["tolerance_db"], target - eq["tolerance_db"],
                     freq_range=(eq["min_hz"], eq["max_hz"]))
    passed, details = mask.check_magnitude(freq, measured)
    return {"filters": filters, "frequency_hz": freq.tolist(), "measured_relative_db": measured.tolist(),
            "target_relative_db": target.tolist(), "predicted_relative_db": (target + residual).tolist(),
            "reference_levels_rew_db": levels.tolist(),
            "before_rmse_db": float(np.sqrt(np.mean((measured[band] - target[band]) ** 2))),
            "predicted_rmse_db": float(np.sqrt(np.mean(residual[band] ** 2))),
            "iqc_relative_target": {"passed": passed, **details},
            "sample_rate": fs, "points": sorted({r["point"] for r in records}),
            "note": "削减型 PEQ，仅处理各测点共同的低频峰；预测曲线不是实测复测。Q 为 RBJ 约定，请在 DSP 中核对并复测。"}
