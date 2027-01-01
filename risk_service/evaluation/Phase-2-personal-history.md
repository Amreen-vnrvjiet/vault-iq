# Phase 2 | Personal history retraining

**Result** — The expanded session model improved validation recall from 1.24% to 2.48–4.13% across three random seeds. The expanded daily model changed recall from 2.51% to 2.51–2.76%. At the original false-alert budgets the daily improvement disappeared, while two of the three session runs still improved. These remain experimental offline candidates.

## Comparison on the same validation records

The original daily model used counts of successful and after-hours logins. The original session model used elapsed minutes and the sine and cosine of the login minute. All models were evaluated on days 310–412, from 3 November 2010 through 13 February 2011. There were 129,017 daily records with 399 positives and 65,877 eligible explicit sessions with 242 positives. The original held-out test period was excluded from this experiment.

Each candidate's threshold maximized validation recall within a 1% false-positive ceiling. This permits different alert counts. The final column uses a second threshold with the original model's false-alert count as the ceiling. Tied scores stay together.

| Model | Seed | Detections | False alerts | Recall | Precision | Detections / false alerts at original budget |
|---|---:|---:|---:|---:|---:|---:|
| Daily original | 42 | 10 | 828 | 2.51% | 1.19% | 10 / 828 |
| Daily expanded | 42 | 11 | 1,062 | 2.76% | 1.03% | 10 / 777 |
| Daily expanded | 17 | 11 | 986 | 2.76% | 1.10% | 8 / 529 |
| Daily expanded | 73 | 10 | 805 | 2.51% | 1.23% | 10 / 805 |
| Session original | 42 | 3 | 342 | 1.24% | 0.87% | 3 / 342 |
| Session expanded | 42 | 8 | 478 | 3.31% | 1.65% | 6 / 265 |
| Session expanded | 17 | 10 | 562 | 4.13% | 1.75% | 7 / 315 |
| Session expanded | 73 | 6 | 512 | 2.48% | 1.16% | 3 / 321 |

The session model's mean recall increased by 2.07 percentage points at the 1% ceiling. Under the original alert budget, average recall rose to 2.20%, a gain of 0.96 percentage points. Two of the detections in each expanded session run at the 1% ceiling came from the original model's fallback. None of the three expanded session runs detected scenario 2 at that ceiling.

## Feature comparisons

Each fit used 30,000 normal training records sampled with seed 42 from the eligible history cohort. Forests used 100 trees, 256 samples per tree, automatic contamination and two CPU workers. For each model, five input sets were evaluated across seeds 42, 17 and 73, yielding 30 fits. All variants used the same sample within each model. The matched baseline used only original features. The saved original models supplied fallback scores when the personal baseline was unavailable. Scores use the training midrank percentile of negative score_samples. They represent relative anomaly rank.

| Added features | Detections across seeds | Mean average precision |
|---|---:|---:|
| Daily matched baseline | 10–11 | 0.00511 |
| Daily login deviation | 11–12 | 0.00595 |
| Daily after-hours deviation | 12–13 | 0.00489 |
| Daily active days | 11 | 0.00423 |
| Daily all three | 10–11 | 0.00452 |
| Session matched baseline | 3 | 0.00420 |
| Session duration deviation | 6–15 | 0.00852 |
| Session login-time distance | 4 | 0.00461 |
| Session logout gap | 3 | 0.00414 |
| Session all three | 6–10 | 0.00691 |

Duration deviation alone delivered the strongest mean session ranking, but the detections varied substantially by seed. To assess stability, we chose thresholds using the first half of validation (days 310–361) and checked the second half (days 362–412). The expanded session models caught 3, 7 and 5 of 147 later positives. The matched baselines caught zero. Duration deviation alone caught 0, 8 and 0. The expanded daily models and their matched baselines each caught 3 of 173 later positives. The later period is a diagnostic within validation. A fresh independent evaluation is needed before claiming improvement on unseen activity.

## History and eligibility

Daily history includes active user-days in the preceding 28 days, excluding the current day. The model subtracts the earlier mean from each login count and includes the number of prior active days. Five active days and a complete 28-day observation window are required. All validation rows qualified.

Session history includes up to ten prior explicit sessions whose logout was strictly before the evaluated login. Each session must last more than zero and at most 480 minutes. The inputs are the difference from prior median duration, shortest circular distance to the prior mean login time in minutes, and log1p of elapsed minutes since the most recent qualifying logout. Require at least five previous sessions and a defined circular mean. A total of 65,798 validation sessions qualified. The other 79 included 30 positives, all retained in the comparison with the fallback.

The raw user ID is only a grouping key. Current and prior labels are never features. The derived base features and evaluation labels were checked against the original prepared tables. The original session column selection omitted user IDs, so the history reader explicitly requests that column for grouping. The original preprocessing default remains intact.

## Reproduction and checks

From risk_service with the pinned Python environment active, use new local output directories.

```powershell
python preprocessing/prepare_features.py C:/Users/Varshanth/Downloads data/prepared
python models/train_models.py data/prepared data/validation
python evaluation/compare_models.py data/prepared data/validation data/benchmark
python preprocessing/personal_history.py C:/Users/Varshanth/Downloads data/prepared data/history
python evaluation/compare_history.py data/history data/benchmark data/history-run
python -m pytest -q tests
```

For the existing local baseline use data/benchmark-final and the original prepared tables in work/phase1-ist. The history comparison took 37.76 seconds before the separate alert-budget check. All four unit tests passed, including user isolation, history limits, overlapping sessions and midnight. Six saved candidate bundles reloaded with identical scores on 100 validation records each. The JSON report includes confusion matrices, recall, precision, F1, false-positive rates, average precision, ROC AUC, threshold values and later-period diagnostics.

The current API supplies one completed day and one completed session. The proposed extra history requires joint contract approval for live use. No live integration or Phase 3 work was performed.
