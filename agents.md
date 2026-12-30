
# VaultIQ - Project Development Rules

## Project Identity
VaultIQ is a secure document management
prototype combining:
- AES-256-GCM encryption
- User-defined access policies
- Role-based access control
- Behavioural anomaly detection
- Risk-based access safeguards
- Explainable security decisions
- Audit logging

## Technology Stack
Frontend:
- Next.js
- TypeScript
- Tailwind CSS

Main Backend:
- Python
- FastAPI

Database:
- PostgreSQL

ML Service:
- Separate FastAPI service owned by
  another team member.

## Architecture Rules
1. Follow docs/PROJECT_SPEC.md.
2. Follow docs/ARCHITECTURE.md.
3. Follow docs/API_CONTRACT.md.
4. Never invent or silently modify
   documented security policies.
5. Keep frontend, main backend and
   risk service separate.
6. Do not implement ML model training
   inside the main backend.

## Security Rules
1. Explicit deny overrides allow.
2. Default access is deny.
3. ML recommendations cannot grant access.
4. Main backend makes final decisions.
5. ML service never receives document
   contents or encryption keys.
6. Never store uploaded plaintext files
   in persistent storage.
7. Never expose passwords, tokens,
   encryption keys or secrets.
8. Fail safely when risk assessment
   or decryption fails.

## Development Rules
1. Build modular, reusable components.
2. Use TypeScript types properly.
3. Keep API calls separate from UI.
4. Validate all backend inputs.
5. Write tests for security-critical logic.
6. Never overwrite existing work without
   inspecting it first.
7. Explain architectural decisions.
8. Do not install unnecessary dependencies.
9. Ask before changing documented contracts.
10. Never claim mock data is real ML output.
