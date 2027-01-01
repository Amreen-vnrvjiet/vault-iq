# VaultIQ Phase 3 | Local risk engine

The engine accepts server-generated Risk API 2.0 requests and validates responses against the shared JSON Schema. It loads both original Phase 2 models once per instance. The experimental personal-history models need more history than the current contract supplies. The main backend owns authorization and enforcement.

## History and eligibility

- Daily history must cover the previous IST day, from midnight inclusive to the next midnight exclusive. Count successful logins and after-hours logins. Weekday working hours are 07:30:00–17:30:00 inclusive. Weekends are after hours. Empty days yield null. Days with other activity but no login yield measured zeros.
- Session history requires a prior login and a single terminal event, one session ID and ordered timestamps matching the bounds. Logout yields UTC elapsed minutes and the sine and cosine of the local login minute. Expiry yields null. The backend must provide the latest completed session and send null for incomplete history.
- Invalid windows, duplicate event IDs, inconsistent operations and future endpoints raise validation errors. Unsupported inputs yield a null model score and at least a review hold. Daily support covers 35 observed login-count pairs. Session support requires an observed start minute and duration within 1–480 minutes. These checks cannot establish that live behaviour matches CERT.
- Missing or incompatible models raise ModelUnavailable before assessment. Use only trusted local joblib files. Packaging reconstructs the original normal sample and verifies its training scores before saving support metadata in new files. No fitting occurs.

## Prototype policy

Anomaly scores are training midrank percentiles of negative score_samples. Higher values mean greater anomaly. A model reason is added at the Phase 2 validation threshold (daily 0.994, session 0.9952333). The combined formula uses the continuous scores, including values below these thresholds.

With history, A is the maximum available anomaly score and P is the contextual point total divided by 100. Risk equals 100 × (0.6A + 0.4P). With no history use 100 × P. Availability is reported in reason_codes as BOTH_MODELS, DAILY_ONLY, SESSION_ONLY or NO_HISTORY. The response gives each model's score or null. Explanations await Phase 4.

The following prototype-v1 point values are in policy.json. They have yet to be calibrated on representative VaultIQ activity. Counts come from the main backend and include the attempted action where applicable.

| Signal | Trigger | Points |
|---|---|---:|
| Login attempts in 24 hours | At least 8 | 10 |
| Failed logins in 24 hours | At least 5 | 20 |
| Downloads in 10 minutes | At least 10 | 30 |
| Sensitive requests in 10 minutes | At least 5 | 35 |
| Denials in 10 minutes | At least 3 | 25 |
| New device | True | 15 |
| After hours | True | 10 |
| Sensitivity | Confidential / restricted | 10 / 15 |
| Unknown context | Any null measurement, counted once | 10 |

Context points are capped at 100. Below 40 the recommendation is allow, from 40 to below 70 it is step_up for review, and from 70 it is restrict for denial. Decisions use the unrounded score. A honeyfile attempt forces denial even with a low score. Unknown honeyfile status, unsupported input and confidential or restricted requests without history require at least review. The platform independently applies permissions and hard denials.

## Synthetic replay

These are local model outputs on synthetic requests. They measure rule behaviour. The first cases use the shared expired-session example with one prior day. The final case uses the weekend fixture with both models.

| Case | Score | Recommendation |
|---|---:|---|
| Ordinary read | 17.68 | allow |
| New device | 23.68 | allow |
| New device after hours | 27.68 | allow |
| Three denials | 27.68 | allow |
| Bulk downloads and sensitive requests | 43.68 | step_up |
| Failed logins, denials, new device and after hours | 45.68 | step_up |
| Honeyfile | 17.68 | restrict |
| Unknown honeyfile status | 21.68 | step_up |
| Confidential request without history | 10 | step_up |
| Bulk requests and denials without history | 90 | restrict |
| Bulk requests and denials with both models | 93.498 | restrict |

All seven shared request examples ran. The ordinary logout fixture yielded 47.148 and step_up because the session rank was 0.7191. A zero-login day with activity yielded 53.234 and step_up. These cases illustrate the risk of unnecessary reviews. The contract's example scores are mock values. The synthetic scenarios cannot establish live detection performance.

## Reproduction

From risk_service with the pinned Python environment active, use the original prepared data and Phase 2 models. The package destination must be new. The preparation step is needed once. The existing local checkout used the Phase 1 tables in work/phase1-ist.

```powershell
python risk_engine/prepare_artifacts.py data/prepared data/benchmark-final data/api-v1
python -m risk_engine.demo
python -m pytest -q tests
python -m pip check
```

The tests use the current default artifact directory data/api-v1. All 55 tests passed at the Phase 3 milestone, including four earlier training tests, and all 11 synthetic scenarios replayed successfully. HTTP, SHAP and backend integration are later phases.
