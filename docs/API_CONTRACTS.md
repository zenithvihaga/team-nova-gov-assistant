# MAGA AI — Architecture & API Contracts

## 1. System Architecture & Execution Flow

`Mobile App (Frontend)` -> `FastAPI Validation & Privacy Guard (Backend)` -> `Catalog Lookup / Deterministic Rules` -> `AIProvider (Mock or Gemini 2.5 Flash)` -> `Pydantic & Semantic Validation` -> `Typed JSON / PDF / Audio -> Mobile App`

### Key Cross-Cutting Rules

- **F02 Service-Routing Architecture:** AI returns `service_id` (from `SVC-001`..`SVC-037`), `detected_language`, `preferred_reply_language`, `needs_clarification`, `clarifying_questions`, `voice_summary`, and `confidence`. Backend retrieves verified steps, checklists, and fees from `backend/data/service_catalog.json` (pending facts remain `null` / `"unknown"`).
- **Persistent Language Lock:** Frontend prompts for language on first launch only, persists `preferred_reply_language` (`"si" | "ta" | "en"`) in local device preferences (with an optional Settings switcher), and sends it automatically on every API call. Backend passes it to AI, and AI strictly replies in that language even if the user types a follow-up in another language.
- **F11 Clarification Loop (F04–F07):** If any image field is blurry or unreadable, AI sets `status: "needs_clarification"`, populates `unclear_fields`, and asks `clarifying_questions`. Frontend collects user confirmation and re-submits before final form filling or checking.
- **Mock / Gemini Parity:** `MockProvider` (`AI_PROVIDER=mock` default) and `GeminiProvider` (`google-genai`, Gemini 2.5 Flash, Google Search Grounding OFF) must return the exact same typed contracts.

---

## 2. Canonical Response Envelope

Defined in `ai_prompts/common/common_schema.json` and mirrored in `backend/app/models/common.py` (`extra="forbid"`).

- **Server-injected fields:** `contract_version` (e.g., `"1.0.0"`), `feature_id` (`"F01"`..`"F11"`), `request_id` (UUID/trace ID).
- **Core fields:**
  - `status`: `"success" | "needs_clarification" | "out_of_scope" | "error"`
  - `detected_language`: `"si" | "ta" | "en" | "singlish" | "tanglish"`
  - `preferred_reply_language`: `"si" | "ta" | "en"`
  - `department`: `"DMT" | "IMMIGRATION" | "DS_GN" | "RGD_LAND" | "LOCAL_GOV" | "OTHER_GOV" | "UNKNOWN"`
  - `pii_redacted`: `boolean` (computed/verified by Backend privacy pipeline)
  - `confidence`: `number` (`0.0` to `1.0`, model uncertainty estimate — never official proof)
  - `voice_summary`: `string` (1–2 warm spoken sentences in `preferred_reply_language` for TTS)
  - `data`: typed feature-specific payload or `null`
  - `unclear_fields`: `string[]` (unreadable image fields requiring user confirmation)
  - `clarifying_questions`: `string[]` (non-empty when `status == "needs_clarification"`)
  - `disclaimer`: `string` (short reminder in `preferred_reply_language`)

---

## 3. API Endpoints (`/api/v1`)

### Existing GET Baseline (Retain Unchanged)

- `GET /` -> `{"message": "Welcome to MAGA AI Backend"}`
- `GET /health` -> `{"status": "ok"}` (liveness only)
- `GET /api/v1/service-groups` -> `ServiceGroup[]`
- `GET /api/v1/services` (optional `?group_id=`) -> `GovernmentService[]`
- `GET /api/v1/services/{service_id}` -> `GovernmentService` (`404` if unknown)

### Feature POST Routes (`Content-Type: application/json` or `multipart/form-data`)

| Feature     | Method & Path                           | Request Payload                                                               | Response Output                                                                |
| :---------- | :-------------------------------------- | :---------------------------------------------------------------------------- | :----------------------------------------------------------------------------- | -------------------------------------------------------------- |
| **F02**     | `POST /api/v1/advisor`                  | `{text, preferred_reply_language}`                                            | Common envelope + `service_id`, `verification_status`, catalog steps/checklist |
| **F04**     | `POST /api/v1/documents/scan-to-guide`  | Image + `{service_id, form_template_id, consent, preferred_reply_language}`   | Extracted field mappings + `unclear_fields`                                    |
| **F05**     | `POST /api/v1/documents/check-form`     | Filled image + `{form_template_id, preferred_reply_language}`                 | `errors[{field_id, code, severity, observation}]` + `unclear_fields`           |
| **F06**     | `POST /api/v1/documents/check-validity` | Certificate image + `{service_id, document_type, preferred_reply_language}`   | Date/stamp/signature observations + `valid/expired/unknown` + `unclear_fields` |
| **F07**     | `POST /api/v1/documents/explain-form`   | Blank form image + `{preferred_reply_language}`                               | `form_id                                                                       | null`, ordered Step 1..N field explanations + `unclear_fields` |
| **F08**     | `POST /api/v1/language/simplify`        | `{text, preferred_reply_language}` (or image)                                 | `term`, 1-sentence `simple_meaning`, Sri Lankan `example`                      |
| **F09**     | `POST /api/v1/letters/draft`            | `{purpose, service_id?, fields, preferred_reply_language}`                    | Typed draft sections + `missing_fields` + `review_required`                    |
| **F03**     | `POST /api/v1/forms/fill`               | `{template_id, template_version, confirmed_fields, preferred_reply_language}` | Validated field-map JSON (user-confirmed values only)                          |
| **F03/F09** | `POST /api/v1/exports/pdf`              | Reviewed fields/draft + `template_version`                                    | `application/pdf` binary (`Cache-Control: no-store`, Sinhala/Tamil Noto fonts) |
| **F01**     | `POST /api/v1/voice/transcribe`         | Audio + `{language_hint, preferred_reply_language}`                           | `transcript`, `detected_language`, uncertainties                               |
| **F01**     | `POST /api/v1/voice/speak`              | `{text, preferred_reply_language}`                                            | Supported audio MIME binary (JSON error on failure)                            |

---

## 4. Media Limits & Error Contract

- **Upload Bounds:** Images `<= 5 MB` (decoded `<= 20 MP`, JPG/PNG/WEBP); Audio `<= 10 MB` (`<= 60 s`).
- **Timeout Budgets:** `20 s` for text routes; `30 s` for image/audio routes; max 1 retry for transient `429`/`5xx`.
- **Error Envelope (for HTTP `4xx`/`5xx`):**
  ```json
  {
    "contract_version": "1.0.0",
    "feature_id": "F02",
    "request_id": "req-001",
    "status": "error",
    "data": null,
    "error": {
      "code": "AI_TIMEOUT",
      "message": "කරුණාකර නැවත උත්සාහ කරන්න.",
      "retryable": true
    }
  }
  ```
