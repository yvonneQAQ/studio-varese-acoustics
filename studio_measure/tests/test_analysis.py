import copy
import tempfile
import unittest
from pathlib import Path

import numpy as np

from studio_runner.analysis import (eq_suggestion, filter_response, ir_metrics,
                                    noise_metrics, valid_curve)
from studio_runner.workflow import ROOT, demo, load_config, read_session


class AcousticsTests(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config(ROOT / "config.example.json")
        self.eq = self.cfg["eq"]
        self.freq = 20 * 2 ** (np.arange(480) / 48)

    def records(self, magnitude):
        return [{"point": "P1", "frequency_hz": self.freq.tolist(), "magnitude_db": magnitude.tolist()},
                {"point": "P2", "frequency_hz": self.freq.tolist(), "magnitude_db": (magnitude + .3).tolist()}]

    def test_rbj_centre_gain_and_cut_only(self):
        f = np.array([30., 115., 1000.])
        response = filter_response([{"frequency_hz": 115, "gain_db": -6, "q": 3}], f, 48000)
        self.assertAlmostEqual(response[1], -6, places=7)
        self.assertTrue(np.all(response <= 1e-8))

    def test_peaks_are_cut_and_null_is_not_boosted(self):
        magnitude = 75 + 8 * np.exp(-.5 * (np.log2(self.freq / 115) / .13) ** 2)
        magnitude -= 12 * np.exp(-.5 * (np.log2(self.freq / 65) / .06) ** 2)
        result = eq_suggestion(self.records(magnitude), self.eq)
        self.assertTrue(result["filters"])
        for item in result["filters"]:
            self.assertLess(item["gain_db"], 0)
            self.assertGreaterEqual(item["gain_db"], -6)
            self.assertTrue(60 <= item["frequency_hz"] <= 300)
        self.assertLess(result["predicted_rmse_db"], result["before_rmse_db"])
        self.assertFalse(result["iqc_relative_target"]["passed"])

    def test_flat_response_has_no_filters_and_passes_user_mask(self):
        result = eq_suggestion(self.records(np.full(len(self.freq), 75.)), self.eq)
        self.assertEqual(result["filters"], [])
        self.assertTrue(result["iqc_relative_target"]["passed"])
        self.assertGreater(result["iqc_relative_target"]["points_evaluated"], 50)

    def test_empty_nonfinite_and_missing_band_fail(self):
        with self.assertRaises(ValueError):
            valid_curve([], [])
        bad = np.ones(len(self.freq)); bad[8] = np.nan
        with self.assertRaises(ValueError):
            eq_suggestion(self.records(bad), self.eq)
        short = self.records(np.ones(len(self.freq)))
        for record in short:
            record["frequency_hz"] = record["frequency_hz"][:100]
            record["magnitude_db"] = record["magnitude_db"][:100]
        with self.assertRaises(ValueError):
            eq_suggestion(short, self.eq)

    def test_unshared_peak_is_not_corrected(self):
        peak = 8 * np.exp(-.5 * (np.log2(self.freq / 115) / .13) ** 2)
        records = self.records(np.full(len(self.freq), 75.))
        records[0]["magnitude_db"] = (75 + peak).tolist()
        self.assertEqual(eq_suggestion(records, self.eq)["filters"], [])

    def test_ir_known_decay_and_invalid_ir(self):
        fs = 48000
        rng = np.random.default_rng(100)
        t = np.arange(fs) / fs
        x = rng.normal(size=fs) * np.exp(-np.log(1000) * t / .3)
        metrics, edc = ir_metrics(x, fs)
        estimates = [b["t20_seconds"] for b in metrics["bands"] if b["t20_seconds"] is not None]
        self.assertTrue(estimates)
        self.assertAlmostEqual(float(np.median(estimates)), .3, delta=.08)
        self.assertAlmostEqual(edc[0], 0)
        with self.assertRaises(ValueError):
            ir_metrics(np.zeros(1000), fs)
        short, _ = ir_metrics(x[:2000], fs)
        self.assertEqual(short["bands"], [])

    def test_nc_requires_real_calibration_and_noise_floor_verification(self):
        data = {"frequency_hz": (15.625 * 2 ** np.arange(12)).tolist(), "dbfs": [-80] * 12,
                "unit": "dBFS", "rew_levels": {"NC": 15}, "levels_dbfs": {"peakLevel": {"value": -60}}}
        cal = copy.deepcopy(self.cfg["calibration"])
        self.assertIsNone(noise_metrics(data, cal)["nc_estimate"])
        cal.update(spl_verified=True, spl_reference="calibrated reference, fixed gain")
        self.assertEqual(noise_metrics(data, cal)["nc_estimate"], 15)
        self.assertIsNone(noise_metrics(data, cal)["meets_target"])
        cal["noise_floor_verified"] = True
        self.assertTrue(noise_metrics(data, cal)["meets_target"])
        data["rew_levels"]["NC"] = 25
        self.assertFalse(noise_metrics(data, cal)["meets_target"])
        data["rew_levels"]["NC"] = 15
        data["levels_dbfs"]["peakLevel"]["value"] = -.1
        self.assertIsNone(noise_metrics(data, cal)["meets_target"])

    def test_demo_has_real_filter_retest_math_and_no_nc_claim(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = demo(Path(directory) / "demo", self.cfg)
            _, session = read_session(folder)
            self.assertTrue(session["demo"])
            self.assertTrue(session["comparison"]["available"])
            for item in session["comparison"]["speakers"].values():
                self.assertGreater(item["improvement_db"], 0)
            self.assertIsNone(session["stages"]["before"]["noise"]["analysis"]["nc_estimate"])
            report = (folder / "report.html").read_text()
            self.assertIn("模拟数据 DEMO", report)
            for stage in session["stages"].values():
                for record in stage["measurements"]:
                    self.assertTrue((folder / record["npz"]).is_file())
                    self.assertTrue((folder / record["ir_wav"]).is_file())
            with self.assertRaises(ValueError):
                demo(folder, self.cfg)


if __name__ == "__main__":
    unittest.main()
