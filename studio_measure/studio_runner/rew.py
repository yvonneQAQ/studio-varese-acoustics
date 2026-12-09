"""REW adapter. Transport and FR decoding are the original rew-iqc REWClient."""
from __future__ import annotations

import time
from urllib.parse import urlparse

import numpy as np
import requests

from ._vendor.rew_iqc import REWClient


class MeasurementError(RuntimeError):
    pass


def choices(value):
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        for key in ("validValues", "values", "choices", "commands"):
            if isinstance(value.get(key), list):
                return value[key]
    raise MeasurementError(f"无法识别 API 选项：{value!r}")


def decode_response(data):
    magnitude = data.get("magnitude", data.get("magnitudes", ""))
    values = REWClient._decode_base64_floats(magnitude).astype(float)
    if not len(values):
        raise MeasurementError("REW 返回空频谱，未生成有效测量。")
    start = float(data["startFreq"])
    if data.get("ppo"):
        frequencies = start * 2.0 ** (np.arange(len(values)) / float(data["ppo"]))
    elif data.get("freqStep"):
        frequencies = start + np.arange(len(values)) * float(data["freqStep"])
    else:
        raise MeasurementError("REW 频谱缺少 ppo 或 freqStep，不能猜测频率轴。")
    return frequencies, values


class StudioREW(REWClient):
    def __init__(self, base_url="http://127.0.0.1:4735", timeout=10):
        parsed = urlparse(base_url)
        if parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1", "localhost", "::1"):
            raise MeasurementError("本工具只连接本机 REW API。")
        super().__init__(base_url, timeout)
        self.session.trust_env = False

    def put(self, path, data):
        response = self.session.put(self.base + path, json=data, timeout=self.timeout)
        response.raise_for_status()
        return response.json() if response.content else None

    def snapshot(self):
        result = {}
        for path in ("/audio/status", "/audio/driver", "/audio/samplerate", "/audio/input-cal",
                     "/audio/java/input-device", "/audio/java/output-device",
                     "/audio/java/input-channel", "/audio/java/output-channel",
                     "/audio/java/output-channel-mapping", "/measure/level",
                     "/measure/sweep/configuration", "/rta/configuration"):
            try:
                result[path] = self._get(path)
            except requests.RequestException as error:
                result[path] = {"unavailable": str(error)}
        return result

    def check_hardware(self, token):
        driver = self._get("/audio/driver")
        if isinstance(driver, dict):
            driver = driver.get("driver")
        if driver != "Java":
            raise MeasurementError("第一版支持 macOS/Java 音频驱动；请在 REW 选 Java 与 DM3。")
        for direction in ("input", "output"):
            device = self._get(f"/audio/java/{direction}-device")
            if isinstance(device, dict):
                device = device.get("device")
            if not isinstance(device, str) or token.casefold() not in device.casefold():
                raise MeasurementError(f"REW {direction} device 为 {device!r}；请显式选择 DM3，避免使用电脑默认设备。")
        commands = choices(self._get("/measure/commands"))
        if "SPL" not in commands:
            raise MeasurementError("当前 API 不提供 SPL 扫频命令，请检查 REW 版本和 Pro 授权。")

    def stop_audio(self):
        for path in ("/generator/command", "/rta/command"):
            try:
                self._post(path, {"command": "Stop"})
            except requests.RequestException:
                pass

    def set_output(self, output):
        allowed = choices(self._get("/audio/java/output-channels"))
        if output not in allowed or "+" in output:
            raise MeasurementError(f"输出通道 {output!r} 不可用或同时驱动多声道；当前选项：{allowed}")
        current = self._get("/audio/java/output-channel")
        self._post("/audio/java/output-channel", {"channel": output} if isinstance(current, dict) else output)

    def configure_sweep(self, cfg):
        self._post("/measure/level", {"value": cfg["level_dbfs"], "unit": "dBFS"})
        # Keep the user's tested sweep length and timing reference.
        self._post("/measure/sweep/configuration", {
            "startFrequency": cfg["start_hz"], "endFrequency": cfg["end_hz"],
            "fillSilenceWithDither": False,
        })

    def new_sweep(self, timeout=120):
        """Use UUID set differences; never silently accept an old selected measurement."""
        before = {v["uuid"] for v in self.list_measurements().values()}
        started = time.monotonic()
        self._post("/measure/command", {"command": "SPL"})
        while time.monotonic() - started < timeout:
            current = self.list_measurements()
            created = {v["uuid"] for v in current.values()} - before
            if len(created) > 1:
                raise MeasurementError("一次扫频生成多个 UUID；请关闭 REW 多输入/顺序多声道测量后重试。")
            if created:
                return created.pop()
            time.sleep(0.25)
        raise MeasurementError("扫频超时，未读取任何旧测量；请检查 REW 弹窗、输入及 Pro 授权。")

    def get_ir(self, identifier):
        raw = self._get(f"/measurements/{identifier}/impulse-response", normalised="false")
        samples = self._decode_base64_floats(raw.get("data", "")).astype(float)
        if len(samples) < 64 or not np.all(np.isfinite(samples)):
            raise MeasurementError("REW 未返回有效的线性 IR。")
        unit = str(raw.get("unit", "Percent"))
        if "db" in unit.lower():
            raise MeasurementError("IR 返回了对数值，不能用来分析有符号脉冲响应。")
        if unit.casefold() in ("percent", "%"):
            samples = samples / 100.0
            raw = {**raw, "runnerConversion": "Percent / 100 -> linear fraction; no extra normalisation"}
        rate = raw.get("sampleRate") or (1 / float(raw["sampleInterval"]))
        return samples, float(rate), float(raw.get("startTime", 0)), raw

    def noise(self, seconds, calibrated, progress=print):
        """True power averaging in REW, with a new averaging window for every capture."""
        old = self._get("/rta/configuration")
        modes = choices(self._get("/rta/configuration/modes"))
        modes = [m for m in modes if "1/1" in m and "1/12" not in m and "1/16" not in m]
        averages = choices(self._get("/rta/configuration/averaging-choices"))
        forever = next((v for v in averages if v.casefold() == "forever"), None)
        if len(modes) != 1 or not forever:
            raise MeasurementError("当前 REW 未提供 1/1 octave 与 Forever 平均选项，不能可靠自动采集底噪。")
        self.stop_audio()
        try:
            self._post("/rta/configuration", {"mode": modes[0], "averaging": forever,
                       "stopAt": False, "adjustRTALevels": False})
            self._post("/rta/command", {"command": "Reset averaging"})
            self._post("/rta/command", {"command": "Start"})
            # Wait for capture to actually start, not just HTTP acceptance.
            deadline = time.monotonic() + 10
            while not self._get("/rta/status").get("running"):
                if time.monotonic() > deadline:
                    raise MeasurementError("RTA 未启动，请检查输入设备。")
                time.sleep(0.2)
            start = time.monotonic()
            last_notice = -10
            while time.monotonic() - start < seconds:
                if not self._get("/rta/status").get("running"):
                    raise MeasurementError("RTA 提前停止，这段噪声不能作为完整采样。")
                elapsed = time.monotonic() - start
                if elapsed - last_notice >= 10:
                    progress(f"  noise {int(elapsed)}/{seconds:g} s")
                    last_notice = elapsed
                time.sleep(min(0.5, max(0.01, seconds - elapsed)))
            self._post("/rta/command", {"command": "Stop"})
            relative = self._get("/rta/captured-data", unit="dBFS")
            freq, dbfs = decode_response(relative)
            if relative.get("ppo") != 1 or len(freq) < 8:
                raise MeasurementError("噪声频谱不是有效的完整倍频程数据。")
            raw_levels = self._get("/rta/levels", unit="dBFS")
            levels = self._get("/rta/levels", unit="SPL") if calibrated else raw_levels
            if not isinstance(levels, list) or len(levels) != 1:
                raise MeasurementError("噪声采集需为单输入；请关闭 REW 多输入捕获。")
            absolute = self._get("/rta/captured-data", unit="SPL") if calibrated else None
            return {"frequency_hz": freq.tolist(), "dbfs": dbfs.tolist(),
                    "spl_db": decode_response(absolute)[1].tolist() if absolute else None,
                    "rew_levels": levels[0], "levels_dbfs": raw_levels[0], "raw_dbfs": relative, "raw_spl": absolute,
                    "duration_seconds": seconds, "unit": "SPL" if calibrated else "dBFS"}
        finally:
            try:
                self._post("/rta/command", {"command": "Stop"})
            finally:
                self._post("/rta/configuration", old)

    def restore(self, snapshot):
        failures = []
        for path in ("/audio/java/output-channel", "/measure/level", "/measure/sweep/configuration"):
            value = snapshot.get(path)
            if value is None or (isinstance(value, dict) and "unavailable" in value):
                continue
            try:
                self._post(path, value)
            except requests.RequestException as error:
                failures.append(f"{path}: {error}")
        return failures
