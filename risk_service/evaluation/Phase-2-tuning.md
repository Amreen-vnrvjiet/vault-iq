# VaultIQ Phase 2 | CPU tuning results

**Recommendation** — Keep the original models as experimental baselines. Changing the tree count yielded very little improvement at the 1% false-positive ceiling. Increasing the number of rows per tree improved the ranking of some sessions, but none of the 12 session fits detected more than three positive sessions at that ceiling. The original held-out results remain the benchmark.

## What changed

The experiment compared 100, 200 and 400 trees with 256 rows per tree, plus 100 trees with 1,024 rows per tree. Each setting used seeds 42, 17 and 73 for the forest. The same 30,000 normal training rows per model were sampled with seed 42. The daily features were total and after-hours login counts. The session features were duration and the sine and cosine of local login time. Sessions were limited to explicit login-to-logout records of at most 480 minutes.

All 24 fits used CPU only. Each produced three operating points, maximizing recall under a 1%, 2% or 5% false-positive ceiling on validation. Identical scores stay together. The actual false-positive rate can fall below the ceiling. The scores are training percentiles. The thresholds apply to offline anomaly alerts only.

The validation period ran from 3 November 2010 through 13 February 2011. It contains 399 positives among 129,017 user-days and 242 positives among 65,877 eligible sessions. No test rows were scored in this experiment. The results below describe tuning on this validation set, so they may overstate gains on new data.

## Comparison at the 1% ceiling

The table shows the range of detections across three seeds and the mean average precision (AP) across the same seeds. Higher AP indicates better ranking of the labeled cases.

| Trees | Rows per tree | Daily detections | Daily mean AP | Session detections | Session mean AP |
|---:|---:|---:|---:|---:|---:|
| 100 | 256 | 10–11 | 0.00504 | 3 | 0.00402 |
| 200 | 256 | 11 | 0.00509 | 3 | 0.00416 |
| 400 | 256 | 10–11 | 0.00513 | 3 | 0.00419 |
| 100 | 1,024 | 11–12 | 0.00519 | 3 | 0.00506 |

The best daily detection count was 12 of 399 (3.01% recall) using 100 trees, 1,024 rows per tree and seed 17. This was two more detections than the original 10 of 399 (2.51%), with 1,219 false alerts instead of 828. Precision fell from 1.19% to 0.97%. For sessions the fewest false alerts was 219 using 100 trees, 1,024 rows per tree and seed 73. The original had 342. Both detected three positives. This is a best-case comparison across seeds.

## Cost of a higher alert budget

Keep the seed fixed at 42 to compare the original configuration with the larger per-tree sample. The full JSON includes every run, thresholds, confusion matrices, F1, ROC AUC, AP, per-scenario detections and timing.

| Model | Rows per tree | FPR ceiling | Detected | False alerts | Recall | Precision |
|---|---:|---:|---:|---:|---:|---:|
| Daily | 256 | 1% | 10 | 828 | 2.51% | 1.19% |
| Daily | 256 | 2% | 17 | 2,048 | 4.26% | 0.82% |
| Daily | 256 | 5% | 49 | 5,893 | 12.28% | 0.82% |
| Daily | 1,024 | 1% | 11 | 1,112 | 2.76% | 0.98% |
| Daily | 1,024 | 2% | 18 | 2,497 | 4.51% | 0.72% |
| Daily | 1,024 | 5% | 52 | 6,202 | 13.03% | 0.83% |
| Session | 256 | 1% | 3 | 342 | 1.24% | 0.87% |
| Session | 256 | 2% | 5 | 1,302 | 2.07% | 0.38% |
| Session | 256 | 5% | 8 | 2,605 | 3.31% | 0.31% |
| Session | 1,024 | 1% | 3 | 293 | 1.24% | 1.01% |
| Session | 1,024 | 2% | 4 | 868 | 1.65% | 0.46% |
| Session | 1,024 | 5% | 10 | 3,186 | 4.13% | 0.31% |

The highest session recall across all settings was 11 of 242 (4.55%) at the 5% ceiling using 400 trees, 256 rows per tree and seed 17. The largest daily gain at that ceiling was 52 of 399. The alert workload makes a general threshold increase difficult to justify.

## Why more trees help so little

The daily pair (one login, zero after-hours logins) occurs on 212 labeled days and 76,842 normal days. A model using just those two values must give those days the same score. A diagnostic grouped the entire validation set by login pair and calculated the maximum possible detections if a classifier could choose groups with advance knowledge of their labels. The optimistic ceilings were 26 of 399 at 1%, 38 at 2% and 62 at 5%. This diagnostic is an upper bound for deterministic decisions based on these two inputs on this particular validation set. It was never used for training.

For a stability check, thresholds were chosen on days 310–361 and applied to days 362–412, both inside validation. At the 1% ceiling the original daily model caught 3 of 173 later positives with 394 false alerts. The larger sample caught 5 with 550 false alerts. For every session configuration, the first half had zero detections within the 1% ceiling. The diagnostic used the highest finite threshold when all eligible thresholds had zero recall. The original session model caught zero of 147 later positives, while the larger sample caught one. These results show how sensitive the alert counts are to the time period.

## Reproduction

From risk_service, with the pinned environment active and the Phase 1 prepared tables available, use a new destination.

```powershell
python evaluation/tune_models.py data/prepared data/tuning
python -m pytest -q tests/test_training.py
```

The final sweep took 64.77 seconds. The second run added the stability and ceiling diagnostics. All 72 validation operating points matched the initial sweep. Both existing training tests passed and each saved seed-42 candidate reloaded with identical scores on 100 validation rows. The original model artifacts remain in data/benchmark-final. The candidates and report are under data/tuning-final.

Further improvement requires more informative behavioural measurements and a new independent evaluation period. The current experiment leaves Phase 3 paused.
