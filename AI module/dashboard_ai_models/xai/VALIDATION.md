# XAI validation: the study vs the production models

The study's numbers come from the team's XAI notebooks and the presentation's Appendix. Ours are recomputed
by `python xai/build_global.py` on the **production** model files in `models/` and on the data on this
computer. Differences are reported as they are; nothing was tuned to match.

Sources used: `seizure_xai_GHAYA` notebook (seizure detection), Kenza's training notebook section 7 and the
Appendix (seizure type). The presentation PDF was not found on this computer, so slide numbers are not given.

## Seizure detection (HistGradientBoosting, 8 features)

| | study | production model (ours) | note |
|---|---|---|---|
| blocks used | 15,374 | 15,374 of 20,380 | same selection: blocks with all 8 features present |
| SHAP base (mean P over the background) | 0.554 | 0.554 | same 50 background blocks (seed 0); exact Shapley values, 256 coalitions |
| mean abs(SHAP): acc_std_m15 | 0.22 | 0.218 | 302 blocks: the study's 2 example blocks + 300 random (seed 0) |
| mean abs(SHAP): hr_rel | 0.06 | 0.062 | |
| mean abs(SHAP): acc_std_d15 | 0.05 | 0.045 | |
| mean abs(SHAP): p_3_8_m15 | 0.03 | 0.030 | |
| mean abs(SHAP): other 4 features | about 0.01 each | 0.012 - 0.014 | |
| family shares (intensity / heart rate / rhythm) | 68 / 18 / 13 % | 68.1 / 18.5 / 13.4 % | |
| R1 `acc_std_m15 <= 8.58` -> no seizure | agreement 99.6 %, coverage 25.0 % | 99.6 %, 25.0 % | |
| R2 `acc_std_m15 > 31.15 and p_3_8_m15 > 0.55` -> seizure | 97.4 %, 10.6 % (Anchors' estimate: 98 %, 17.1 %) | 97.7 %, 16.8 % | see (a) |
| R3 `acc_std_m15 > 31.15 and acc_std_d15 > 17.36` -> seizure | 91.7 %, 9.4 % (Anchors' estimate: 96 %, 22.6 %) | 94.6 %, 22.0 % | see (a) |
| counterfactual, 150 detected seizure blocks | 150 / 150 flipped, 86 % change acc_std_m15 | 150 / 150, 88 % change acc_std_m15, 1.0 change on average | see (b) |
| PDP of acc_std_m15 | about 0.25 at very low movement, crosses 0.70 near 30, about 0.93 beyond 150 | 0.21 at 5.5 mg, crosses 0.70 at 32.0 mg, 0.93 at 389 mg | see (c) |

(a) Our coverage is the share of the 15,374 blocks where the rule, **as written**, holds. It is close to Anchors'
own coverage estimate and higher than the study's re-check, which matched blocks on Anchors' discretised
bins. Agreement with the model is about the same.

(b) Our search tries percentiles 1-99 of the reference data (41 values), allows up to 6 changes and prunes
the result; the study used 41 evenly spaced values between the 1st and 99th percentiles and up to 4 changes.

(c) Our PDP grid: 30 points from the 2nd to the 98th percentile of 3,000 reference blocks (seed 0). The study
notebook used scikit-learn's default grid (5th to 95th percentile) on the same 3,000 blocks.

## Seizure type (logistic regression)

| | study | production model (ours) | note |
|---|---|---|---|
| features reaching the classifier | 35 (fold 2 of the cross-validation) | 25 (final fit on all seizures) | different fits of the same pipeline |
| reference logit (SHAP base) | -3.10 | -0.778 | ours = intercept = logit at the training mean (StandardScaler mean). The study's base came from a different background |
| AUC | 0.633 (study run), 0.713 (official nested CV) | not recomputed | the real training table is not available; 0.79 in-sample on the rebuilt inputs |
| case 101327: P(Aura) | 0.17 % | not reproduced | 101327 is not an event id in our OSDB file |
| rule T1 (3-8 Hz power variability > 2.39 and mean movement variability > 4.35) -> convulsive | precision 1.00, coverage 9.7 % | coverage 6.9 % (34 / 494), all called convulsive by the model, all truly convulsive | see (d) |
| rebuilt inputs vs training means | - | 45 of 51 within 0.075 SD (median); the six 3-8 Hz power features +1.7 to +2.5 SD | see KNOWN_ISSUES.md |

(d) **Raw or scaled values?** The task description said the rule uses scaled values. On the 494 rebuilt OSDB
seizures, read as scaled values (z-scores) the rule never holds (0 %); read as log(1 + x) values it holds for
6.9 % of seizures with 100 % agreement, which matches the study. The dashboard therefore reads the cut points
as log(1 + x) values (as z-scores they would be 0.52 and 0.50). Both features of the rule are unaffected by
the 3-8 Hz known issue: `acc_puissance_3_8Hz_std` is an SD of log values and is off by only +0.004 log units
(+0.01 SD); `acc_ecart_type_mean` is off by +0.07 SD. Coverage is measured on the rebuilt inputs, not on the
real training table.

## Cardiac and stroke

Not built yet (next step).
