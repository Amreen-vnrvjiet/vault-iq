# VaultIQ Phase 4 | Risk API and SHAP

The local FastAPI service implements the merged Risk API 2.0 payload on the existing /api/v1 routes. It loads the original daily and session model bundles once at startup. The service validates the request and response with typed Pydantic models and the shared JSON Schemas. It does not access a database, documents or platform credentials.

## Run locally

From risk_service with the pinned Python 3.11 virtual environment active, prepare a new local artifact directory once. Use already prepared tables and the Phase 2 baseline bundles. The original run used work/phase1-ist as the prepared input and data/benchmark-final as the baseline.

```powershell
python risk_engine/prepare_artifacts.py data/prepared data/benchmark-final data/api-v1
python -m pytest -q tests
python evaluation/check_api.py
```

The HTTP check starts a temporary loopback service on port 8001 with a generated test credential and stops it afterwards. For a persistent local service, supply a shared service-only secret through the environment variable VAULTIQ_RISK_SERVICE_TOKEN, then run the command below. Set VAULTIQ_RISK_MODEL_DIR only to override the default data/api-v1 path. Use only locally trusted joblib files.

```powershell
python -m uvicorn risk_api.main:app --host 127.0.0.1 --port 8001 --no-access-log
```

| Route | Behaviour |
|---|---|
| GET /health | Process liveness without secrets |
| GET /api/v1/risk/readiness | 200 with contract, model and policy versions when ready, otherwise 503 |
| POST /api/v1/risk/assess | Requires Authorization Bearer with the configured service credential. Returns the v2 advisory decision. |

Missing or invalid credentials produce 401 when configured. Missing service configuration, unavailable models or model failures produce 503 without a score. Invalid or inconsistent payloads produce 422. Errors use the contract envelope and a safe correlation ID. No request bodies or credentials are logged. The backend must preserve decimal precision, send v2 history and context, and pass the credential. These changes are outside the risk service.

## What SHAP explains

The explanation describes the calibrated anomaly rank of the model that supplied the maximum available score. It uses exact SHAP with 16 deterministic normal training examples and four feature coalitions. The daily model uses working-hours and after-hours logins, which sum to the original total login count. The session model groups the sine and cosine of login time into one circular clock feature. This avoids impossible masked combinations. The method verifies the background mean and the sum of contributions against the scored rank within 1e-9. Signed contributions are ordered by absolute magnitude. Contextual rules remain in reason_codes.

For the shared logout example, the session baseline was 0.500680. Login time added 0.139423 and duration added 0.079030, giving a session rank of 0.719133. The daily rank was 0.294667. The confidential document contributed 10 contextual points. The combined risk was 47.148, triggering step_up. These contributions describe the session model, not the 0–100 combined score or a probability.

The service requests explanations only for review or denial with a usable model score. Honeyfile denials and rule-only cases use the rule reasons. One background worker handles one calculation at a time, with a 64-entry in-memory cache keyed by model and feature values. The first decision returns immediately with an empty explanation on a cache miss. A later assessment of the same features can include the verified contributions. A busy worker skips new work. A calculation failure never changes the recommendation. The current contract has no asynchronous explanation retrieval mechanism. The first audit record can therefore lack SHAP details. A reliable later audit update would need a jointly agreed mechanism.

## Verification and limitations

On this laptop, all seven shared request examples and all 11 synthetic decisions passed. The loopback HTTP check returned the first decision in 97.1 ms. The first SHAP explanation appeared on replay after 25.04 seconds, including cold initialization. Across 50 warmed requests with cached explanations, median latency was 55.3 ms and p95 was 75.6 ms. The test server was stopped at completion. The HTTPX TestClient adapter emitted a Starlette deprecation warning.

In a separate synthetic grid, one ordinary prior login and an internal download were held constant. Six login hours (08:00 through 13:00 IST) were crossed with six durations (15, 30, 60, 120, 180 and 240 minutes). The engine recommended review for 22 of 36 cases, including all 18 with 08:00–10:00 starts. It allowed 14 and denied none. This is a designed grid, not an estimate of the real false-positive rate. The results suggest substantial review workload and motivate checking the anomaly weight and threshold on representative VaultIQ activity before deployment. No model training or policy changes were made.
