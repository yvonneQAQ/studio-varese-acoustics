# Archive provenance

The source survey took place on December 7, 2026 (America/Los_Angeles). Follow-up plots and the restored REW session were produced December 8–9. Original local source files remain untouched outside this publication checkout.

- All 34 NPZ and float WAV records are copied byte-for-byte. `measurement_register.csv` retains capture UUIDs, dates, selection flags and NPZ SHA-256 values.
- JSON/text metadata have personal machine-path prefixes removed or replaced by project-relative paths. Acoustic numbers, original UUIDs, capture dates and raw waveform samples are retained.
- The publication has current analysis code in `studio_measure/`; redundant historical source-code copies inside the RIR packet are omitted. The packet's historical README is retained with a publication addendum.
- Per-packet and repository-wide SHA-256 manifests are regenerated for the curated snapshot. Their values differ from the original local bundle for sanitized metadata files.
- All three supplied PDFs are unchanged from the inspected local originals; their body text was checked for local home paths. REW installers, Java runtimes, local virtual environments, unrelated research/training projects and screenshots of applications are excluded.
- A restored 34-measurement `.mdat` is provided separately as a private GitHub Release asset. It was imported from archived IRs and locally verified sample-for-sample; native distortion traces and every original sweep setting are not reconstructed.
- The repository was initially published privately. No new open redistribution license is selected for first-party material. Third-party rew-iqc retains its upstream MIT license.

Run `python tools/verify_archive.py` to check snapshot hashes, all NPZ/WAV pairs and selection counts without REW or hardware.
