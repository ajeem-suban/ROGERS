# ROGERS — Privacy & Regulatory Awareness

**Last Updated:** 2026-12-09

**Important Disclaimer:** Technical safeguards (encryption, access isolation, data export, and account deletion) support privacy-by-design, **but do not by themselves constitute formal legal compliance or certification** under any jurisdiction. Before deploying ROGERS for external users or in production, a qualified legal/privacy professional must review your specific deployment, notices, and operational procedures.

---

## 1. Applicable Legal & Regulatory Frameworks

### A. India — Digital Personal Data Protection Act, 2023 (DPDP Act)

When processing digital personal data within the scope of India's DPDP Act, 2023 and its applicable Rules and commencement notifications:

- **Potential Legal Obligations (depending on applicability):**
  - Establish an applicable lawful basis, such as valid consent or a permitted legitimate use under the Act.
  - Provide clear privacy notices explaining the personal data collected and the purposes of processing.
  - Follow applicable purpose limitation and data minimization requirements.
  - Implement reasonable security safeguards to prevent personal data breaches.
  - Fulfil applicable breach notification obligations to the Data Protection Board of India and affected Data Principals, as prescribed by applicable rules.
  - Respect applicable Data Principal rights, including access, correction, updating, erasure, and grievance redressal.

- **How ROGERS Supports These Principles:**
  - Collects account fields (`id`, `google_sub`, `email`, `display_name`, `picture_url`), user preferences, and user-submitted encrypted API credentials.
  - Provides `/api/privacy/data-summary`, `/api/privacy/export`, `/api/privacy/profile`, `/api/privacy/preferences`, `/api/privacy/deactivate`, and `/api/privacy/account`.
  - The account deletion endpoint removes live account data, with project deletion controlled by an explicit request option.

### B. European Union / EEA — GDPR (where applicable)

If ROGERS is deployed in circumstances where the GDPR applies:

- **Potential Legal Obligations:**
  - Establish an appropriate lawful basis for processing (Article 6).
  - Provide transparent privacy information (Articles 12–14).
  - Follow data minimization and storage limitation principles (Article 5).
  - Implement appropriate security measures (Article 32).
  - Respect applicable data subject rights, including access, rectification, erasure, and portability (Articles 15–20).
  - Fulfil applicable personal data breach notification obligations (Articles 33–34).

- **Third-Party Providers:**
  - ROGERS may use Google Identity Services for authentication and external AI providers such as OpenAI, Google Gemini, Anthropic, Groq, and Hugging Face.
  - These providers process data under their respective terms, privacy policies, and service arrangements.
  - Their legal roles (such as controller or processor) depend on the specific processing activity and contractual relationship. They should not automatically be assumed to have the same legal role.
  - Users and operators should review each provider's data handling, retention policies, and API terms before transmitting personal or confidential information.

---

## 2. Distinction: Legal Obligations vs. Security Practices vs. Optional Features

| Category | Item | Status in ROGERS |
|----------|------|------------------|
| **Deployment-specific Legal Obligations** | Privacy notice, applicable consent or lawful-basis requirements, grievance contact, and breach response | Partially implemented. ROGERS provides an in-app privacy notice acknowledgment mechanism. The operator must supply deployment-specific legal notices, contact details, and operational procedures. |
| **Recommended Security Practices** | AES-256-GCM envelope encryption, DPAPI Master Key sealing, HTTP-only cookies, CSRF protection, and audit logging | Implemented in the application; production configuration and operational effectiveness must be independently verified. |
| **Optional Product Features** | Google OAuth Sign-In, per-user encrypted API key vault, and JSON data export | Implemented. Google Sign-In requires the operator to configure a valid OAuth Client ID. |

---

## 3. Data Retention & Backup Limitations

- **Live Account Deletion (`DELETE /api/privacy/account`):** Removes the user's profile, Google subject index entry, preferences, active and revoked sessions, isolated encrypted vault files (`.vault.json` and `.bak`), and user-identifying audit events from the application's live stores.

- **Optional Project Deletion:** User-owned projects and their associated workspace files and delivery packages are deleted only when the deletion request explicitly enables `delete_owned_projects`. If this option is not enabled, project data is retained.

- **Backup Limitation:** Account deletion does not automatically erase historical filesystem snapshots, external operating system backups, or cloud backups. Operators must establish and enforce a documented backup retention and purge policy. A maximum retention period of 30 days is a recommended operational target where appropriate, not an automatic ROGERS deletion mechanism or a universal statutory requirement.

- **Storage Erasure Limitation:** Deleting application records and files does not guarantee forensic erasure from storage media, historical copies, or previously created backups.

- **Data Export Limitation:** The JSON export includes account information, preferences, credential metadata, owned projects, and available audit events. Decrypted API keys are intentionally excluded for security.

---

## 4. Items Requiring Human / Legal Review Before Public Deployment

1. Draft and publish deployment-specific Privacy Notices and Terms of Use, identifying the responsible Data Fiduciary or Controller, as applicable, and providing required grievance or privacy contact details.
2. Configure HTTPS/TLS termination (`ROGERS_COOKIE_SECURE=true`) and restrict `ROGERS_CORS_ORIGINS` to trusted origins.
3. Define an incident and personal data breach response procedure aligned with applicable local laws and regulations, including relevant DPDP requirements, GDPR obligations where applicable, and CERT-In directions where applicable.
4. Establish documented data retention, backup expiration, and deletion procedures.
5. Review third-party AI provider data handling and authentication arrangements before processing external users' information.

---

**Compliance Notice:** This document describes ROGERS' technical privacy features and areas requiring operational or legal attention. It is not a legal opinion, compliance certification, or guarantee of compliance with any particular law.