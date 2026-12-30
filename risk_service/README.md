# VaultIQ risk service

CPU-only FastAPI service for the shared [Risk API 2.0 contract](../docs/API_CONTRACT.md). The main backend supplies server-generated event history and context. The risk service returns a recommendation. The platform owns authorization, review, alerts and document delivery.

## Local setup

Use the full repository checkout, including the sibling contracts directory, and 64-bit Python 3.11. Run these commands from the repository root in PowerShell. Use the directory holding the two original compressed files as the argument to build_models.py.

```powershell
cd risk_service
py -3.11 -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install --only-binary=:all: -r requirements.txt
& $python -m pip check
& $python build_models.py "$HOME\Downloads"
& $python -m pytest -q tests
& $python evaluation/check_api.py
```

The build reads only day-r5.2.csv.gz and session-r5.2.csv.gz. It creates data/api-v1 with the two selected models, calibration, support checks and SHAP backgrounds. It uses normal training rows and validation for thresholds. The held-out test partition is never scored by this setup command. The output directory must be new. Tests use the default location. To reproduce the separate research benchmark, see [Phase 2](evaluation/Phase-2.md).

The HTTP check runs an isolated loopback server with a temporary credential, replays synthetic scenarios and stops the server. Port 8001 must be free. Run it before starting the persistent service.

## Service handoff

Set VAULTIQ_RISK_SERVICE_TOKEN in both service processes using the same randomly generated service-only secret. Do not put it in browser configuration, logs or Git. For testing on one machine, generate a fresh value in the parent PowerShell session before launching the two processes. The server reads the process environment directly. The example file lists the settings.

```powershell
$env:VAULTIQ_RISK_SERVICE_TOKEN = (& $python -c "import secrets; print(secrets.token_urlsafe(32))")
& $python -m uvicorn risk_api.main:app --host 127.0.0.1 --port 8001 --no-access-log
```

Use the same credential in a second shell for the following check from risk_service. For a local handoff, pass the value through the shared parent environment or a local secret store. The script serializes requests with Member 1's v2 schema classes and validates real HTTP responses with the corresponding response class.

```powershell
Invoke-RestMethod http://127.0.0.1:8001/health
Invoke-RestMethod http://127.0.0.1:8001/api/v1/risk/readiness
.\.venv\Scripts\python.exe evaluation/check_handoff.py
```

The backend should send POST /api/v1/risk/assess with Authorization Bearer, contract_version 2.0 and the current request context. Include both nullable history keys. Use the previous completed IST day and last completed session, with UTC event timestamps. Preserve decimal scores and correlate response IDs. A successful health check alone does not establish readiness. Missing artifacts or service configuration produce 503. Treat timeout, authentication failure, invalid responses and unavailability as a hold or denial before decryption.

## Container option

From risk_service, with models built and the service token in the environment, run `docker compose up --build -d`. Use this instead of the direct Uvicorn command. Compose publishes only loopback port 8001, limits the container to two CPUs and 2 GiB, and mounts data/api-v1 read-only at /models. The Dockerfile uses the repository root as its build context. Its allowlist keeps the virtual environment, raw archives, generated models and local secrets outside the image. A backend in the same Compose network can address http://risk-service:8001. Stop this standalone service with `docker compose down`.

## Demonstration and limits

For a walkthrough, start with a synthetic internal read after an expired session. The daily score remains available and the session score is null. Compare it with a burst of sensitive requests and a honeyfile attempt. The latter is a hard denial even at a low score. Show the rule codes separately from the model explanation. The main backend must independently enforce permissions.

The [Phase 3 policy](risk_engine/Phase-3.md) documents provisional rule weights. [Phase 4](risk_api/Phase-4.md) documents the SHAP output, latency and review burden. The first risk response can have an empty explanation. A background worker computes SHAP for selected cases and later requests with matching features may receive cached contributions. A first audit record may therefore lack SHAP details. The current contract has no asynchronous retrieval mechanism.

The original held-out CERT results were 3 of 291 labeled days and 3 of 289 labeled sessions. These are experimental anomaly rankings, not probabilities. The synthetic demo checks decisions, not live detection accuracy. The additional history experiments are offline only. Current request counters are contextual rules because CERT endpoint file activity differs from VaultIQ downloads. The service has no access to document content or cryptographic keys.

## Data sources

Use the [CERT r5.2 archives](https://web.cs.dal.ca/~lcd/data/CERTr5.2/) under the [dataset terms](https://web.cs.dal.ca/~lcd/data/CERTr5.2/license.txt). Keep the archives, derived tables and binaries local. Build artifacts on each machine from authorized local copies. Only load trusted joblib bundles.

The feature definitions follow [the authors' extraction code](https://github.com/lcd-dal/feature-extraction-for-CERT-insider-threat-test-datasets/blob/3441da78ea8ff1bd13ecb27c3a8157d04d0a84fe/feature_extraction.py) and D. C. Le, N. Zincir-Heywood and M. I. Heywood (2020), [Analyzing Data Granularity Levels for Insider Threat Detection Using Machine Learning](https://doi.org/10.1109/TNSM.2020.2967721). The original dataset is Brian Lindauer (2020), [Insider Threat Test Dataset](https://doi.org/10.1184/R1/12841247.v1), Carnegie Mellon University.
