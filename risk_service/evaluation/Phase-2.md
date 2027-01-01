# VaultIQ Phase 2 | CPU benchmark and review

Both Isolation Forest models trained and passed serialization and feature checks. **Keep them experimental.** At the validation-selected operating points, each detected about 1% of positive test records. The results support a demonstration of anomaly scoring. They provide weak evidence for detecting insider activity. No live access decision was evaluated.

## Held-out results

All test rows come from 14 February through 2 June 2011. Daily results cover 139,314 user-days, including 291 positives. Session results cover 71,396 explicit login-to-logout sessions lasting at most 480 minutes, including 289 positives. A positive is an interval containing a labeled malicious activity. These are interval counts, so a person may contribute multiple rows.

| Model | TN | FP | FN | TP | Precision | Recall | F1 | FPR | ROC AUC | Average precision |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Daily Isolation Forest, 30k | 138,138 | 885 | 288 | 3 | 0.34% | 1.03% | 0.51% | 0.64% | 0.7445 | 0.00594 |
| Session Isolation Forest, 30k | 70,807 | 300 | 286 | 3 | 0.99% | 1.04% | 1.01% | 0.42% | 0.6601 | 0.00633 |
| Daily Isolation Forest, 4k | 137,703 | 1,320 | 288 | 3 | 0.23% | 1.03% | 0.37% | 0.95% | 0.7446 | 0.00686 |
| Daily LOF, 4k | 137,827 | 1,196 | 286 | 5 | 0.42% | 1.72% | 0.67% | 0.86% | 0.5043 | 0.00219 |
| Session Isolation Forest, 4k | 70,653 | 454 | 286 | 3 | 0.66% | 1.04% | 0.80% | 0.64% | 0.6518 | 0.00605 |
| Session LOF, 4k | 70,595 | 512 | 283 | 6 | 1.16% | 2.08% | 1.49% | 0.72% | 0.5152 | 0.00420 |

The primary daily model flagged 888 records (0.64%) and the session model flagged 303 (0.42%). All three daily detections belonged to scenario 3. All three session detections belonged to scenario 1. Average precision uses scikit-learn's recall-weighted precision, with positive prevalence of 0.209% daily and 0.405% session. The daily ranking across all thresholds looks stronger than the results at the chosen operating point. Many records have identical login counts, limiting the ability to separate them.

The matched 4,000-row comparisons used the same normal training rows and all eligible validation and test rows for each pair. LOF found more positives at its chosen threshold, while Isolation Forest ranked positives better overall. Both had low precision and recall. The session model also scored the 89,935 longer test sessions separately for context. It detected 2 of 157 positives, with 151 false alerts and ROC AUC 0.4962. These sessions fall outside the application's fixed maximum lifetime.

## Selection and calibration

Training covered 2 January through 2 November 2010. Validation covered 3 November 2010 through 13 February 2011. The same users may appear across periods. Partitions exclude sessions crossing boundaries. The approved Phase 1 mapping uses successful login count and after-hours login count for daily activity. Session inputs are elapsed minutes and the sine and cosine of the local login minute. Labels and identifiers stay outside the feature matrix.

Each primary model used a random sample of 30,000 normal training rows with seed 42, 100 trees, 256 rows per tree, automatic contamination and two CPU workers. LOF used 20 neighbors, novelty mode and a training-fitted StandardScaler. Isolation Forest used unscaled values. All candidates use the midpoint percentile of negative score_samples among their own training scores. Higher values indicate greater anomaly. These scores are ranks, not probabilities.

For each method, choose the highest threshold giving maximum validation recall with a false-positive rate at or below 1%. This provisional constraint limits alert volume. It is separate from the application's combined risk thresholds. Daily threshold 0.994 caught 10 of 399 validation positives with 828 false alerts. The simple count-frequency baseline caught 11 with 1,108 false alerts.

For sessions at most 480 minutes, the model fitted on all durations caught 3 of 242 positives with 441 false alerts. Clock alone caught 6 with 486 false alerts. Duration alone caught 3 with 519 false alerts. Restricting training to the application lifetime yielded 3 detections and 342 false alerts at 0.9952333. It had the highest validation ROC AUC (0.5554) and average precision (0.00415) among those candidates. This motivated the selection before test scoring. The data provides limited support for duration as a predictor.

## Runtime and reproducibility

CPU validation took 6.46 seconds, including candidate fits. Primary fit times were 0.185 seconds daily and 0.155 seconds session. The final comparison took 12.73 seconds, with peak process working set about 337 MiB. Median single-record scoring over 50 warmed calls was 5.97 ms daily and 7.51 ms session. These timings exclude API calls and explanations.

The first held-out report failed at the Windows memory measurement after scoring. The handle was corrected, and the same frozen evaluation was replayed to save the report. The confusion matrices and ranking metrics matched. No test-based tuning was performed.

From risk_service with the pinned Python 3.11 environment active, use new local destinations for each run.

```powershell
python preprocessing/prepare_features.py C:/Users/Varshanth/Downloads data/prepared
python models/train_models.py data/prepared data/validation
python evaluation/compare_models.py data/prepared data/validation data/benchmark
python -m pytest -q tests/test_training.py
```

The benchmark directory contains two local joblib bundles, metrics.json and two curve plots. The bundles include the fitted estimators, ordered feature specifications, calibration references, thresholds and version identifiers. Reloaded predictions matched on 100 validation rows for each model. Unit tests passed for anomaly direction, ties, invalid inputs and threshold selection. The original local run used the Phase 1 tables in work/phase1-ist, with results under risk_service/data/benchmark-final. Raw archives, derived tables and model binaries remain local.

## Review decision

Keep both scores visible as experimental signals. For an application demonstration, use tested contextual rules for recent access patterns and treat anomalies as supporting evidence. A stronger detection claim would require representative application activity and evaluation of additional comparable features. The synthetic CERT benchmark cannot establish live performance. Review this limitation before Phase 3.
