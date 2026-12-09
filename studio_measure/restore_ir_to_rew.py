"""Restore the archived 34 linear IRs through the documented local REW API.

This imports saved data only. It never starts the generator or a measurement.
Existing measurements with the exact expected titles can be resumed, while
unrelated measurements cause the script to stop before importing or saving.
"""

from pathlib import Path
from datetime import datetime
import base64
import csv
import hashlib
import json

import numpy as np
import requests


ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "output/studio_rir_six_positions_2026-12-07"
OUT = ROOT / "output/rew_ir_restore_2026-12-09"
DEST = OUT / "Studio_Varese_All_34_IR_2026-12-07_restored_2026-12-09.mdat"
BASE = "http://127.0.0.1:4735"
SESSION = requests.Session()
SESSION.trust_env = False


def request(method, path, payload=None, **kwargs):
    response = SESSION.request(method, BASE + path, json=payload, timeout=40, **kwargs)
    response.raise_for_status()
    return response.json() if response.content else None


def inventory():
    return request("GET", "/measurements")


def title(row):
    return f"{row['source']}_{row['point']}_rep{int(row['repeat_in_group']):02d}"


rows = list(csv.DictReader((DATA / "measurement_register.csv").open()))
assert len(rows) == 34 and len({row["uuid"] for row in rows}) == 34
expected = {title(row) for row in rows}
current = inventory()
assert len(current) == len({m["title"] for m in current.values()}), "Duplicate titles in current window"
assert {m["title"] for m in current.values()} <= expected, "Unrelated measurements in current API window"
assert not DEST.exists(), f"Destination already exists; refusing to overwrite {DEST}"

blocking_before = request("GET", "/application/blocking")
request("POST", "/application/blocking", True)
manifest = []
colors = [0x0072B2, 0xD55E00, 0x009E73, 0xCC79A7, 0xE69F00, 0x56B4E9]

try:
    for i, row in enumerate(rows, 1):
        npz = DATA / row["raw_npz"]
        assert hashlib.sha256(npz.read_bytes()).hexdigest() == row["npz_sha256"]
        z = np.load(npz)
        meta = json.loads(npz.with_name(npz.stem + "_metadata.json").read_text())
        original = meta["measurement"]
        name = title(row)
        current_by_title = {m["title"]: m for m in inventory().values()}
        if name not in current_by_title:
            payload = {
                "identifier": name,
                "startTime": float(z["start_time"]),
                "sampleRate": float(z["sample_rate"]),
                "splOffset": original["splOffsetdB"],
                "applyCal": False,
                "data": base64.b64encode(np.asarray(z["ir"], dtype=">f4").tobytes()).decode(),
            }
            request("POST", "/import/impulse-response-data", payload)
            current_by_title = {m["title"]: m for m in inventory().values()}
        restored = current_by_title[name]
        uid = restored["uuid"]
        notes = (
            "Restored from saved linear IR on 2026-12-09; no new acoustic measurement.\n"
            f"Source/receiver/repeat: {name}\n"
            f"Original capture: {row['date_local']} America/Los_Angeles\n"
            f"Original REW UUID: {row['uuid']}\n"
            f"Original source file: {row['raw_npz']}\n"
            f"Original capture SNR reported by REW: {row['snr_db']} dB\n"
            f"Primary latest-two analysis record: {row['primary_latest_two']}\n"
            f"DM3 USB input 9; source USB output {1 if row['source'] == 'S1' else 4}.\n"
            "Microphone orientation protocol: fixed front-wall facing, intended omni (not independently verified).\n"
            f"Original rate: {float(z['sample_rate']):g} Hz; {len(z['ir'])} samples; "
            f"start time: {float(z['start_time']):.15g} s.\n"
            f"Original SPL data offset retained: {original['splOffsetdB']:.15g} dB. "
            "SPL is phone-referenced and provisional.\n"
            "No normalization, filtering, EQ, or resampling was applied to the archived IR samples.\n"
            "No timing reference; no mic/soundcard FR calibration.\n"
            "REW's displayed date and UUID are restoration identifiers. Original identifiers are above.\n"
            "This is an IR reconstruction. Original sweep distortion data and all native capture settings "
            "cannot be reconstructed from IR alone; original FR CSV and metadata remain in the archive."
        )
        if row["source"] == "S1" and row["point"] == "P5":
            notes += "\nS1-P5 repeatability recheck was deferred; treat small spectral details cautiously."
        request("PUT", f"/measurements/{uid}", {
            "title": name, "notes": notes,
            "colour": colors[int(row["point"][1:]) - 1], "onOverlay": True,
        })
        ir = request("GET", f"/measurements/{uid}/impulse-response",
                     params={"normalised": "false", "windowed": "false"})
        recovered = np.frombuffer(base64.b64decode(ir["data"]), dtype=">f4").astype(float)
        assert ir["unit"].lower() == "percent"
        recovered /= 100.0
        original_ir = np.asarray(z["ir"], float)
        assert len(recovered) == len(original_ir) == 131072
        error = float(np.max(np.abs(recovered - original_ir)))
        assert error < 1e-7, (name, error)
        assert float(ir["sampleRate"]) == float(z["sample_rate"]) == 48000
        assert abs(float(ir["startTime"]) - float(z["start_time"])) < 1e-10
        summary = request("GET", f"/measurements/{uid}")
        assert abs(summary["splOffsetdB"] - original["splOffsetdB"]) < 1e-9
        manifest.append({
            **row, "restored_title": name, "restored_uuid": uid,
            "restore_method": "REW API /import/impulse-response-data",
            "samples": len(recovered), "sample_rate_hz": float(ir["sampleRate"]),
            "start_time_seconds": float(ir["startTime"]),
            "spl_offset_db": summary["splOffsetdB"],
            "max_abs_sample_error": error,
            "original_ir_sha256_float32": hashlib.sha256(np.asarray(original_ir, dtype="<f4").tobytes()).hexdigest(),
        })
        (OUT / "restore_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
        if i % 6 == 0 or i == 34:
            print(f"Restored and verified {i}/34: {name}", flush=True)

    current = inventory()
    assert len(current) == 34
    assert {m["title"] for m in current.values()} == expected
    request("POST", "/measurements/command", {"command": "Sort alphabetically"})
    file_note = (
        "Studio Varese: 34 restored IRs, two sources x six receivers. "
        "Original captures 2026-12-07, restored 2026-12-09 from archived linear IRs. "
        "All records verified against saved samples at 48 kHz, 131072 samples, "
        "original time origin and SPL data offset preserved. "
        "Original capture dates and UUIDs are recorded in each measurement's notes. "
        "24 latest-two analysis records + 10 additional repeats. "
        "No new sweeps or EQ; phone-referenced SPL remains provisional. "
        "An IR reconstruction does not recreate raw sweep distortion data or every original native setting."
    )
    result = request("POST", "/measurements/command", {
        "command": "Save all", "parameters": [str(DEST), file_note],
    })
    assert DEST.is_file() and DEST.stat().st_size > 1_000_000
    saved_inventory = inventory()
    (OUT / "saved_inventory.json").write_text(json.dumps(saved_inventory, ensure_ascii=False, indent=2))
    status = {
        "complete": True, "restored_count": 34, "pair_count": 12,
        "destination": str(DEST), "bytes": DEST.stat().st_size,
        "mdat_sha256": hashlib.sha256(DEST.read_bytes()).hexdigest(),
        "all_ir_sample_checks_passed": True,
        "max_abs_sample_error": max(m["max_abs_sample_error"] for m in manifest),
        "save_response": result,
        "native_original_preserved_in_other_REW_window": True,
        "reopened_file_verified": False,
    }
    (OUT / "restore_status.json").write_text(json.dumps(status, ensure_ascii=False, indent=2))
    print(json.dumps(status, ensure_ascii=False, indent=2), flush=True)
finally:
    request("POST", "/application/blocking", blocking_before)
