# VaultIQ — Project Specification

**Version:** 1.0  
**Status:** Implementation baseline  
**Project type:** Academic prototype

## 1. Project summary

VaultIQ is a secure document-management prototype that combines user-defined document access policies, authenticated document encryption, and employee-behaviour anomaly detection.

The system does **not** inspect document contents to infer confidentiality. The uploader supplies the document's sensitivity and access policy. VaultIQ protects the file cryptographically and evaluates each access request against authorization rules and behavioural risk.

### Core proposition

- Cryptography protects document confidentiality and authenticity.
- Access control determines who may perform which operation.
- Behavioural analytics identifies unusual activity and can trigger additional safeguards.
- Audit records make security decisions traceable.

## 2. Goals

1. Let authenticated employees upload and manage documents.
2. Let document owners define allowed users/groups, denied users, operations, and expiry.
3. Encrypt document bytes before persistent storage using AES-256-GCM.
4. Protect each document's data-encryption key (DEK) with a key-encryption key (KEK).
5. Record relevant employee activity without collecting document plaintext for ML.
6. Assess behavioural anomalies using models trained and evaluated on CERT r5.2-derived features.
7. Explain model outputs and expose alerts to administrators.
8. Enforce authorization and risk decisions in the main backend.

## 3. Roles

### Employee
- Sign in and view their permitted documents.
- Upload a document and specify sensitivity.
- Define or request access according to their ownership/role.
- Request access to documents.
- View their own access history.

### Administrator
- Manage users, roles, and departments.
- Review access requests and security alerts.
- Inspect audit events and risk explanations.
- Revoke access or suspend accounts according to policy.

### Document owner
- Define allowed users/groups and denied users.
- Set operations: view/read, download, edit (only if implemented).
- Set an expiry date and optional approval requirement.
- Change or revoke policy assignments.

## 4. Functional requirements

### FR-01 Authentication
- Support login/logout and securely hashed passwords.
- Enforce role-based authorization on backend routes.
- Do not store plaintext passwords.
- For the prototype, use secure session/token handling and document the chosen approach.

### FR-02 Document upload
- Accept supported file types and enforce a configurable size limit.
- Validate file names and content type; do not trust the client-provided MIME type alone.
- Generate a server-side document ID.
- Collect title, description (optional), sensitivity, owner, and access policy.
- Encrypt file bytes before storing them.
- Never write uploaded plaintext to persistent storage or logs.

### FR-03 User-defined access policy
- Support user and group assignments.
- Support explicit allow and explicit deny.
- Support operations such as read/view and download.
- Support expiry and optional approval.
- Explicit deny overrides allow.
- No matching allow means deny by default.
- Only the owner or an authorized administrator may change a policy.
- A policy change must be audited.

### FR-04 Document retrieval
- Authenticate requester.
- Resolve document and policy.
- Check explicit deny, allow assignment, operation, expiry, and approval state.
- Obtain behavioural risk assessment according to the risk policy.
- Only after all checks pass, unwrap the DEK and decrypt.
- Deliver through an authenticated response; avoid exposing storage paths.
- Record the decision and delivery event.

### FR-05 Cryptography
- Use AES-256-GCM via Python `cryptography`.
- Generate a unique 256-bit DEK per document.
- Generate a fresh 96-bit nonce for every encryption under a given key. Never reuse a nonce with the same key.
- Store ciphertext, nonce, and authentication tag (or the library's combined ciphertext/tag representation).
- Wrap the DEK using a KEK held outside the database and file store.
- Store only wrapped DEKs and key metadata in the database.
- Decryption must fail closed if GCM authentication fails.
- Do not invent a custom cryptographic algorithm.
- Prototype KEK may be injected through environment configuration for local development; production design should use a KMS/HSM.
- Plan key rotation and backup/recovery; do not claim production-grade key management from a local `.env` key.

### FR-06 Activity events
Record privacy-minimized metadata needed for security analytics, such as:
- Pseudonymous employee identifier.
- Event type and timestamp.
- Session identifier.
- Device identifier or pseudonymous device fingerprint.
- Requested document ID and operation (where relevant).
- Access outcome and reason code.
- Coarse context such as after-hours indicator, if justified.

Do not log document contents, encryption keys, passwords, access tokens, or unnecessary personal data.

### FR-07 Risk intelligence
- Provide a separate ML service.
- Accept a documented feature vector, not document contents.
- Return anomaly score(s), risk score, model version, and explanation/reason codes.
- ML output is advisory input to the policy/risk engine; it cannot grant authorization.
- High risk may trigger denial or step-up verification according to configured policy.
- If the risk service is unavailable, apply a documented fail-closed or restricted fallback for protected operations; never silently bypass authorization.

### FR-08 Alerts and audit
- Show suspicious activity and access decisions to administrators.
- Preserve append-oriented audit events for login, upload, policy changes, access requests, approvals, denials, decryption/delivery, and administrative actions.
- Restrict audit-log access.
- Do not present ordinary application logs as tamper-proof audit evidence.

## 5. Non-functional requirements

- Security: server-side authorization, safe key handling, input validation, secure transport in deployment.
- Privacy: ML receives behavioural features only; no plaintext document or key material.
- Reliability: risk-service errors and decryption errors fail safely.
- Performance: measure upload/download latency and risk-service latency.
- Maintainability: separate frontend, main API, risk service, and shared contracts.
- Explainability: show model version and meaningful feature contributions where supported.
- Reproducibility: save preprocessing configuration, feature schema, model parameters, and evaluation results.

## 6. Out of scope for first prototype

- Automatic NLP/OCR document-content classification.
- Blockchain storage.
- Deep learning requiring GPU.
- Enterprise-wide SSO/identity federation.
- Production KMS/HSM integration unless available.
- Distributed cloud deployment.
- Full document co-editing/version-control workflow.

## 7. Acceptance criteria

1. An employee can upload a document and define an access policy.
2. Stored document bytes are ciphertext, not plaintext.
3. An unauthorized user cannot retrieve or decrypt the file.
4. Explicit deny overrides an otherwise applicable allow.
5. A permitted user can retrieve a file and the decrypted bytes match the original.
6. Modified ciphertext or invalid authentication tag causes decryption failure.
7. Every relevant access decision creates an audit event.
8. The main backend calls the risk service using the agreed contract.
9. Risk service returns a valid response for normal and anomalous test inputs.
10. Administrator can inspect alerts and explanations.
11. Model evaluation is reported using precision, recall, F1, confusion matrix, and false-positive analysis where labels permit.
12. Real-time claims are limited to event-driven/near-real-time processing demonstrated by the application.

## 8. Important dataset limitation

CERT r5.2 is historical simulated insider-threat activity, not a live feed from VaultIQ. The team must inspect the selected daily and session files, understand their columns/aggregation, and build a mapping from live application events to compatible features. Do not assume every example feature in the design exists in both files. Document any proxy features and limitations.

## 9. Demo scenarios

- Normal authorized access: policy allows and risk is low.
- Unauthorized user: access denied regardless of low anomaly score.
- Explicitly denied user: denied even if another rule grants access.
- Authorized but suspicious activity: step-up verification or temporary restriction.
- Tampered ciphertext: authenticated decryption fails.
- Risk service unavailable: protected access follows documented safe fallback.
