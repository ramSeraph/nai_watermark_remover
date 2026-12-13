# Four-orientation matching and confidence cutoff

This records an intermediate experiment. The current decision flow is documented
in [late-validation.md](late-validation.md).

The `abhilekh_1m.7z` batch contained 185 JPEG scans. The initial 45-degree search
accepted 88 and rejected 97 at a correlation cutoff of 0.20. Rejection did not
establish that a scan lacked a watermark.

Three rejected scans were examined at all four diagonal orientations. Their
best orientation was -135 degrees: a half-turn from the original 45-degree
profile. Scores measured on original scans were:

| Scan | 45 degrees | -135 degrees | Fitted opacity |
| --- | ---: | ---: | ---: |
| 58_1917.jpg | 0.054 | 0.168132 | 0.09395 |
| 65_1922.jpg | 0.055 | 0.167670 | 0.09263 |
| 17_1915.jpg | 0.057 | 0.196423 | 0.09774 |

The other diagonal directions scored roughly 0.05–0.06. Inspection of aligned
lettering strips confirmed that -135 degrees brought the text upright.

Registration required only about 4, 4, and 8 canonical-template pixels of
correction across the lettering. Dense map detail contributes considerable
energy to the normalized correlation denominator. Limiting extreme filtered
intensities to +/-12 changed the candidate scores to 0.185, 0.184, and 0.243;
it still left two examples below 0.20. The image filtering and antialiasing
therefore remain unchanged, preserving comparability of existing scores.

As negative controls, previously cleaned maps `41_1928`, `79_1936`, and `51_1917`
were searched at 45, 135, -45, and -135 degrees. Maximum false-match scores were
0.06062, 0.05222, and 0.06468 respectively. The new default cutoff of 0.15 accepts
the verified reversed examples and remains above these controls. This small
sample is a calibration check, not a universal false-positive guarantee.

Automatic matching compares all four orientations and selects the strongest
before applying the cutoff and refining alignment. `--angle` retains a single
orientation override; `--min-correlation 0.20` restores the previous cutoff.
Custom profiles use quarter turns relative to their configured initial angle.
Reports record every angle's score, the selected angle, and the cutoff.

Synthetic regressions cover restoration at all four angles, an explicit angle,
competing orientations, blank and map-like negative controls, and CLI cutoff
validation. Full-resolution batch data and experimental crops remain outside
the package; remote diagnostics are under `review/orientation/`.
