# Role: AI & Prompt Engineering Agent (`ai_prompts/`)

Read root `AGENTS.md` and `docs/API_CONTRACTS.md` before making changes.

## 1. Strict Boundaries

- **Allowed Edits:** ONLY `ai_prompts/` (`member_a/`, `member_b/`, `shared/`, `common/`, `manifest.json`).
- **Forbidden Edits:** NEVER edit `backend/`, `frontend/`, or `docs/`.
- **Branch Rule:** AI Member A works on `feature/ai-member-a`; AI Member B works on `feature/ai-member-b`; reviewed artifacts merge to `feature/ai-prompts`.

## 2. Standard Feature Folder Layout

Every AI feature folder MUST contain these exact 4 files:

- `system_instruction.txt` — Rules, scope, language lock (`preferred_reply_language`), F11 no-guess rule, JSON-only output.
- `schema.json` — OpenAPI schema subset compatible with Google AI Studio & `google-genai` Structured Outputs (Gemini 2.5 Flash). ONLY use keys: `type`, `properties`, `required`, `items`, `enum`, `description`, `nullable`. NEVER use `"type": [...]` arrays, `title`, `$schema`, `additionalProperties`, `minimum`, `maximum`, `minLength`, `maxLength`, `maxItems`, or `pattern`.
- `sample_output.json` — Verified synthetic example matching `common_schema.json` + feature `data` payload.
- `test_cases.json` — Synthetic happy-path, blurry-photo (`unclear_fields`), ambiguous, and out-of-scope cases.

## 3. Core Prompt Rules

- **Canonical Contract:** Align all outputs with `ai_prompts/common/common_schema.json` (`preferred_reply_language`, `voice_summary`, `unclear_fields`, `clarifying_questions`, `disclaimer`).
- **Gemini Schema Rule (`schema.json`):** Every feature `schema.json` MUST ONLY use the 7 Google AI Studio allowed keys (`type`, `properties`, `required`, `items`, `enum`, `description`, `nullable`). Use single-string `"type"` values only (ban `"type": [...]` arrays), `"nullable": true` for nullable fields, string-only `"enum"` arrays (no `null` in `enum`), and NEVER include `title`, `$schema`, `additionalProperties`, `minimum`, `maximum`, `minLength`, `maxLength`, `maxItems`, or `pattern`.
- **F02 Routing Only (`01_pre_visit_advisor/`):** Locked to 5 departments (37 services). Return `service_id` (`SVC-001`..`SVC-006`, `SVC-008`..`SVC-038`; `SVC-007` retired) and let Backend supply verified steps/fees.
- **F03–F09 Universal:** Support `OTHER_GOV` for any Sri Lankan government form, certificate, or letter.
- **F11 Unclear Photo (`F04`, `F05`, `F06`, `F07`):** Follow `shared/11_unclear_photo_confirmation/uncertainty_rule.txt`—NEVER guess blurry fields.
- **F10 & Strict JSON:** Never echo raw NICs, phones, or addresses in `voice_summary` or notes. Keep Google Search Grounding OFF.
