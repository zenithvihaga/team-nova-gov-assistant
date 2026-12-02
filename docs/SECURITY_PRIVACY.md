# MAGA AI — Security & Zero-Storage Privacy Specification (F10)

> **Core Principle:** F10 (`Zero-Storage Privacy Shield`) is a **system-wide engineering control** across Frontend, Backend, and AI—not merely a prompt instruction or a `pii_redacted=true` flag.

---

## 1. Frontend Controls (Mobile App)

- **Explicit Consent & Purpose Notice:** Request camera and microphone permissions only when needed, displaying a clear notice explaining why the media is captured.
- **No Persistent Media Cache:** Do not cache NIC, passport, or certificate images in persistent app storage, analytics, or crash-reporting payloads. Clear temporary preview/cropped files immediately after submission or cancellation.
- **Truthful Privacy Badge:** Display the "Zero-Storage Protected" badge only when backend privacy controls are active; inform the user clearly when they choose to save/share a downloaded PDF on their own device.

---

## 2. Backend Controls (FastAPI)

- **Ingress Upload Validation (`app/utils/uploads.py`):**
  - Enforce size and dimension bounds at ingress (before full decoding): Images `<= 5 MB` (decoded `<= 20 MP`, JPG/PNG/WEBP); Audio `<= 10 MB` (`<= 60 s`).
  - Validate MIME types, magic bytes, and actual file decoding; reject corrupt or mismatched files cleanly (`413`/`415`).
- **In-Memory Processing & Guaranteed Cleanup:**
  - Process uploads in bounded memory/request scope and clean up temporary buffers on ALL paths (`success`, `error`, `timeout`, `cancel`).
  - Concurrent requests must never share or mix document buffers.
- **Zero-PII Logging & Traces (`app/security/redaction.py`):**
  - Use a strict metadata allowlist for logs: `request_id`, `feature_id`, `status`, `duration_ms`, `model_version`, `prompt_version`.
  - **NEVER** log request bodies, OCR text, audio transcripts, NIC numbers, names, phone numbers, or addresses. Never return stack traces or raw PII in error responses.
- **Secrets & Safe Responses:**
  - Store `GEMINI_API_KEY` and secrets in server environment variables / `.env` only (`.env.example` contains placeholders only; never commit `.env`).
  - Serve generated PDFs and audio with `Cache-Control: no-store`. Reject arbitrary URL fetches or user-supplied file paths.

---

## 3. AI & Demo Data Controls

- **Minimal Cloud Context & Structured Outputs:** Send only the minimal image/text needed for the task, with Google Search Grounding OFF for Structured Outputs.
- **Synthetic Data Only (Sprint & Demo Rule):** Use **only synthetic/dummy NICs, names, addresses, and sample documents** during development, testing, and live Buildathon demos. Never send real citizen PII to unpaid/demo AI endpoints.
- **Honest External Retention Disclosure:** Do not claim "external AI providers retain zero data" without verified enterprise/paid data-retention agreements. State clearly that MAGA AI stores zero user data in its own database or server logs.
