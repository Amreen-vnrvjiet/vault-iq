# VaultIQ ML Model Training Guide

## 1. Purpose

This document defines the training and evaluation workflow for VaultIQ's behavioural anomaly-detection service.

VaultIQ will train **two separate Isolation Forest models** using the preprocessed CERT r5.2 data:

- **Daily model:** detects unusual behaviour within a user's daily activity.
- **Session model:** detects unusual behaviour within a user's session activity.

A Local Outlier Factor (LOF) model is used as an experimental comparison baseline. It is not automatically the production model.

The models detect unusual activity patterns. They do not decide document permissions, decrypt files, or override explicit access-deny rules.

## 2. Dataset files

Use only these two preprocessed files for the agreed first version:

```text
day-r5.2.csv.gz
session-r5.2.csv.gz
```

Obtain them from the CERT r5.2 pre-extracted data directory referenced by the project dataset repository:

https://web.cs.dal.ca/~lcd/data/CERTr5.2/

Keep the downloaded files under `risk_service/data/`. Do not commit the dataset to GitHub. Check the dataset's `license.txt` and follow its terms before sharing or redistributing data.

The dataset repository and its README should be treated as the source for feature definitions and dataset-specific notes:

https://github.com/lcd-dal/feature-extraction-for-CERT-insider-threat-test-datasets

**Important:** Do not assume that illustrative feature names in architecture documents are actual CSV columns. Inspect both CSV files and their feature definitions before writing the final feature configuration.

## 3. Responsibilities and boundaries

The ML service is responsible for:

1. Loading and validating the daily and session datasets.
2. Preparing numerical behavioural features.
3. Training and saving one Isolation Forest model per dataset granularity.
4. Comparing Isolation Forest with LOF.
5. Evaluating anomaly rankings against the available `insider` label.
6. Returning anomaly scores, model version and explainability information to the main backend.

The ML service must not receive document plaintext, document encryption keys, passwords, access tokens or other secrets. It should receive privacy-minimized behavioural feature vectors and pseudonymous identifiers only.

The ML service's recommendation is advisory. The main backend remains responsible for authorization and enforcement.

## 4. Suggested folder layout

```text
risk_service/
├── app/
│   ├── main.py
│   ├── schemas.py
│   └── inference.py
├── data/
│   ├── day-r5.2.csv.gz
│   └── session-r5.2.csv.gz
├── preprocessing/
│   ├── inspect_data.py
│   └── prepare_data.py
├── feature_engineering/
│   └── feature_config.py
├── models/
│   ├── train_models.py
│   ├── daily_isolation_forest.joblib
│   ├── session_isolation_forest.joblib
│   └── preprocessing_artifacts/
├── evaluation/
│   ├── compare_models.py
│   └── reports/
├── explainability/
│   └── explain.py
├── requirements.txt
└── README.md
```

Generated model files and datasets should normally be excluded from Git. Store model artifacts through the project's agreed artifact/versioning process.

## 5. Environment setup

Use a virtual environment and CPU-compatible Python packages.

```bash
cd risk_service
python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1

# macOS/Linux
source .venv/bin/activate

pip install pandas numpy scikit-learn joblib matplotlib
pip install shap
```

Record the tested package versions in `requirements.txt` after the environment is working. GPU libraries are not required for this workflow.

## 6. Inspect the source data first

Before training, inspect each file independently:

```python
import pandas as pd

daily = pd.read_csv("data/day-r5.2.csv.gz", compression="gzip")
sessions = pd.read_csv("data/session-r5.2.csv.gz", compression="gzip")

print("DAILY")
print(daily.shape)
print(daily.dtypes)
print(daily.head())
print(daily.isna().sum().sort_values(ascending=False).head(20))

print("SESSIONS")
print(sessions.shape)
print(sessions.dtypes)
print(sessions.head())
print(sessions.isna().sum().sort_values(ascending=False).head(20))
```

Create a data dictionary for the columns actually present. For every column, record:

- Meaning and unit.
- Whether it is a behavioural feature, identifier, timestamp, or label.
- Whether it is safe and appropriate to use as a model input.
- Missing-value handling.
- Any known leakage risk.

Do not combine the daily and session tables into one training table. They represent different behavioural granularities and have separate models.

## 7. Feature selection and leakage prevention

The `insider` column is an evaluation label, **not a training feature**. Never include it in `X`.

Review identifiers and metadata carefully. Columns such as user IDs, session IDs, dates, start/end times, week numbers and other informational fields may be useful for grouping, sorting or evaluation, but should not automatically be fed into the model.

Use only columns that represent meaningful behavioural measurements and are available in the live VaultIQ feature pipeline. Avoid features that directly encode the target label or reveal the answer through post-incident information.

Keep a fixed, documented feature list for each model:

```python
DAILY_FEATURES = [
    # Add verified numerical daily behavioural columns after inspecting day-r5.2.csv.gz.
]

SESSION_FEATURES = [
    # Add verified numerical session behavioural columns after inspecting session-r5.2.csv.gz.
]
```

Do not fill these lists with guessed column names. Training should stop with a clear error if a configured feature is missing.

## 8. Preprocessing rules

Apply the same preprocessing logic during training and inference.

1. Select the approved feature columns in a fixed order.
2. Convert feature values to numeric types where appropriate.
3. Investigate missing and infinite values.
4. Use a documented imputation strategy fitted on the training partition only, if imputation is justified.
5. Check for constant columns and remove them only through a documented, reproducible rule.
6. Save the feature list and preprocessing artifacts alongside the model.
7. Validate incoming inference data against the exact expected feature names and order.

Do not fit preprocessing steps on the complete dataset before splitting. That can leak information from evaluation data into training.

Isolation Forest generally does not require feature standardization in the same way distance-based methods do. LOF is distance-based and can be sensitive to feature scales, so use a separate, training-fitted scaling pipeline for LOF when appropriate. Do not silently reuse a scaled LOF matrix as the Isolation Forest input.

## 9. Train/evaluation split

Use a reproducible split that respects the dataset's time and user structure. Prefer a chronological or otherwise leakage-aware evaluation design that reflects the intended deployment scenario.

Do not randomly scatter highly related records from the same user or time period across training and test partitions without checking whether this makes evaluation unrealistically easy.

Use the `insider` label only after splitting, for post-hoc evaluation and carefully documented threshold analysis. Isolation Forest is unsupervised: it learns patterns from the feature matrix, not from the insider labels.

Record the split strategy, random seed, row counts, date range and user coverage in the training report.

## 10. Isolation Forest training

Train the daily and session models independently. The following is a starting configuration, not a guaranteed optimum:

```python
from sklearn.ensemble import IsolationForest

model = IsolationForest(
    n_estimators=100,
    max_samples=256,
    contamination="auto",
    random_state=42,
    n_jobs=-1,
)
model.fit(X_train)
```

Tune `n_estimators`, `max_samples` and the alert threshold using validation data and measured runtime. Do not choose `contamination` merely to make the alert count look good. The `contamination` setting affects the model's built-in decision threshold; it does not turn the anomaly score into a calibrated probability.

In scikit-learn, lower `score_samples` values are more anomalous. `decision_function` and `predict` use the model's threshold convention. Make the score direction explicit in the API and tests so that a larger VaultIQ risk score consistently means higher risk.

Save each model with its feature list and preprocessing metadata:

```python
import joblib

joblib.dump(
    {
        "model": model,
        "feature_names": list(X_train.columns),
        "model_type": "isolation_forest",
        "granularity": "daily",  # use "session" for the other model
        "random_state": 42,
    },
    "models/daily_isolation_forest.joblib",
)
```

Repeat for the session model with its own training data and feature list.

## 11. LOF comparison

Train LOF as a baseline on the same training split and approved features. Use `novelty=True` if the intended evaluation is to fit on training data and score previously unseen validation/test records.

LOF is distance-based. Evaluate whether scaling is needed, and fit any scaler on training data only. Record its hyperparameters and inference limitations.

Compare Isolation Forest and LOF using the same held-out records and the same evaluation procedure. Choose the production candidate based on detection quality, false-positive burden, inference latency, stability and operational simplicity, not on a single metric.

## 12. Evaluation

Report at least:

- Confusion matrix at the selected operating threshold.
- Precision.
- Recall.
- F1 score.
- False-positive rate.
- Precision-recall curve or average precision where appropriate.
- Number and percentage of alerts.
- Training and inference time.
- Results by daily/session granularity.

Because the models are unsupervised, the `insider` label is a reference for retrospective evaluation, not a target used to fit Isolation Forest. Explain the threshold-selection method and report results on data that was not used to choose that threshold.

Anomaly scores are not calibrated probabilities. If the application displays a 0–100 risk index, document the mapping and do not label it as a probability unless it has been separately calibrated and validated.

## 13. Explainability

For each alert, VaultIQ should provide understandable reason codes, such as the behavioural features that most contributed to an unusual score.

SHAP can be investigated for local explanations by wrapping the model's anomaly-scoring function. Validate the chosen explainer and its runtime on a representative sample. Kernel-based explanations can be expensive, so they may be unsuitable for every live event.

Do not claim that SHAP values are causal explanations. If SHAP is too slow or unstable, use a documented feature-perturbation or comparison-to-baseline explanation method. Keep the explanation method and version with the model artifact.

## 14. Training script acceptance checklist

A training run is complete only when all of the following are true:

- [ ] Both expected compressed CSV files load successfully.
- [ ] Actual columns and feature meanings have been inspected.
- [ ] Daily and session feature lists are separately documented.
- [ ] `insider` and leakage-prone identifiers/metadata are excluded from model inputs.
- [ ] Train/evaluation split is reproducible and leakage-aware.
- [ ] Preprocessing is fitted on training data only.
- [ ] Daily Isolation Forest is trained and saved.
- [ ] Session Isolation Forest is trained and saved.
- [ ] LOF comparison is recorded.
- [ ] Evaluation metrics and threshold rationale are saved.
- [ ] Model artifacts include feature names and preprocessing metadata.
- [ ] Inference validates feature names, order and missing values.
- [ ] A test confirms higher anomaly risk is represented consistently.
- [ ] No document content or cryptographic secrets enter the ML pipeline.

## 15. Connect training to live VaultIQ events

CERT r5.2 is a historical/simulated dataset. It is not a live stream from VaultIQ.

For the application demo, implement a feature aggregation layer that converts VaultIQ activity events into the same approved feature schema used by the models. For example, the backend may record events such as successful access, denied access, downloads, login activity and device changes, then aggregate them into session/day features.

Only use event types that VaultIQ actually records and map them to verified model features. If a CERT feature has no corresponding live application event, document the gap rather than inventing a live equivalent.

The flow is:

```text
VaultIQ activity event
        |
        v
Privacy-minimized event record
        |
        v
Daily/session feature aggregation
        |
        v
ML risk API
        |
        v
Anomaly score + model version + reason codes
        |
        v
Main backend risk/policy engine
        |
        +--> allow / step-up / restrict / deny
        |
        v
Audit log and admin alert
```

The ML service must never grant access by itself. Explicit authorization rules, including explicit deny, remain authoritative.

## 16. Suggested training commands

Once the team implements the scripts and fills in verified feature lists:

```bash
python preprocessing/inspect_data.py
python preprocessing/prepare_data.py
python models/train_models.py
python evaluation/compare_models.py
```

The scripts should write reproducible reports under `evaluation/reports/`, including the dataset filenames, feature list, split strategy, parameters, package versions, metrics and model artifact version.
