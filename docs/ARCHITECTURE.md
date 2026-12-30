# VaultIQ — Architecture and Design

**Version:** 1.0  
**Status:** Implementation baseline

## 1. Logical architecture

```text
Employee / Administrator Browser
              |
              v
     Next.js + TypeScript UI
              |
              v
       Main FastAPI Service
       |       |        |
       |       |        +---- Activity / Audit
       |       |
       |       +------------- Access Policy Engine
       |                              |
       |                              v
       |                       Authorization decision
       |
       +---- Document Service ---- Cryptographic Service
       |                                |
       |                                +-- AES-256-GCM
       |                                +-- DEK wrapping
       |
       +---- PostgreSQL
       |
       +---- Encrypted File Storage
       |
       +---- REST call to Risk Intelligence Service
                                      |
                                      v
                              Separate FastAPI service
                                      |
                           Feature validation / mapping
                                      |
                       Daily and Session Isolation Forest
                                      |
                             Risk aggregation policy
                                      |
                                SHAP explanation
                                      |
                              Risk response to main API

Offline model development:
CERT r5.2 daily + session files -> inspection -> preprocessing ->
feature engineering -> train/validate/test -> saved model artifacts
```

## 2. Service boundaries

### Main application service (Member 1)
Owns:
- Identity and roles.
- Document metadata and encrypted file operations.
- Access policies and approvals.
- Cryptographic operations and key access.
- Activity collection and audit records.
- Risk-service orchestration.
- Final allow/deny/restrict enforcement.

It is the only service allowed to request decryption. The ML service never receives the DEK, KEK, ciphertext, or plaintext.

### Risk intelligence service (Member 2)
Owns:
- CERT dataset exploration and preprocessing.
- Feature schema and live-event feature mapping.
- Model training and evaluation.
- Model artifact/version management.
- Anomaly scoring and risk aggregation.
- SHAP explanations or other supported explanations.
- Risk API.

It does not own authorization, file storage, or cryptographic keys.

## 3. Recommended technology

| Layer | Technology |
|---|---|
| Frontend | Next.js, TypeScript, Tailwind CSS |
| Main API | Python, FastAPI |
| Risk API | Python, FastAPI |
| Database | PostgreSQL |
| File storage | Local encrypted filesystem for prototype |
| Encryption | AES-256-GCM |
| Library | Python `cryptography` |
| ML | scikit-learn |
| Explainability | SHAP |
| Live notifications | WebSockets |
| Testing | pytest, Postman |
| Integration | Docker Compose |
| Source control | GitHub |

## 4. Document upload sequence

1. Browser sends authenticated upload request and metadata to Main API.
2. Main API validates identity, file limits, file type, and ownership rules.
3. Owner's access policy is validated and stored.
4. Cryptographic service generates a random 256-bit DEK and fresh 96-bit nonce.
5. AES-256-GCM encrypts the uploaded bytes.
6. DEK is wrapped with the KEK.
7. Ciphertext is written to encrypted file storage.
8. Document metadata, nonce, wrapped DEK, algorithm/version metadata, and storage identifier are saved in PostgreSQL.
9. Upload and policy creation are audited.
10. Plaintext temporary buffers/files are cleared as safely as the implementation permits.

Use streaming/chunking or a documented file-size limit; do not load arbitrarily large uploads into memory.

## 5. Document access sequence

1. Authenticate requester.
2. Fetch document metadata and current policy.
3. Evaluate explicit deny first.
4. Evaluate user/group allow, operation, expiry, and approval.
5. If authorization fails, deny without calling decryption.
6. Build privacy-minimized behavioural features from activity history and current event.
7. Call risk service.
8. Apply configured risk policy (allow, step-up/restrict, deny).
9. If all gates pass, unwrap DEK and decrypt/authenticate.
10. Deliver file over authenticated transport.
11. Audit decision, risk/model version, and delivery outcome.

**Invariant:** ML can increase restrictions but cannot override a failed authorization check or grant access by itself.

## 6. Risk decision policy

Initial policy thresholds are placeholders and must be calibrated from validation data and demo requirements. Do not present them as scientifically established until evaluated.

Suggested initial bands:
- Low: allow if authorization passes.
- Medium: require additional verification or owner/administrator approval.
- High: deny or temporarily suspend the request and alert an administrator.

Keep the numerical thresholds configurable. A model anomaly score is not automatically a calibrated probability of malicious intent.

## 7. Data model overview

```text
users
  id, employee_code, name, email, password_hash,
  role_id, department_id, status, created_at

roles
  id, name

departments
  id, name

documents
  id, owner_id, title, description, sensitivity,
  storage_key, algorithm, nonce, auth_tag_or_combined_ciphertext,
  key_version, created_at, updated_at, status

document_keys
  id, document_id, wrapped_dek, kek_key_id,
  wrapping_algorithm, created_at

access_policies
  id, document_id, default_effect, approval_required,
  expires_at, created_by, created_at, updated_at

policy_assignments
  id, policy_id, subject_type, subject_id,
  effect, operations, expires_at

access_requests
  id, document_id, requester_id, operation,
  status, reviewer_id, reviewed_at, created_at

activity_logs
  id, user_id, session_id, event_type, event_time,
  device_ref, document_id, operation, outcome,
  feature_payload_minimized

risk_assessments
  id, user_id, event_id, anomaly_score, risk_score,
  decision, model_version, explanation, assessed_at

security_alerts
  id, user_id, risk_assessment_id, severity,
  status, created_at, resolved_by, resolved_at

audit_logs
  id, actor_id, action, resource_type, resource_id,
  outcome, reason_code, timestamp, correlation_id
```

Use UUIDs or equivalent opaque identifiers. Normalize permissions as needed. Define JSON types and constraints in the actual migration rather than treating this sketch as executable SQL.

## 8. Repository layout

```text
VaultIQ/
├── frontend/                 # Member 1
├── backend/                  # Member 1
│   ├── app/
│   │   ├── auth/
│   │   ├── users/
│   │   ├── documents/
│   │   ├── permissions/
│   │   ├── crypto/
│   │   ├── activity/
│   │   ├── audit/
│   │   └── risk_client/
│   └── tests/
├── risk_service/             # Member 2
│   ├── app/
│   ├── data/                 # ignored by Git
│   ├── preprocessing/
│   ├── feature_engineering/
│   ├── models/
│   ├── evaluation/
│   ├── explainability/
│   └── tests/
├── contracts/
├── docs/
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```

## 9. Ports and local development

- Frontend: `3000`
- Main API: `8000`
- Risk API: `8001`
- PostgreSQL: `5432` (not exposed publicly in deployment)

Use environment variables for service URLs and secrets. Keep `.env` out of Git.

## 10. Security invariants

- Deny by default.
- Explicit deny overrides allow.
- Authorization is always enforced in the backend, never only in the UI.
- ML cannot grant permission.
- Never send plaintext documents or cryptographic keys to the ML service.
- AES-GCM nonce must not repeat for the same key.
- GCM tag verification must succeed before plaintext is released.
- KEK is stored separately from database and file storage.
- Do not log credentials, tokens, keys, or document contents.
- All policy changes and sensitive actions are audited.
- Risk-service outage must not cause a silent security bypass.

## 11. Real-time demonstration design

Use application-generated events and a controlled simulator:
- normal login and permitted download;
- new device plus unusual access volume;
- repeated denied requests;
- suspicious after-hours activity.

The event collector updates session/day features, calls the risk API, applies the policy, and pushes an alert through WebSockets. Clearly label simulated events in the demo. CERT historical records are for offline training/evaluation, not live streaming.

## 12. Testing strategy

- Unit: policy precedence, expiry, operation checks, crypto round-trip.
- Security: unauthorized access, tampered ciphertext, invalid tag, missing key.
- API contract: request/response schema and error handling.
- ML: held-out evaluation, leakage checks, class imbalance, threshold analysis.
- Integration: main API + risk service + database + storage.
- End-to-end: upload -> policy -> encrypt -> access request -> risk -> decrypt/deny -> audit.
