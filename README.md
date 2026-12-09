# Studio Varèse acoustics

A reproducible record of an engineering room-acoustics survey, with a Python/REW measurement runner, raw impulse responses, background-noise spectra, reports, and follow-up analysis.

**Measured:** December 7, 2026. **Follow-up analysis:** December 8–9, 2026. Room identification follows field notes for Studio Varèse, UCSB; this is not an institutional certification or official room specification.

## Start here

- [17-page six-position RIR report (Chinese)](output/pdf/studio_rir_six_positions_2026-12-07.pdf)
- [Seven-page background-noise report (Chinese)](output/pdf/studio_noise_four_rounds_2026-12-07.pdf)
- [One-page project brief](output/pdf/studio_varese_project_brief_2026-12-08.pdf)
- [Measurement register: all 34 captures](output/studio_rir_six_positions_2026-12-07/measurement_register.csv)
- [Primary IR WAV index: 24 selected captures](output/studio_rir_six_positions_2026-12-07/primary_ir_index.csv)
- [Detailed methods and limitations](docs/METHODS.md)
- [Findings and preliminary recording/mixing implications](docs/FINDINGS.md)
- [Data integrity and provenance](docs/DATA_PROVENANCE.md)
- [Validation](docs/VALIDATION.md)
- [Restored REW session notes](docs/REW_SESSION.md)

## Survey

| Item | Record |
|---|---|
| Room dimensions, user-reported | 200 × 240 × 100 inches; approximately 78.66 m³ |
| Input chain | AKG C414 XLS → Yamaha DM3 USB input 9 → REW |
| Source paths | S1: USB output 1; S2: USB output 4 |
| Coverage | 2 sources × 6 receiver positions = 12 paths |
| Retained RIR captures | 34; latest two per path selected provisionally for primary analysis (24 total) |
| Noise captures | Four approximately 60-second RTA averaging windows |
| Observed sweep settings | Approximately 20 Hz–20 kHz, 256k, 48 kHz, −45 dBFS |
| Absolute calibration | Provisional iPhone / NIOSH reference; not independently verified |
| Timing reference | None; plots align to the largest IR peak |

S1 is confirmed as a Dynaudio LYD 7. S2's model was not independently verified. Omni was the intended microphone pattern; physical switches, exact coordinates, gain, and complete channel processing were not independently audited. Coordinates in planning files remain **proposed**, not surveyed ground truth.

## Findings at a glance

- Uneven bass/low-mid response: S1 has a shared dip near 75 Hz and enhancement near 192 Hz; S2 has peaks near 85, 190, 217, and 279 Hz.
- Across six receivers, the median frequency-by-frequency spread over 60–300 Hz is about 9.4 dB for S1 and 9.2 dB for S2.
- The 75–95 Hz region has more normalized residual energy at 200 ms than the compared 190/250 Hz bands in all 12 paths. This is not proof it is the globally slowest frequency or a single 85 Hz room mode.
- S2–P1 has a repeatable secondary peak around 6.9 ms, about 1.8–1.9 dB below the band-limited main-peak envelope. Its acoustic or routing origin is unresolved.
- Accepted paired T20 estimates span roughly 0.116–0.244 seconds over 500 Hz–4 kHz. Only 28 of 48 path/band combinations passed the project screen; missing values are not zero reverberation.
- S1–P5 remains flagged for a deferred repeatability check. EQ results are predictions; no hardware EQ or post-EQ capture was completed.

These findings describe the **speaker–room–microphone chain**, not a pure room response, a best recording position, an NC pass, material ageing, or an ISO acceptance rating.

## Selected figures

### Frequency response

Each receiver is referenced to its own 300–1000 Hz median before the six-position power mean; the zero line is not an absolute SPL or acceptance target.

![S1 frequency responses](output/studio_rir_six_positions_2026-12-07/figures/frequency_S1.png)
![S2 frequency responses](output/studio_rir_six_positions_2026-12-07/figures/frequency_S2.png)

### Low-frequency decay

![85 Hz-region comparison](output/85hz_all_positions_2026-12-09/85hz_all_positions_summary.png)

### Early arrivals

![Impulse and ETC overlay](output/all_impulse_etc_2026-12-09/all_impulse_etc_overlay.png)

## Install and use offline

Python 3.10 or later. Run from the repository root:

```sh
python3 -m venv .venv
# macOS/Linux; on Windows use .venv\Scripts\activate
source .venv/bin/activate
python -m pip install -e ./studio_measure
(cd studio_measure && python -m unittest discover -s tests -v)
python tools/verify_archive.py
```

Generate a clearly labelled synthetic demo without hardware:

```sh
cd studio_measure
python -m studio_runner demo --output runs/demo-local
```

Recreate figures from the checked-in measurements (no audio playback or REW connection):

```sh
cd studio_measure
python make_rir_figures.py
python compare_85hz_all_positions_20261209.py
python plot_all_impulse_etc_20261209.py
python plot_s1_p1_impulse_etc_20261209.py
python plot_s1_p1_spectrogram_20261209.py
```

`analyse_rir_survey.py` can recalculate numerical summaries from the canonical raw archive when the original acquisition run is absent. Rebuilding figures/reports changes derived files; checksum manifests describe the committed snapshot. Historical PDF builders require `reportlab` and the macOS STHeiti fonts used for the supplied PDFs; PDF generation is not part of the cross-platform CI claim.

## Live acquisition

Install [REW](https://www.roomeqwizard.com/) separately. REW and its Java runtime are not redistributed. Enable REW's local API; this project used V5.40 beta 155 and port 4735.

```sh
cd studio_measure
python -m studio_runner init
# Edit config.local.json for YOUR device, input, output, gain, and calibration.
python -m studio_runner doctor
python -m studio_runner before --manual --output runs/new-baseline
# After an explicitly documented physical/EQ change:
python -m studio_runner after --manual --session runs/new-baseline --note "Describe the change"
```

The actual survey was **semi-automated**: the user positioned equipment and pressed Start; software selected/read back outputs, detected new UUIDs, exported data, and analysed it. Automatic sweep triggering requires the relevant REW Pro capability; `--manual` uses an API-capable installation with manual sweep starts. The software does not control DM3 hardware EQ or physical microphone settings. Digital output level is not acoustic SPL; verify the routed speaker at a suitable level before live acquisition.

`config.example.json` is a starting template. `config.rir_survey.json` preserves an early plan (including sweep settings that were NOT used); the actual observed settings are in `output/studio_rir_six_positions_2026-12-07/capture_settings_observed.json`.

## REW session and complete download

See [Releases](https://github.com/yvonneQAQ/studio-varese-acoustics/releases) for the restored 34-measurement `.mdat` session and a portable repository/data bundle. The session was restored from the archived IRs and verified sample-for-sample locally; it is not a reconstruction of every original REW sweep/distortion setting. Native frequency-response CSVs remain in the raw archive.

IR WAVs retain about one second before the largest peak. Check timing and trim a separate copy before convolution use; a file's first sample is not a measured physical arrival. Each IR is mono and includes the speaker and microphone chain.

## Project layout

```text
studio_measure/   measurement runner, tests, analysis/plotting scripts, field notes
output/           frozen reports, 34 raw IR records, four noise rounds, derived plots
docs/             methods, findings, provenance, and interpretation boundaries
tools/            offline archive verification
```

## Attribution and rights

The vendored [rew-iqc](https://github.com/audiomacgyver/rew-iqc) module is pinned to commit `5a1e3721c47efd296822368b5062b8187d700c36` (v1.4.1), with its MIT license retained. See [NOTICE](NOTICE.md). No additional redistribution license has been selected for the original project code or measurement data. The initial GitHub repository is private.
