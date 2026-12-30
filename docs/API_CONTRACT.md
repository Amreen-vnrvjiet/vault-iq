# VaultIQ — API Contract

**Version:** 2.0-draft (supersedes v1.0 Risk API payload in Section 2; pending joint review)  
**Status:** Proposed shared contract for Member 1 and Member 2 — **do not merge until both members approve**

This contract defines the boundary between the Main Application API (Member 1) and Risk Intelligence API (Member 2). Both members must agree on changes through a pull request before changing field names or semantics.

> **Change summary vs. v1.0 (incompatible fields — versioned as `contract_version: "2.0"`):**
> - **Replaced** `features` (provisional rolling 24-hour and current-session aggregate object) with `history.daily` and `history.session` raw privacy-minimized event windows (`null` or `{ window_start, window_end, events }`).
> - **Added** required `contract_version: "2.0"` on both request and response payloads so services reject mismatched versions explicitly.
> - **Standardized** all transmitted/stored timestamps to **UTC** (ISO 8601 ending in `Z` or `+00:00`). Calendar days and working hours are evaluated in **`Asia/Kolkata` (IST, UTC+05:30)** on both services.
> - **Formalized** event mapping: backend retains internal `auth_login` and maps fresh sign-ins to `LOGIN_SUCCESS`; `LOGOUT` and `SESSION_EXPIRED` are separate terminal events linked to the original `session_id`.
> - **Formalized** fallback semantics for expired sessions (`session_anomaly_score: null`, `DAILY_ONLY`), missing history (`NO_HISTORY`), and `confidential`/`restricted` requests requiring at least `restrict` pending approval or valid history.
> - **Legacy v1.0 fixtures** (`contracts/examples/risk_assess_request_normal.json`, `risk_assess_response_normal.json`, `risk_assess_response_high.json`) are retained temporarily until Member 1 and Member 2 migrate the runtime client/service.

## 1. Service addresses

- Main API: `http://localhost:8000`
- Risk API: `http://localhost:8001`

Internal service-to-service calls should use authenticated service credentials in deployment. The localhost prototype may use a development-only configuration.

## 2. Risk assessment endpoint (`contract_version: "2.0"`)

`POST /api/v1/risk/assess`

Machine-readable JSON Schemas:
- Request: `contracts/schemas/risk_assess_request_v2.schema.json`
- Response: `contracts/schemas/risk_assess_response_v2.schema.json`

### 2.1 Request

```json
{
  "contract_version": "2.0",
  "request_id": "req_01JEXAMPLE_LOGOUT",
  "user_id": "emp_001",
  "session_id": "sess_current01",
  "event_time": "2026-12-29T05:00:00Z",
  "event_type": "document_download_request",
  "document": {
    "document_id": "doc_001",
    "sensitivity": "confidential",
    "operation": "download"
  },
  "context": {
    "attempted_action": "download",
    "login_attempts_24h": 1,
    "failed_logins_24h": 0,
    "download_requests_10m": 1,
    "sensitive_requests_10m": 1,
    "denied_requests_10m": 0,
    "new_device": false,
    "after_hours": false,
    "honeyfile_access": false
  },
  "history": {
    "daily": {
      "window_start": "2026-12-27T18:30:00Z",
      "window_end": "2026-12-28T18:30:00Z",
      "events": [
        {
          "event_id": "evt_001",
          "event_type": "LOGIN_SUCCESS",
          "event_time": "2026-12-28T02:00:00Z",
          "session_id": "sess_prev01",
          "device_ref": "dev_a1b2",
          "document_id": null,
          "operation": null,
          "outcome": "allowed",
          "reason_code": "SESSION_ESTABLISHED"
        },
        {
          "event_id": "evt_002",
          "event_type": "document_read_request",
          "event_time": "2026-12-28T03:15:00Z",
          "session_id": "sess_prev01",
          "device_ref": "dev_a1b2",
          "document_id": "doc_002",
          "operation": "read",
          "outcome": "allowed",
          "reason_code": "POLICY_ALLOW"
        },
        {
          "event_id": "evt_003",
          "event_type": "LOGOUT",
          "event_time": "2026-12-28T09:45:00Z",
          "session_id": "sess_prev01",
          "device_ref": "dev_a1b2",
          "document_id": null,
          "operation": null,
          "outcome": "allowed",
          "reason_code": "SESSION_ENDED"
        }
      ]
    },
    "session": {
      "window_start": "2026-12-28T02:00:00Z",
      "window_end": "2026-12-28T09:45:00Z",
      "events": [
        {
          "event_id": "evt_001",
          "event_type": "LOGIN_SUCCESS",
          "event_time": "2026-12-28T02:00:00Z",
          "session_id": "sess_prev01",
          "device_ref": "dev_a1b2",
          "document_id": null,
          "operation": null,
          "outcome": "allowed",
          "reason_code": "SESSION_ESTABLISHED"
        },
        {
          "event_id": "evt_002",
          "event_type": "document_read_request",
          "event_time": "2026-12-28T03:15:00Z",
          "session_id": "sess_prev01",
          "device_ref": "dev_a1b2",
          "document_id": "doc_002",
          "operation": "read",
          "outcome": "allowed",
          "reason_code": "POLICY_ALLOW"
        },
        {
          "event_id": "evt_003",
          "event_type": "LOGOUT",
          "event_time": "2026-12-28T09:45:00Z",
          "session_id": "sess_prev01",
          "device_ref": "dev_a1b2",
          "document_id": null,
          "operation": null,
          "outcome": "allowed",
          "reason_code": "SESSION_ENDED"
        }
      ]
    }
  }
}
```

### 2.2 Field rules

- `contract_version`: required literal `"2.0"`. Reject unknown versions with `422 FEATURE_SCHEMA_MISMATCH`.
- `request_id`: unique correlation ID generated by Main API.
- `user_id`: pseudonymous internal employee ID (`employee_code`); never send email, name, or password.
- `session_id`: pseudonymous reference for the current active session (format `sess_<id>`).
- `event_time`: **UTC** ISO 8601 timestamp (`Z` or `+00:00`).
- `event_type`: event being assessed (`document_read_request` or `document_download_request`).
- `document`: metadata only (`document_id`, `sensitivity`, `operation`); never document bytes or contents.
- `context`: required server-generated current-request contextual risk signals used to compute **`P`** (strictly **outside ML model inputs**).
  - Fields: `attempted_action` (`read` | `download`), `login_attempts_24h`, `failed_logins_24h`, `download_requests_10m`, `sensitive_requests_10m`, `denied_requests_10m` (non-negative int or `null`), `new_device`, `after_hours`, `honeyfile_access` (bool or `null`).
  - **Missing-input policy:** Use `null` for any unknown or unmeasured signal (never substitute `0` or `false` for missing data). The risk service applies conservative contextual scoring when key signals are `null`.
- `history`: object requiring **both** nullable keys `daily` and `session`. **Feature aggregation belongs in the Risk Intelligence Service**, not the Main API.
  - `history.daily`: `null` or `{ window_start, window_end, events }` covering the **exact previous completed `Asia/Kolkata` (IST) calendar day** relative to `event_time` using **half-open bounds `[window_start, window_end)`** (include `window_start`, exclude `window_end`).
    - A complete day with **no events** (`events: []`) is valid and yields `daily_anomaly_score: null`.
    - A complete day with **activity but zero `LOGIN_SUCCESS` events** yields two measured zeros (`login_count = 0`, `after_hours_login_count = 0`) and is still scored by the daily model.
  - `history.session`: `null` or `{ window_start, window_end, events }` covering the **most recently completed session** for `user_id`.
    - Must end **no later than `event_time`** (`window_end <= event_time`) and have **strictly positive duration** (`window_end > window_start`).
    - Events must be ordered non-decreasingly by `event_time`, with `events[0].event_time == window_start` and `events[-1].event_time == window_end`.
    - Must include **exactly one** `LOGIN_SUCCESS` event at start and **exactly one** terminal event (`LOGOUT` or `SESSION_EXPIRED`) at end, all sharing the same `session_id`.
    - **If the latest completed session expired, do NOT substitute an older `LOGOUT` session.**
  - **Window size limit:** At most `5000` events per window (`maxItems: 5000`). Send `null` whenever a history period is unavailable, incomplete, or truncated. Never send partial windows.
  - Each item in `events` contains privacy-minimized metadata only: `event_id`, `event_type`, `event_time` (UTC), `session_id`, `device_ref`, `document_id` (nullable), `operation` (nullable), `outcome`, and `reason_code`.

### 2.3 Event semantics & session lifecycle

- **Internal storage vs. Risk API mapping:** The Main Backend retains its internal `auth_login` event name in `activity_logs`. When building Risk API payloads, it MUST map each successful fresh login (`auth_login`) to `LOGIN_SUCCESS` **exactly once per fresh login**.
- **No refresh/renewal inflation:** Token refreshes and session renewals (if introduced later) MUST NOT emit `LOGIN_SUCCESS`. Currently, the backend issues opaque server-side sessions with no refresh or sliding renewal endpoint.
- **Separate terminal events:**
  - `LOGOUT`: emitted when a user explicitly ends a session (`POST /api/v1/auth/logout`), linked to the original `session_id`.
  - `SESSION_EXPIRED`: emitted when a session reaches its maximum lifetime without explicit logout, linked to the original `session_id`. **Use the session's original `expires_at` timestamp** for `SESSION_EXPIRED` even if the event is recorded later (e.g. lazily on a subsequent request).
- **Session timeouts (agreed V1/V2 baseline):**
  - **Maximum session lifetime:** fixed **480 minutes (8 hours)** (`SESSION_TTL_MINUTES=480`).
  - **Idle timeout:** **none currently implemented**.

### 2.4 Timezone & working-hours rules

- **Storage and transport:** All timestamps MUST be stored and transmitted in **UTC** (`Z` or `+00:00`).
- **Local calendar and working hours:** Both services MUST convert UTC timestamps to **`Asia/Kolkata` (IST, UTC+05:30)** before computing:
  - Calendar day boundaries (half-open **`[window_start, window_end)`**): `00:00:00` IST inclusive through next day `00:00:00` IST exclusive (`18:30:00Z` previous UTC day inclusive through `18:30:00Z` same UTC day exclusive).
  - Working hours: **Monday–Friday, `07:30:00` through `17:30:00` IST inclusive** (`02:00:00Z`–`12:00:00Z` on IST weekdays).
    - `07:29:59` IST (`01:59:59Z`) → after-hours.
    - `07:30:00` IST (`02:00:00Z`) → working hours.
    - `17:30:00` IST (`12:00:00Z`) → working hours.
    - `17:30:01` IST (`12:00:01Z`) → after-hours.
  - **Weekends:** All **Saturday and Sunday** logins (in IST) count as **after-hours**, regardless of time of day.

### 2.5 Response: illustrative fixture example

> Sample scores in `contracts/examples/risk_assess_v2_response_*.json` are **illustrative fixtures** (not live ML output).

```json
{
  "contract_version": "2.0",
  "request_id": "req_01JEXAMPLE_LOGOUT",
  "user_id": "emp_001",
  "model_version": "fixture-mock-v0",
  "feature_schema_version": "v1",
  "daily_anomaly_score": 0.12,
  "session_anomaly_score": 0.18,
  "risk_score": 18.8,
  "risk_level": "low",
  "recommendation": "allow",
  "reason_codes": [
    "BASELINE_BEHAVIOUR"
  ],
  "explanation": [],
  "assessed_at": "2026-12-29T05:00:01Z"
}
```

### 2.6 Response semantics, scoring formula & fallback rules

- `contract_version`: required literal `"2.0"`.
- `daily_anomaly_score`: normalized anomaly indicator in **`[0.0, 1.0]`**, or `null` if `history.daily` is unavailable, unusable, or represents a complete day with zero events (`events: []`). A complete day with activity but zero `LOGIN_SUCCESS` events produces measured zeros (`login_count = 0`, `after_hours_login_count = 0`) and is still scored.
- `session_anomaly_score`: normalized anomaly indicator in **`[0.0, 1.0]`**, or `null` if `history.session` is unavailable or ended with `SESSION_EXPIRED` (never substitute an older `LOGOUT` session).
- `risk_score`: decimal index in **`[0.0, 100.0]`** (not a probability unless calibrated). **Unrounded score governs threshold decisions.**
  - Initial scoring formula (pending validation):
    - With history: **`risk_score = 100 × (0.6A + 0.4P)`**, where `A` is `max(daily_anomaly_score, session_anomaly_score)` when both are present, or the single available score.
    - Without history: **`risk_score = 100 × P`**.
    - Both `A` and `P` (contextual risk from `context`) lie in `[0.0, 1.0]`.
- `risk_level` / `recommendation` / enforcement mapping (initial thresholds pending validation):

| Unrounded `risk_score` | `risk_level` | `recommendation` | Enforcement |
|---|---|---|---|
| `< 40` | `low` | `allow` | Continue only after authorization |
| `40` to `< 70` | `medium` | `step_up` | **Hold for scoped review** |
| `>= 70` | `high` | `restrict` | **Deny and alert** (never cleared by review) |

- `reason_codes`: stable machine-readable explanation codes, including:
  - `DAILY_ONLY`: only `history.daily` is usable (`session_anomaly_score: null`).
  - `SESSION_ONLY`: only `history.session` is usable (`daily_anomaly_score: null`).
  - `NO_HISTORY`: neither usable `history.daily` nor usable `history.session` is available (`daily_anomaly_score: null`, `session_anomaly_score: null`); contextual risk `P` alone is used.
  - `SENSITIVE_NO_HISTORY`: added alongside `NO_HISTORY` when a `confidential` or `restricted` request triggers a minimum **review hold (`step_up`)** even when `risk_score < 40`. The contextual `risk_score` is preserved intact.
- `explanation`: empty array `[]` for mock/fixture responses, or supported model features with their model and output space clearly documented.
- `model_version` and `feature_schema_version`: required for traceability.
- `assessed_at`: **UTC** ISO 8601 timestamp (`Z` or `+00:00`).

**Fallback decision matrix:**

| `history.daily` | `history.session` | `daily_anomaly_score` | `session_anomaly_score` | Required `reason_code` | Safeguard |
|---|---|---|---|---|---|
| Present (non-empty) | Present (`LOGOUT`, positive duration) | `[0, 1]` | `[0, 1]` | model codes | Standard formula (`A = max`) |
| Present (non-empty) | `null` or `SESSION_EXPIRED` (no older substitution) | `[0, 1]` | `null` | `DAILY_ONLY` | Daily model only (`A = daily`) |
| `null` or empty day (`events: []`) | Present (`LOGOUT`, positive duration) | `null` | `[0, 1]` | `SESSION_ONLY` | Session model only (`A = session`) |
| `null` or empty day (`events: []`) | `null` or `SESSION_EXPIRED` (no older substitution) | `null` | `null` | `NO_HISTORY` (+ `SENSITIVE_NO_HISTORY` if `confidential`/`restricted`) | `100 × P`; **`confidential`/`restricted` require minimum `step_up` review hold even if `< 40`**. A high-risk denial (`restrict`, `>= 70`) is never cleared by review. |

**Authoritative rule:** Hard denials (unauthenticated, suspended account, default deny, explicit deny, expired rule, unapproved document) **always take precedence**. Main API makes the final access decision and MUST NOT treat `recommendation: allow` as authorization.

## 3. Health & readiness endpoints

`GET /health` (liveness) and `GET /api/v1/risk/readiness` (readiness)

Example:

```json
{
  "status": "ok",
  "service": "vaultiq-risk-service",
  "model_ready": true,
  "model_version": "vaultiq-iforest-v1"
}
```

When `GET /api/v1/risk/readiness` reports `model_ready: false` or is unreachable, Main API fails closed with `503 RISK_SERVICE_UNAVAILABLE`. Do not expose sensitive configuration or filesystem paths in health or readiness output.

> **Shared API scope note:** This V1/V2 draft implements agreed V1 enums: `operation` in `{read, download}` and `sensitivity` in `{public, internal, confidential, restricted}`. The broader shared specification mentions `view/download/reshare/delete` and `internal/confidential/restricted`; expanding V1 enums requires joint sign-off and a coordinated schema/UI update.

## 4. Error responses

Use standard HTTP status codes and a consistent response body.

```json
{
  "error": {
    "code": "FEATURE_SCHEMA_MISMATCH",
    "message": "The submitted feature schema is not supported.",
    "request_id": "req_01JEXAMPLE"
  }
}
```

Suggested codes:
- `400 INVALID_REQUEST`
- `401 SERVICE_UNAUTHORIZED`
- `422 FEATURE_SCHEMA_MISMATCH`
- `429 RATE_LIMITED`
- `503 MODEL_NOT_READY`
- `500 INTERNAL_ERROR`

Do not include stack traces, secrets, or raw personal data in error responses.

## 5. Main API endpoints (Member 1)

These are the V1 Main Application API routes owned by Member 1. The Member 1 / Member 2 Risk API boundary in Sections 1–4, 8, and 9 remains unchanged.

### 5.1 Agreed V1 enums & conventions

- **Sensitivity levels (`sensitivity`):** `public` | `internal` | `confidential` | `restricted`  
  *(Agreed V1 decision; used consistently across frontend, Main Backend, and PostgreSQL.)*
- **Document operations (`operations` / `operation`):** `read` | `download`  
  *(Agreed V1 decision; `edit`, co-editing, and versioning are deferred.)*
- **User roles (`role`):** `employee` | `admin`  
  *(Document ownership is modeled per resource via `documents.owner_id`, granting owner policy-management capabilities for that document.)*
- **Authentication & session handling (agreed V1 decision):**
  - Session credentials are issued in an `HttpOnly`, `SameSite=Lax` (or `Strict` where compatible) cookie (`Secure` in HTTPS/production environments).
  - Never expose session tokens in `localStorage`, `sessionStorage`, or URL parameters.
  - State-changing REST requests (`POST`, `PUT`, `PATCH`, `DELETE`) require CSRF protection (double-submit CSRF token cookie + `X-CSRF-Token` header, or equivalent verified Origin/CSRF check enforced by Main Backend).
  - CORS must specify explicit trusted frontend origins (never `*`) when `Access-Control-Allow-Credentials: true` is enabled.
  - Authentication and authorization are always enforced by the Main Backend on every request.
- **Error envelope:** All REST error responses follow Section 4 (`{ "error": { "code", "message", "request_id" } }`). Standard additional codes for Main API:
  - `401 AUTH_REQUIRED`
  - `403 FORBIDDEN`
  - `403 POLICY_DENIED`
  - `403 CSRF_INVALID`
  - `404 RESOURCE_NOT_FOUND`
  - `409 CONFLICT`
  - `413 FILE_TOO_LARGE`
  - `415 UNSUPPORTED_FILE_TYPE`
  - `423 ACCOUNT_SUSPENDED`
  - `500 DECRYPTION_FAILED`
  - `503 RISK_SERVICE_UNAVAILABLE`

### 5.2 Endpoint catalog

| Method | Route | Auth / Role | Purpose |
|---|---|---|---|
| POST | `/api/v1/auth/login` | Public (CSRF not required before session; rate-limited) | Authenticate & set HttpOnly session cookie |
| POST | `/api/v1/auth/logout` | Authenticated + CSRF | Revoke session & clear cookie |
| GET | `/api/v1/users/me` | Authenticated | Current user profile, role, department |
| GET | `/api/v1/users/me/activity` | Authenticated | Current user's own access history |
| GET | `/api/v1/documents` | Authenticated | List documents visible to user |
| POST | `/api/v1/documents` | Authenticated + CSRF | Upload & encrypt document with initial policy |
| GET | `/api/v1/documents/{id}` | Authenticated (permitted or owner/admin) | Get document metadata (no plaintext) |
| GET | `/api/v1/documents/{id}/policy` | Owner or Admin | Retrieve current document access policy |
| PUT | `/api/v1/documents/{id}/policy` | Owner or Admin + CSRF | Replace/update document access policy (audited) |
| POST | `/api/v1/documents/{id}/access` | Authenticated + CSRF | Request `read`/`download` (policy → risk → decrypt) |
| GET | `/api/v1/access-requests` | Authenticated (own + owned docs; all for Admin) | List access requests |
| POST | `/api/v1/documents/{id}/access-requests` | Authenticated + CSRF | Submit access request for a document |
| POST | `/api/v1/access-requests/{id}/review` | Owner (of doc) or Admin + CSRF | Approve or reject access request (audited) |
| GET | `/api/v1/admin/alerts` | Admin | List security alerts |
| GET | `/api/v1/admin/alerts/{id}` | Admin | Inspect alert details & risk explanation |
| PATCH | `/api/v1/admin/alerts/{id}` | Admin + CSRF | Update/resolve security alert status (audited) |
| GET | `/api/v1/admin/audit-logs` | Admin | Search append-oriented audit events |
| GET | `/api/v1/admin/users` | Admin | List users |
| POST | `/api/v1/admin/users` | Admin + CSRF | Create user account (audited) |
| PATCH | `/api/v1/admin/users/{id}` | Admin + CSRF | Update role/department or suspend/reactivate (audited) |
| GET | `/api/v1/admin/departments` | Authenticated (picker) / Admin | List departments |
| POST | `/api/v1/admin/departments` | Admin + CSRF | Create department (audited) |
| GET | `/api/v1/admin/roles` | Admin | List roles |
| GET | `/health` | Public | Main API liveness/readiness (no secrets/paths) |
| GET | `/api/v1/admin/system-health` | Admin | Main API, DB, and Risk API readiness summary |

### 5.3 Key request/response schemas (Main API)

#### `POST /api/v1/auth/login`
- **Request:** `{ "email": "string", "password": "string" }`
- **Response (`200`):** Sets `HttpOnly` session cookie + CSRF cookie. Body:
  ```json
  {
    "user": {
      "id": "usr_001",
      "employee_code": "emp_001",
      "name": "Ada Chen",
      "email": "ada.chen@company.example",
      "role": "employee",
      "department_id": "dept_eng",
      "department_name": "Engineering",
      "status": "active",
      "created_at": "2026-10-01T09:00:00Z"
    }
  }
  ```
- **Errors:** `401 AUTH_REQUIRED`, `423 ACCOUNT_SUSPENDED`, `429 RATE_LIMITED`.

#### `POST /api/v1/auth/logout`
- **Response (`200`):** `{ "ok": true }` (clears session cookie).
- **Errors:** `401 AUTH_REQUIRED`, `403 CSRF_INVALID`.

#### `GET /api/v1/users/me`
- **Response (`200`):** `{ "user": UserProfile }` (same shape as login `user`).
- **Errors:** `401 AUTH_REQUIRED`, `423 ACCOUNT_SUSPENDED`.

#### `GET /api/v1/users/me/activity`
- **Query:** `page`, `page_size`, `event_type`, `outcome`, `from`, `to`.
- **Response (`200`):**
  ```json
  {
    "items": [
      {
        "id": "act_001",
        "event_type": "document_download_request",
        "event_time": "2026-12-28T10:30:00+05:30",
        "document_id": "doc_001",
        "document_title": "Q4 Architecture Review.pdf",
        "operation": "download",
        "outcome": "allowed",
        "reason_code": "POLICY_ALLOW_LOW_RISK",
        "device_ref": "dev_a1b2"
      }
    ],
    "total": 1,
    "page": 1,
    "page_size": 20
  }
  ```
- **Errors:** `401 AUTH_REQUIRED`.

#### `GET /api/v1/documents`
- **Query:** `search`, `sensitivity`, `ownership` (`all` | `owned` | `shared`), `status`, `page`, `page_size`.
- **Response (`200`):** `{ "items": DocumentSummary[], "total": number, "page": number, "page_size": number }`.
  Each `DocumentSummary`: `id`, `title`, `description`, `sensitivity`, `owner_id`, `owner_name`, `file_name`, `content_type`, `file_size_bytes`, `algorithm` (e.g. `AES-256-GCM`), `key_version`, `status`, `permitted_operations` (`("read"|"download")[]` — UI hint only; backend re-enforces on every access), `policy_summary` (`default_effect`, `approval_required`, `expires_at`), `created_at`, `updated_at`.
- **Errors:** `401 AUTH_REQUIRED`.

#### `POST /api/v1/documents`
- **Request (`multipart/form-data`):** `file` (binary), `title`, `description` (optional), `sensitivity` (`public`|`internal`|`confidential`|`restricted`), `policy` (JSON string matching Section 6, omitting server-assigned `document_id`).
- **Response (`201`):** `{ "document": DocumentSummary, "policy": AccessPolicy, "request_id": "string" }`.
- **Errors:** `400 INVALID_REQUEST`, `401 AUTH_REQUIRED`, `403 CSRF_INVALID`, `413 FILE_TOO_LARGE`, `415 UNSUPPORTED_FILE_TYPE`.

#### `GET /api/v1/documents/{id}`
- **Response (`200`):** `{ "document": DocumentSummary }` (metadata only; never returns plaintext bytes, DEK, KEK, or storage path).
- **Errors:** `401 AUTH_REQUIRED`, `403 FORBIDDEN`, `404 RESOURCE_NOT_FOUND`.

#### `GET /api/v1/documents/{id}/policy` & `PUT /api/v1/documents/{id}/policy`
- **GET Response (`200`):** `{ "policy": AccessPolicy }` (Section 6 shape).
- **PUT Request:** `{ "default_effect": "deny", "approval_required": boolean, "expires_at": string | null, "assignments": PolicyAssignment[] }`.
- **PUT Response (`200`):** `{ "policy": AccessPolicy, "request_id": "string" }`.
- **Errors:** `400 INVALID_REQUEST`, `401 AUTH_REQUIRED`, `403 FORBIDDEN`, `403 CSRF_INVALID`, `404 RESOURCE_NOT_FOUND`.

#### `POST /api/v1/documents/{id}/access`
- **Request:** `{ "operation": "read" | "download", "device_ref"?: "string" }`
- **Response (`200` — allowed):** Streams authenticated decrypted document bytes (for `download` with `Content-Disposition: attachment`, or `inline` for `read`) with response headers `X-Request-Id` and `X-Risk-Decision: allow`.
- **Response (`200` / `202` — non-allow JSON outcome when step-up required, or `403`/`503` on deny/failure):**
  - `202 Accepted` (`step_up`): `{ "decision": "step_up", "request_id": "string", "reason_code": "STEP_UP_REQUIRED", "message": "string", "risk_level": "medium", "risk_score": 54, "model_version": "string" }`
  - `403 POLICY_DENIED` / `403 FORBIDDEN`: explicit deny, missing allow, expired rule, unapproved document, or high-risk `restrict` decision.
  - `500 DECRYPTION_FAILED`: GCM authentication tag verification failure (fail closed).
  - `503 RISK_SERVICE_UNAVAILABLE`: safe fallback when risk assessment cannot complete.
- **Invariant:** No plaintext is released unless authentication, authorization, risk enforcement, and GCM authentication all succeed.

#### `GET /api/v1/access-requests` & `POST /api/v1/documents/{id}/access-requests` & `POST /api/v1/access-requests/{id}/review`
- **POST create Request:** `{ "operation": "read" | "download", "justification"?: "string" }`
- **POST create Response (`201`):** `{ "access_request": AccessRequest }`
- **GET list Query:** `scope` (`mine` | `incoming` | `all`), `status` (`pending` | `approved` | `rejected`), `page`, `page_size`.
- **GET list Response (`200`):** `{ "items": AccessRequest[], "total": number, "page": number, "page_size": number }`.
- **POST review Request:** `{ "decision": "approved" | "rejected", "review_note"?: "string" }`
- **POST review Response (`200`):** `{ "access_request": AccessRequest, "request_id": "string" }`.
- **Errors:** `400 INVALID_REQUEST`, `401 AUTH_REQUIRED`, `403 FORBIDDEN`, `403 CSRF_INVALID`, `404 RESOURCE_NOT_FOUND`, `409 CONFLICT`.

#### `GET /api/v1/admin/alerts`, `GET /api/v1/admin/alerts/{id}`, `PATCH /api/v1/admin/alerts/{id}`
- **GET list Query:** `severity` (`low` | `medium` | `high`), `status` (`open` | `investigating` | `resolved`), `search`, `page`, `page_size`.
- **GET list Response (`200`):** `{ "items": SecurityAlert[], "total": number, "page": number, "page_size": number }`.
- **GET detail Response (`200`):** `{ "alert": SecurityAlert, "risk_assessment": RiskAssessment | null, "related_events": ActivityEvent[] }`.
- **PATCH Request:** `{ "status": "open" | "investigating" | "resolved", "resolution_note"?: "string" }`.
- **PATCH Response (`200`):** `{ "alert": SecurityAlert, "request_id": "string" }`.
- **Errors:** `401 AUTH_REQUIRED`, `403 FORBIDDEN`, `403 CSRF_INVALID`, `404 RESOURCE_NOT_FOUND`.

#### `GET /api/v1/admin/audit-logs`
- **Query:** `actor_id`, `action`, `resource_type`, `resource_id`, `outcome`, `reason_code`, `correlation_id`, `from`, `to`, `page`, `page_size`.
- **Response (`200`):** `{ "items": AuditLogEntry[], "total": number, "page": number, "page_size": number }`.
- **Errors:** `401 AUTH_REQUIRED`, `403 FORBIDDEN`.

#### `GET/POST /api/v1/admin/users`, `PATCH /api/v1/admin/users/{id}`, `GET/POST /api/v1/admin/departments`, `GET /api/v1/admin/roles`
- **POST user Request:** `{ "employee_code": "string", "name": "string", "email": "string", "password": "string", "role": "employee" | "admin", "department_id": "string" }`.
- **PATCH user Request:** `{ "name"?: "string", "role"?: "employee" | "admin", "department_id"?: "string", "status"?: "active" | "suspended" }`.
- **POST department Request:** `{ "name": "string" }`.
- **Response:** Returns created/updated entity (never returns `password_hash`, secrets, or tokens).
- **Errors:** `400 INVALID_REQUEST`, `401 AUTH_REQUIRED`, `403 FORBIDDEN`, `403 CSRF_INVALID`, `404 RESOURCE_NOT_FOUND`, `409 CONFLICT`.

#### `GET /health` & `GET /api/v1/admin/system-health`
- **`GET /health` (`200`):** `{ "status": "ok", "service": "vaultiq-main-api" }`.
- **`GET /api/v1/admin/system-health` (`200`):**
  ```json
  {
    "main_api": { "status": "ok" },
    "database": { "status": "ok" },
    "risk_service": { "status": "ok", "model_ready": true, "model_version": "vaultiq-iforest-v1" },
    "checked_at": "2026-12-28T10:30:00Z"
  }
  ```

### 5.4 WebSocket notifications (separate from REST)

- **Endpoint:** `WS /api/v1/ws/alerts`
- **Authentication:** Authenticated `HttpOnly` session cookie validated during the WebSocket handshake. Only `admin` role sessions are accepted; unauthorized or non-admin connections are closed immediately with policy violation (`1008`).
- **Direction:** Server-to-client push only (client does not mutate authorization, policies, or alerts over WebSocket).
- **Event envelope:**
  ```json
  {
    "type": "alert.created" | "alert.updated" | "service.health",
    "timestamp": "2026-12-28T10:30:01+05:30",
    "simulated": false,
    "payload": {}
  }
  ```
- **Contract note:** When simulated demo events are emitted, `simulated` MUST be `true` and labeled clearly in the UI.

## 6. Access policy contract (internal Main API)

Example policy payload:

```json
{
  "document_id": "doc_001",
  "sensitivity": "confidential",
  "default_effect": "deny",
  "approval_required": false,
  "expires_at": null,
  "assignments": [
    {
      "subject_type": "user",
      "subject_id": "emp_001",
      "effect": "allow",
      "operations": ["read", "download"],
      "expires_at": null
    },
    {
      "subject_type": "user",
      "subject_id": "emp_009",
      "effect": "deny",
      "operations": ["read", "download"],
      "expires_at": null
    }
  ]
}
```

Rules:
- `sensitivity` must be one of `public`, `internal`, `confidential`, `restricted`.
- `operations` may contain only `read` and/or `download` in V1.
- Default is deny.
- Explicit deny takes precedence over allow.
- Expired assignments are inactive.
- Operation must be explicitly permitted.
- Only owner/authorized administrator can modify policy.
- Policy changes are audited.

## 7. Decision orchestration

Main API must follow this order:

1. Authenticate.
2. Resolve document and requested operation.
3. Evaluate explicit deny and authorization policy.
4. If unauthorized, deny immediately and audit; no decryption.
5. If authorized, call risk service when required.
6. Map risk recommendation to configured enforcement:
   - `allow`: continue only if authorization already passed.
   - `step_up`: **hold for scoped review** or additional verification (includes `SENSITIVE_NO_HISTORY` review holds even when `risk_score < 40`).
   - `restrict`: **deny and alert** (high-risk `risk_score >= 70`; **never cleared by review**).
7. If all checks pass, unwrap DEK and decrypt/authenticate.
8. Deliver document and audit outcome.

## 8. Feature schema ownership

Member 2 owns `risk_service/` and `feature_schema_v1.json` and must provide:
- field name;
- data type;
- unit/window (evaluated in `Asia/Kolkata` / IST);
- source (CERT-derived, live-event-derived, or engineered);
- missing-value handling;
- normalization/scaling;
- model input order;
- schema version.

**Division of responsibility (v2.0):** Feature aggregation lives in the **Risk Intelligence Service** (Member 2). The Main API (Member 1) supplies raw privacy-minimized event metadata in `history.daily` and `history.session` (`null` when unavailable, incomplete, or truncated).

## 9. Contract testing

Create tests for:
- valid normal request with explicit `LOGOUT` session history;
- expired last session (`SESSION_EXPIRED`) returning `session_anomaly_score: null` and `DAILY_ONLY`;
- missing history (`daily: null`, `session: null`) returning `NO_HISTORY` and at least `restrict` for `confidential`/`restricted` documents;
- weekday working-hours cutoffs (`07:29:59`, `07:30:00`, `17:30:00`, `17:30:01` IST transmitted in UTC);
- weekend logins (Saturday/Sunday IST always after-hours);
- missing required field / unknown `contract_version`;
- model not ready;
- risk service timeout;
- non-UTC timestamp rejection;
- repeated request ID/idempotency expectations.

Both members should use the same sample JSON fixtures in `contracts/examples/` and JSON Schemas in `contracts/schemas/`.

## 10. Pending backend implementation (Member 1 — follow-up before v2.0 merge)

1. Emit `LOGOUT` activity event in `activity_logs` on `POST /api/v1/auth/logout` with the original `session_id`.
2. Record `SESSION_EXPIRED` in `activity_logs` (and `audit_logs`) with the original `session_id` when a session reaches the 480-minute maximum lifetime.
3. Map internal `auth_login` rows to `LOGIN_SUCCESS` when serializing `history.*.events` (keep `auth_login` unchanged internally).
4. Replace `aggregate_provisional_features()` in the Main API with a `history.daily` (previous completed IST calendar day) and `history.session` (most recently completed session with `LOGIN_SUCCESS` and terminal event) builder; send `null` for incomplete/unavailable/truncated periods.
5. Normalize all transmitted `event_time` / `window_start` / `window_end` values to UTC (`Z`) and update the `_is_after_hours` helper (if retained for non-ML UI/audit flags) to use `Asia/Kolkata` (IST), Mon–Fri `07:30:00–17:30:00` inclusive, with weekends after-hours.
6. Switch `backend/app/documents/router.py` and `backend/app/risk_client/client.py` from v1 (`RiskAssessmentRequest`) to v2 (`RiskAssessmentRequestV2`) once Member 1 and Member 2 approve this draft.
7. Optionally decide later whether to introduce an idle session timeout (none currently exists).
