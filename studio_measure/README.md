# Measurement runner and analysis scripts

See the [repository README](../README.md) for current installation, data, methods, and scope. The December 7 survey has completed all 12 source/receiver paths, with 34 retained captures; hardware EQ and post-EQ testing have not been completed.

- `python -m studio_runner --help`: guided acquisition CLI.
- `python -m studio_runner demo --output runs/demo-local`: synthetic example, no hardware.
- `python -m studio_runner before --manual --output runs/new-baseline`: manual sweep starts, automated export/analysis.
- `noise_only.py`, `calibration_tone.py`, `phone_alignment.py`: noise capture and explicitly controlled provisional reference utilities.
- `analyse_rir_survey.py`, `make_rir_figures.py`: survey analysis and plots.
- `compare_85hz_all_positions_20261209.py`, `plot_all_impulse_etc_20261209.py`: follow-up comparisons.
- `restore_ir_to_rew.py`: imports archived IRs into a compatible REW API window; it changes loaded measurements when explicitly run. It is never called by offline analysis or CI.

Run the scripts from this directory. API use requires a separately installed compatible REW; automatic sweep triggering may require Pro. Physical routing, gain, microphone position/pattern, and any hardware EQ remain operator responsibilities.

Historical report builders preserve the original Chinese reporting workflow. They require ReportLab and the original macOS STHeiti fonts. Supplied PDF/HTML reports can be read without these dependencies.
