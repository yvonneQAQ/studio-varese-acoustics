# Validation of the initial GitHub snapshot

Validated locally on December 9, 2026:

- 23 existing unit/protocol tests passed, including simulated HTTP REW capture, calibration control, stale-UUID rejection, configuration restoration, and numerical analysis. Protocol tests used a local fixture, not real audio hardware.
- Every retained NPZ matched its original SHA-256 and every float WAV matched the corresponding archived IR samples exactly: 34/34 pairs, 12 paths, 24 primary records.
- All retained JSON parsed and all 33 Python modules parsed. Text files were scanned for personal home paths, common credential patterns and private-key blocks; none were detected.
- The vendored rew-iqc source and license are byte-identical to the original pinned copy.
- A temporary clean copied checkout successfully ran `analyse_rir_survey.py`, `make_rir_figures.py`, `compare_85hz_all_positions_20261209.py` and `plot_all_impulse_etc_20261209.py`. Recalculated spatial spreads and every accepted paired T20 matched the archived results within 1e-6. No REW connection or playback occurred.
- Changing the follow-up STFT window from 100 ms to 80/120 ms changed the reported 85 Hz-region levels at 200/300 ms by at most approximately 1.56 dB. Small differences should not be over-ranked.

GitHub Actions repeats installation, the 23 tests, and archive verification on Ubuntu/Python 3.12. Remote workflow status is available in the repository Actions tab; local results do not certify hardware calibration or acoustical acceptance.

Initial CI exposed that standalone calibration helpers require the documented `studio_measure` working directory for test discovery. The workflow and root README now use that directory consistently; this is the v0.1.1 publication fix.
