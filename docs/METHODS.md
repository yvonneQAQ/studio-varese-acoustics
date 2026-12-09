# Methods and limitations

## Acquisition and selection

Four background-noise rounds and 34 independent logarithmic sweep records were retained. The RIR survey covers S1/S2 × P1–P6. Every path has at least two records; the latest two are a reproducible provisional primary-selection rule, not confirmation that these were the intended final pair in groups containing extra sweeps. All 34 IRs remain in the archive.

The observed group settings were −45 dBFS, approximately 20 Hz–20 kHz, 256k at 48 kHz. These readbacks are not an audit of every Start-button instant or the DM3 physical signal path. Sweep starts were manual in the actual session.

No acquisition timing reference was used. Each waveform is aligned to its largest peak for comparison; that peak is not independently proved to be the direct arrival. Raw files preserve original exported amplitude and pre-peak time. WAVs are float32, mono, 48 kHz, 131072 samples, with the largest peak at sample 48000 (about one second from the file start).

## Frequency response

Within each path, the last two frequency responses are averaged in linear power, then converted to dB. Each path is referenced to its own 300–1000 Hz median. Display smoothing is a Gaussian on log frequency, performed in power, with 1/12-octave FWHM. Six receivers are equally weighted in each source's spatial power mean. Position differences remain separately visible; no IR waveforms are averaged across positions.

## Low-frequency decay follow-up

The 85 Hz label means a 75–95 Hz band. A periodic Hann STFT uses a 100 ms window and 5 ms hop; 4× FFT zero padding interpolates bins without increasing true frequency resolution. Each repeat's band power is referenced to its own maximum in 0–120 ms after the IR peak. Two normalized powers are averaged per path. The comparison reports relative levels at 200 and 300 ms, not absolute loudness or a fitted RT60. Window sensitivity checks at 80 and 120 ms are saved. Beat-like non-monotonic curves may cross a threshold multiple times; first crossings are not used to rank paths.

## Impulse and ETC follow-up

Impulse plots preserve waveform sign and normalize to each IR's absolute maximum. ETC uses a zero-phase fourth-order Butterworth bandpass (100 Hz–10 kHz), squared Hilbert envelope, seven-sample moving power average (approximately 0.15 ms), and a main-envelope reference in −1 to +3 ms. All 34 repeats are shown pale, with the latest per path emphasized. This is a documented offline analysis, not an exact pixel reproduction of REW's GUI defaults.

Secondary peaks may include room reflections, speaker response, and routing effects. No wall is identified from timing alone. The original report's postpeak screen searched 5–50 ms; the subsequent S1–P1 close-up additionally identifies a 4.58 ms peak outside that original interval.

## T20 / EDT

Band energy decays are backward-integrated after filtering. T20 estimates extrapolate the fitted −5 to −25 dB slope; EDT uses 0 to −10 dB. Individual fit acceptance includes R² ≥0.98, tail-noise margin, retained-tail and range checks. Paired summaries require both repeats to qualify and differ by no more than 20%. This is project engineering screening, not ISO conformity. Directional monitors and strong direct sound can bias small-room estimates. Low-frequency ringing is examined as frequency-dependent decay rather than a single room RT60. NA means a failed/unavailable estimate, not zero decay.

## Phone reference and NC

A 1 kHz reference tone read 64.2 dBA on an iPhone 17 Pro using NIOSH SLM, paired with a stable C414/DM3 digital segment. The provisional offset is approximately 111.3291 dB. It is valid only for an unchanged chain and is not an independently calibrated broadband sound-pressure reference. The archived REW SPL column already includes its calibration offset; do not add it a second time. Broadband dBA requires A-weighting, not blindly adding this offset to an arbitrary dBFS reading.

Microphone response and chain self-noise were not independently established. NC comparisons in the noise report are provisional and not acceptance verdicts. R1's speaker-on count was unspecified; R2 had speakers off; R3/R4 had only speaker 1 on. Only R3/R4 are explicitly a same-state repeat pair.

## Primary references

- [REW impulse responses](https://www.roomeqwizard.com/help/help_en-GB/html/impulseresponse.html)
- [REW impulse and ETC](https://www.roomeqwizard.com/help/help_en-GB/html/graph_impulse.html)
- [REW RT60](https://www.roomeqwizard.com/help/help_en-GB/html/graph_rt60.html)
- [REW spectrogram](https://www.roomeqwizard.com/help/help_en-GB/html/graph_spectrogram.html)
- [REW API](https://www.roomeqwizard.com/help/help_en-GB/html/api.html)
