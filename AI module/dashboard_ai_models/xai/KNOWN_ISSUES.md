# Known issues found by the XAI layer

The XAI layer is read-only: these issues are **flagged**, not fixed, on this branch.

## 1. Seizure type: the six rebuilt "3-8 Hz power" inputs are about 28 times too large

**Where.** `pipeline/seizure_features.py`, `kenza_window_features()`: the dashboard's reconstruction of the
7 values per 5-s block used by Kenza's seizure-type model. The script that made the real training values
(`code_modeles_v2`) is not available, so the reconstruction could not be checked against it.

**Which features.** The six `acc_puissance_3_8Hz_*` inputs computed from log(1 + band power):
`_mean`, `_min`, `_max`, `_median`, `_q10`, `_q90`.
Not affected: `acc_puissance_3_8Hz_std` (an SD of log values: a constant factor in raw power is a constant
shift in log, which cancels in an SD), and the other 44 inputs.

**How it was measured.** `python xai/build_global.py seizure_type` rebuilds the 51 inputs for the 494
Tonic-Clonic / Other / Aura seizures of the OSDB file (Kenza used 469 of them) and compares their means with
the training means stored in the model's own `StandardScaler` (fitted on Kenza's real training table).

| feature | rebuilt mean | training mean | shift (log units) | shift (training SDs) | factor in raw power |
|---|---|---|---|---|---|
| acc_puissance_3_8Hz_mean   | 11.285 |  7.955 | +3.330 | +2.10 | 27.9 |
| acc_puissance_3_8Hz_min    |  7.734 |  4.411 | +3.323 | +2.53 | 27.7 |
| acc_puissance_3_8Hz_max    | 14.699 | 11.365 | +3.334 | +2.44 | 28.1 |
| acc_puissance_3_8Hz_median | 11.368 |  8.032 | +3.335 | +1.70 | 28.1 |
| acc_puissance_3_8Hz_q10    |  8.764 |  5.434 | +3.330 | +1.99 | 27.9 |
| acc_puissance_3_8Hz_q90    | 13.702 | 10.364 | +3.338 | +2.14 | 28.2 |
| acc_puissance_3_8Hz_std (not affected) | 2.112 | 2.107 | +0.004 | +0.01 | - |

For comparison, the median gap of the 45 other inputs is 0.075 training SDs.

**Effect.** On the 494 rebuilt seizures the production model types **0 of 69 Auras** as Aura (mean logit
-7.5, against -0.78 at the training mean). This is why the dashboard's "Seizure: aura" scenario shows
"convulsive". The ranking is not useless (in-sample AUC 0.79 on the rebuilt inputs), but the threshold is.

**Best guess at the cause.** The rebuilt band power is `sum(|X|^2 / N)` over the 25 FFT bins in [3, 8) Hz
(N = 125 samples, 0.2 Hz per bin). Dividing it by 25 removes the shift: the six features are then within
+0.06 to +0.10 SD of the training means (+0.115 to +0.126 log units), the same size as the unaffected features.
Two causes give exactly this factor and cannot be told apart from these statistics, because the band has
exactly 25 bins and fs = 25 Hz:

1. a PSD normalised with fs = 25 Hz, `|X|^2 / (N * fs)`, instead of `|X|^2 / N`;
2. a **mean** over the band bins instead of a **sum**.

Telling them apart needs the training script or the real training table (a 3-8 Hz band with a different
number of bins, or another sampling rate, would separate them).

**Smaller differences seen at the same time** (to check in the same fix):
`acc_energie_3_8Hz_pct_*` are about 0.4 SD lower than in training and `acc_freq_dominante_min` 0.54 SD lower
(band edges, or how the total energy is computed).

**What the XAI layer does about it.**
* every seizure-type explanation shows the caveat "3-8 Hz power inputs about 28x too large (known issue)";
* the input range check flags any input with |z| > 3 (the shifted features often are);
* the glossary entries of the six features point here.

**Fix:** later, on a separate branch, checked against the real training table (not on `xai-layer`).
