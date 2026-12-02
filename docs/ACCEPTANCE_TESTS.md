# MAGA AI — Acceptance Tests & Release Sign-Off (06 Dec 2026)

> **Rule:** Run all feature checks on the tagged release candidate and a **physical mobile device** using **synthetic data only**. A mandatory gate failure cannot be marked complete.

---

## 1. Feature Acceptance Criteria (`F01`–`F11`)

| ID      | Feature               | Minimum Pass Evidence                                                                                                                           | Owners         | Status |
| :------ | :-------------------- | :---------------------------------------------------------------------------------------------------------------------------------------------- | :------------- | :----- |
| **F01** | Multilingual Voice    | `si/ta/en` reply path works; clear & unclear audio handled; TTS `voice_summary` plays cleanly (or shows explicit unavailable state).            | AI A+B, BE, FE | [ ]    |
| **F02** | Pre-Visit Advisor     | Correct `service_id` across 37 services; catalog facts only (pending -> `unknown`); ambiguity -> `needs_clarification`; `out_of_scope` handled. | AI A, BE       | [ ]    |
| **F03** | Auto Form Filler      | Known template/version; user-confirmed fields only; downloaded PDF opens cleanly with valid Sinhala/Tamil Noto glyphs.                          | AI A+B, BE, FE | [ ]    |
| **F04** | NIC Scan-to-Guide     | Synthetic NIC/doc fields mapped accurately in-memory; raw PII boundary & confirmation demonstrated.                                             | AI A, BE, FE   | [ ]    |
| **F05** | Form Error Checker    | Missing signature, blank compulsory field, and wrong date format detected; blurry image NOT marked complete.                                    | AI A, BE       | [ ]    |
| **F06** | Validity Checker      | Date, stamp, and signature observations separated; absent date/rule -> `unknown`; no legal authenticity guarantee claimed.                      | AI B, BE       | [ ]    |
| **F07** | Snap-to-Explain       | Correct Step 1..N sequence on blank form photo; unclear/unsupported form triggers retake/clarify in `si/ta/en`.                                 | AI B, FE       | [ ]    |
| **F08** | Jargon Simplifier     | 1-sentence plain meaning + everyday Sri Lankan example (e.g., "පත්තිරු"); original meaning preserved.                                           | AI B, FE       | [ ]    |
| **F09** | Letter Drafter        | Purpose/recipient confirmed; missing details questioned; editable preview + draft PDF (no fake stamps/signatures).                              | AI B, BE, FE   | [ ]    |
| **F10** | Privacy Shield        | Synthetic PII canaries absent from server logs, traces, temp files, and mobile cache across success/error/cancel paths.                         | AI A, BE, FE   | [ ]    |
| **F11** | Unclear-Photo Confirm | Blurry/cropped photo returns `status: "needs_clarification"` + `unclear_fields` popup; NEVER guesses blurred values.                            | AI A+B, BE, FE | [ ]    |

---

## 2. Engineering & Multilingual Quality Gates

- **Intent Routing Evaluation:** Test `37 services × 5 input styles (si, ta, en, Singlish, Tanglish) = 185 utterances` + ambiguous, out-of-scope, and prompt-injection cases. Target: **`>= 90%`** exact `service_id` accuracy; **`100%`** schema pass.
- **Language Lock Gate:** Select `si` on first launch, send an English follow-up word, and verify reply stays in `si`.
- **Contract Parity:** `pytest -v` passes all tests including `test_common_contracts.py` (`common_schema.json` == `common.py`).
- **Real Gemini Smoke Test:** At least one full end-to-end flow verified against the live Gemini 2.5 Flash API (mock-only demo cannot pass).
- **Safe Failure States:** `400/413/415/429/502/503/504` return safe JSON error messages with zero stack traces or raw PII.

---

## 3. Team Sign-Off Record (06 Dec 2026)

| Role                        | Decision | Date | Notes / Blockers |
| :-------------------------- | :------- | :--- | :--------------- |
| **AI Member A (Team Lead)** | Pending  | —    |                  |
| **AI Member B (Co-AI)**     | Pending  | —    |                  |
| **Backend Owner**           | Pending  | —    |                  |
| **Mobile Frontend Owner**   | Pending  | —    |                  |
