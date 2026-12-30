# VaultIQ Implementation Documents

This folder contains the shared implementation baseline for the two-member VaultIQ project.

## Files

- `PROJECT_SPEC.md` — product scope, user roles, requirements, acceptance criteria.
- `ARCHITECTURE.md` — services, data flow, cryptography, database outline, security invariants.
- `API_CONTRACT.md` — Member 1 / Member 2 service boundary and request/response examples.

## Working agreement

1. Both members read all three documents before coding.
2. Member 1 owns `frontend/` and `backend/`.
3. Member 2 owns `risk_service/` and `feature_schema_v1.json`.
4. Shared contract changes require agreement and a pull request.
5. Keep secrets, raw datasets, trained model artifacts (unless explicitly approved), and confidential files out of Git.
6. Treat numerical risk thresholds and sample feature names as provisional until validated.
7. Do not claim CERT historical records are live application telemetry.
