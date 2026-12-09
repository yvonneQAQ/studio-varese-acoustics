"""HTTP contract tests using REW's documented UUID, array and RTA message shapes.

The server never accesses audio devices. It models stale measurements and Pro denial
as well as a complete before/after run through the *real* vendored rew-iqc client.
"""
import base64
import contextlib
import copy
import io
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlparse, parse_qs

import numpy as np
import requests

from studio_runner.rew import MeasurementError, StudioREW
from studio_runner.workflow import ROOT, capture, load_config, new_session, read_session


def encoded(values):
    return base64.b64encode(np.asarray(values, dtype=">f4").tobytes()).decode()


class RewFixture:
    def __init__(self):
        self.rta = {"mode": "RTA 1/3 octave", "averaging": "None", "stopAt": True, "adjustRTALevels": True}
        self.original_rta = copy.deepcopy(self.rta)
        self.running = False
        self.output = "L"
        self.level = {"value": -25, "unit": "dBFS"}
        self.sweep = {"startFrequency": 80, "endFrequency": 16000, "length": "256k", "fillSilenceWithDither": False}
        self.measurements = {"1": {"uuid": "previously-loaded", "title": "Old measurement"}}
        self.deny_pro = False
        self.no_new_measurement = False
        self.object_audio_values = False
        self.trace = []
        f = 20 * 2 ** (np.arange(480) / 48)
        m = 75 + 8 * np.exp(-.5 * (np.log2(f / 115) / .13) ** 2)
        self.fr = {"startFreq": 20, "ppo": 48, "magnitude": encoded(m), "phase": encoded(np.zeros(len(f)))}
        x = np.zeros(48000); x[0] = 1
        t = np.arange(48000) / 48000
        x += .01 * np.random.default_rng(25).normal(size=len(x)) * np.exp(-np.log(1000) * t / .3)
        self.ir = {"startTime": -.01, "sampleRate": 48000, "sampleInterval": 1 / 48000,
                   "timingReference": "None", "unit": "Percent", "data": encoded(x)}


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        state = self.state = RewFixture()

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def send(self, data, status=200):
                payload = json.dumps(data).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def do_GET(self):
                parsed = urlparse(self.path)
                path, query = parsed.path, parse_qs(parsed.query)
                state.trace.append(("GET", path, query))
                values = {
                    "/application/commands": ["Save all measurements"], "/application/warnings": [],
                    "/audio/status": {"enabled": True, "ready": True}, "/audio/driver": "Java", "/audio/samplerate": 48000,
                    "/audio/input-cal": {"currentInputSelection": "DM3 IN 16", "calDataAllInputs": {"calFilePath": ""}},
                    "/audio/java/input-device": "Yamaha DM3", "/audio/java/output-device": "Yamaha DM3",
                    "/audio/java/input-channel": 16, "/audio/java/output-channel": state.output,
                    "/audio/java/output-channel-mapping": [{"channel": 1}, {"channel": 2}],
                    "/audio/java/output-channels": ["L", "R", "L+R"], "/measure/commands": ["SPL", "Cancel"],
                    "/measure/level": state.level, "/measure/sweep/configuration": state.sweep,
                    "/measurements": state.measurements,
                    "/rta/configuration": state.rta,
                    "/rta/configuration/modes": ["Spectrum", "RTA 1/1 octave", "RTA 1/3 octave"],
                    "/rta/configuration/averaging-choices": ["None", "4", "Forever"],
                    "/rta/status": {"enabled": True, "running": state.running},
                }
                if state.object_audio_values:
                    for key, field in (("/audio/driver", "driver"),
                                       ("/audio/java/input-device", "device"),
                                       ("/audio/java/output-device", "device"),
                                       ("/audio/java/output-channel", "channel")):
                        values[key] = {field: values[key]}
                if path in values:
                    return self.send(values[path])
                if path == "/rta/captured-data":
                    unit = query.get("unit", ["SPL"])[0]
                    return self.send({"unit": unit, "startFreq": 15.625, "ppo": 1,
                                      "nanotime": 1000000, "totalSamplesProcessed": 48000,
                                      "magnitude": encoded(np.linspace(-50, -100, 12) if unit == "dBFS" else np.linspace(60, 10, 12))})
                if path == "/rta/levels":
                    unit = query.get("unit", ["SPL"])[0]
                    return self.send([{"rmsLevel": {"value": -65 if unit == "dBFS" else 25, "unit": unit},
                                       "peakLevel": {"value": -50 if unit == "dBFS" else 40, "unit": unit}, "NC": 20}])
                if path.endswith("/frequency-response"):
                    return self.send(state.fr)
                if path.endswith("/impulse-response"):
                    return self.send(state.ir)
                if path.startswith("/measurements/"):
                    return self.send({"uuid": path.split("/")[2], "sampleRate": 48000, "title": "New sweep"})
                self.send({"error": f"Unknown fixture path {path}"}, 404)

            def do_POST(self):
                path = urlparse(self.path).path
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                state.trace.append(("POST", path, payload))
                if path == "/measure/command" and payload["command"] == "SPL":
                    if state.deny_pro:
                        return self.send({"message": "Pro license required"}, 403)
                    if not state.no_new_measurement:
                        i = len(state.measurements) + 1
                        state.measurements[str(i)] = {"uuid": f"new-{i}", "title": "New sweep"}
                elif path == "/rta/command":
                    if payload["command"] == "Start": state.running = True
                    if payload["command"] == "Stop": state.running = False
                elif path == "/rta/configuration":
                    state.rta.update(payload)
                elif path == "/measure/level":
                    state.level = payload
                elif path == "/measure/sweep/configuration":
                    state.sweep.update(payload)
                elif path == "/audio/java/output-channel":
                    if state.object_audio_values and not isinstance(payload, dict):
                        return self.send({"error": "Expected channel object"}, 400)
                    state.output = payload["channel"] if isinstance(payload, dict) else payload
                elif path not in ("/generator/command", "/measure/command"):
                    return self.send({"error": "Unexpected POST"}, 400)
                self.send({"message": "Accepted"})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.client = StudioREW(self.url)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def test_real_upstream_client_decodes_big_endian_arrays(self):
        f, m, phase = self.client.get_frequency_response("previously-loaded")
        self.assertAlmostEqual(f[48], 40)
        self.assertEqual(len(m), 480)
        self.assertEqual(len(phase), 480)
        self.assertGreater(np.max(m), 82)
        self.assertTrue(self.client.__class__.__mro__[1].__module__.endswith("_vendor.rew_iqc"))
        ir, rate, start_time, raw = self.client.get_ir("previously-loaded")
        self.assertAlmostEqual(ir[0], .01, delta=.001)
        self.assertEqual(rate, 48000)
        self.assertEqual(start_time, -.01)
        self.assertIn("Percent / 100", raw["runnerConversion"])

    def test_new_sweep_uses_new_uuid_and_refuses_stale_on_timeout(self):
        self.assertEqual(self.client.new_sweep(1), "new-2")
        self.state.no_new_measurement = True
        with self.assertRaises(MeasurementError):
            self.client.new_sweep(.05)

    def test_pro_denial_is_not_silently_converted_to_old_data(self):
        self.state.deny_pro = True
        with self.assertRaises(requests.HTTPError):
            self.client.new_sweep(1)
        self.assertEqual(len(self.state.measurements), 1)

    def test_noise_restarts_averaging_and_restores_config(self):
        data = self.client.noise(.05, False, progress=lambda *_: None)
        self.assertEqual(data["unit"], "dBFS")
        self.assertIsNone(data["spl_db"])
        self.assertEqual(self.state.rta, self.state.original_rta)
        self.assertFalse(self.state.running)
        posts = [(p, data) for method, p, data in self.state.trace if method == "POST"]
        self.assertIn(("/rta/command", {"command": "Reset averaging"}), posts)
        self.assertFalse(any(path == "/measure/command" for path, _ in posts))

    def test_noise_restores_config_after_bad_data(self):
        with patch("studio_runner.rew.decode_response", side_effect=MeasurementError("No data")):
            with self.assertRaises(MeasurementError):
                self.client.noise(.05, False, progress=lambda *_: None)
        self.assertEqual(self.state.rta, self.state.original_rta)
        self.assertFalse(self.state.running)

    def test_complete_before_after_protocol_and_restoration(self):
        cfg = load_config(ROOT / "config.example.json")
        cfg["api_url"] = self.url
        cfg["noise_seconds"] = 1
        with tempfile.TemporaryDirectory() as directory, patch("studio_runner.workflow.prompt"), contextlib.redirect_stdout(io.StringIO()):
            folder, session = new_session(Path(directory) / "session", cfg)
            capture(folder, session, "before")
            capture(folder, session, "after", eq_note="No EQ applied in protocol fixture")
            _, disk = read_session(folder)
            self.assertTrue(disk["stages"]["before"]["complete"])
            self.assertTrue(disk["stages"]["after"]["complete"])
            self.assertEqual(len(disk["stages"]["before"]["measurements"]), 4)
            self.assertEqual(len(disk["stages"]["after"]["measurements"]), 4)
            self.assertTrue(disk["comparison"]["available"])
            self.assertIsNone(disk["stages"]["before"]["noise"]["analysis"]["meets_target"])
            self.assertTrue((folder / "report.html").exists())
            with self.assertRaises(MeasurementError):
                capture(folder, session, "after", eq_note="would overwrite")
        self.assertEqual(self.state.level, {"value": -25, "unit": "dBFS"})
        self.assertEqual(self.state.sweep["startFrequency"], 80)
        self.assertEqual(self.state.rta, self.state.original_rta)
        self.assertEqual(self.state.output, "L")

    def test_failed_live_sweep_leaves_noise_partial_report_and_restores(self):
        cfg = load_config(ROOT / "config.example.json")
        cfg.update(api_url=self.url, noise_seconds=1)
        self.state.deny_pro = True
        with tempfile.TemporaryDirectory() as directory, patch("studio_runner.workflow.prompt"), contextlib.redirect_stdout(io.StringIO()):
            folder, session = new_session(Path(directory) / "failed", cfg)
            with self.assertRaises(requests.HTTPError):
                capture(folder, session, "before")
            _, disk = read_session(folder)
            self.assertFalse(disk["stages"]["before"]["complete"])
            self.assertTrue(disk["stages"]["before"]["noise"])
            self.assertFalse(disk["eq"])
            self.assertTrue((folder / "report.html").exists())
        self.assertEqual(self.state.level["value"], -25)
        self.assertFalse(self.state.running)

    def test_multiple_output_is_rejected(self):
        with self.assertRaises(MeasurementError):
            self.client.set_output("L+R")

    def test_current_rew_audio_objects_are_recognised_and_preserved(self):
        self.state.object_audio_values = True
        self.client.check_hardware("DM3")
        snapshot = self.client.snapshot()
        self.assertTrue(snapshot["/audio/status"]["ready"])
        self.assertEqual(snapshot["/audio/driver"], {"driver": "Java"})
        self.client.set_output("R")
        self.assertEqual(self.state.output, "R")
        self.assertIn(("POST", "/audio/java/output-channel", {"channel": "R"}), self.state.trace)


if __name__ == "__main__":
    unittest.main()
