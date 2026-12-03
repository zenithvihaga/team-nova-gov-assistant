# MAGA AI — Synchronized Sprint Task Board (02–06 Dec 2026)

## 1. Approved Architecture Decisions

- **Scope Split:** `F01` (Voice Q&A) & `F02` (Pre-Visit Path Advisor) locked to 5 Departments (37 services); `F03`–`F09` universal (`OTHER_GOV` supported).
- **Canonical Contract:** `ai_prompts/common/common_schema.json` is the single source of truth; `backend/app/models/common.py` mirrors it with automated compatibility tests.
- **Catalog Migration:** Preserve existing `SVC-001`..`SVC-006` IDs; explicitly retire/migrate `SVC-007` ("General Certification Assistance") when expanding to 37 services.
- **Configurable Prompt Path:** `PromptLoader` reads `AI_PROMPTS_DIR` from config so cloud/local deployments never fail.
- **First-Launch Language Lock:** Prompt for `si | ta | en` on first app launch only; persist `preferred_reply_language` in local device preferences (with optional Settings switcher).
- **Git Branches:** `feature/ai-member-a` & `feature/ai-member-b` -> `feature/ai-prompts`; `backend`; `frontend` -> `integration` -> `main`.

---

## 2. Synchronized Daily Sprint Plan & Exit Gates

### 02 Dec (Day 1) — Environment Setup + First Vertical Slice (`F02` & `F08`)

- [ ] **AI Member A:** Finalize `common_schema.json`, `sample_response.json`, `manifest.json`, `01_pre_visit_advisor/` (`F02` routing), and `11_unclear_photo_confirmation/` (`F11`).
- [ ] **AI Member B:** Build & test `03_jargon_simplifier/` (`F08` — 1-sentence meaning + SL example) with `si/ta/en` synthetic samples.
- [ ] **Backend:** Expand `service_catalog.json` to 37 services, build `MockProvider` + `GeminiProvider` (Search Grounding OFF), `POST /api/v1/advisor`, and `POST /api/v1/language/simplify`.
- [ ] **Frontend:** Build first-launch Language Selector (`si|ta|en`), F02 advisor screen, and F08 jargon screen wired to Backend.
- **Day 1 Exit Gate:** At least one synthetic real Gemini `F02` or `F08` request works end-to-end on a physical mobile device.

### 03 Dec (Day 2) — Camera & Document Intelligence (`F04`–`F07` + `F11`)

- [ ] **AI Member A:** Build & test `02_nic_scan_to_guide/` (`F04`) and `03_form_error_checker/` (`F05`) with `F11` `unclear_fields`.
- [ ] **AI Member B:** Build & test `01_document_validity_checker/` (`F06`) and `02_snap_to_explain/` (`F07`) with `F11` `unclear_fields`.
- [ ] **Backend:** Implement upload limits (`<= 5 MB` image), magic-byte checks, `clarification.py` (`F11`), redaction boundary, and `/api/v1/documents/*` POST routes.
- [ ] **Frontend:** Camera capture/retake UI, F11 Clarification Popup (confirming blurry fields), and error highlighting UI.
- **Day 2 Exit Gate:** Synthetic image flows `F04`–`F07` work on mobile; oversized/corrupt files rejected cleanly; F11 clarification loop verified.

### 04 Dec (Day 3) — Voice, Form Filling & Official Letters (`F01`, `F03`, `F09`)

- [ ] **AI Member A+B:** Build & test `shared/01_voice_assistant/` (`F01` audio input + `voice_summary` TTS) and `shared/03_auto_form_filler/` (`F03`).
- [ ] **AI Member B:** Build & test `04_official_letter_drafter/` (`F09` formal letter JSON for PDF).
- [ ] **Backend:** Implement STT/TTS adapters (`/api/v1/voice/*`), `/api/v1/forms/fill`, and `/api/v1/exports/pdf` with Sinhala/Tamil Noto fonts and `Cache-Control: no-store`.
- [ ] **Frontend:** Mic capture, Speaker (🔊) TTS playback, form preview, and PDF download/share UI.
- **Day 3 Exit Gate:** `F01`, `F03`, and `F09` complete synthetic flows on mobile; downloaded Sinhala/Tamil PDFs open cleanly with valid glyphs.

### 05 Dec (Day 4) — Integration Freeze & Multilingual Evaluation

- [ ] **AI A+B:** Freeze all prompt/schema versions in `manifest.json`; run 185-utterance multilingual evaluation (`>=90%` F02 routing accuracy, `100%` schema pass).
- [ ] **Backend:** Full `pytest -v` regression, clean-machine install check, deployment target + HTTPS/LAN verification.
- [ ] **Frontend + Team:** Physical-device matrix test across all 11 features, privacy negative tests, and 3-minute Buildathon demo rehearsal.
- **Day 4 Exit Gate:** Release candidate tagged on `integration`; zero critical blockers.

### 06 Dec (Day 5) — Physical-Device Acceptance Sign-Off (`F10` & `docs/ACCEPTANCE_TESTS.md`)

- [ ] **All Team:** Execute `docs/ACCEPTANCE_TESTS.md` on a physical mobile device, verify zero PII in logs/cache, and sign off for **10 Dec** Buildathon submission.
