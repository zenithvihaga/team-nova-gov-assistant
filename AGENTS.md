# MAGA AI — Global Agent Instructions

## 1. Project Identity

- Project: MAGA AI
- Team: TEAM NOVA
- Competition: AI Kasthiram, DevFest Sri Lanka 2026
- Track: Government Digitalisation
- Vision: රස්තියාදුව නැති හෙටක්
- Product type: Mobile application
- Baseline Scope: 11 features (F01–F11), 37 government services, 5 service groups (authoritative list & future extensions live in `docs/PRODUCT_VISION.md`)
- **5 Service Groups (37 Services):** `DMT` (8), `IMMIGRATION` (6), `DS_GN` (9), `RGD_LAND` (7), `LOCAL_GOV` (7)
- **11 Features:** `F01` Voice Assistant, `F02` Pre-Visit Advisor, `F03` Auto Form Filler, `F04` NIC Scan-to-Guide, `F05` Form Error Checker, `F06` Document Validity Checker, `F07` Snap-to-Explain, `F08` Jargon Simplifier, `F09` Letter & Affidavit Drafter, `F10` Zero-Storage Privacy Shield, `F11` Unclear-Photo Confirmation.

## 2. Primary Objective

Develop an accessible, trustworthy and privacy-conscious AI-powered government service assistant that helps Sri Lankan citizens understand procedures, prepare documents, identify preventable mistakes and reduce unnecessary government office visits.

The final deliverable must be one integrated mobile application.

## 3. Required Project Context

Before starting any task, read:

- docs/PRODUCT_VISION.md
- docs/API_CONTRACTS.md
- docs/SECURITY_PRIVACY.md
- docs/TASK_BOARD.md
- docs/ACCEPTANCE_TESTS.md

Read the role-specific AGENTS.md file relevant to your assigned development area (`ai_prompts/AGENTS.md`, `backend/AGENTS.md`, or `frontend/AGENTS.md`).

If specifications are missing, inconsistent or outdated, report the problem instead of silently inventing a requirement.

## 4. Technology and Architecture

- Preserve the existing Python and FastAPI backend.
- Use modular, maintainable architecture with versioned REST APIs (`/api/v1`).
- Use Pydantic validation for backend data contracts (`backend/app/models/common.py` mirroring `ai_prompts/common/common_schema.json`).
- Integrate Google Gemini (2.5 Flash) through a backend-controlled provider (`AIProvider`), keeping Google Search Grounding OFF for Structured Outputs so no markdown links or `[1]` citations appear inside JSON.
- Load AI prompt artifacts via `ai_prompts/manifest.json` using a configurable `AI_PROMPTS_DIR` path so deployment does not depend on working directory.
- Preserve the approved mobile application framework.
- Use the government service catalog as the authoritative application knowledge base after source verification.
- Do not introduce unnecessary databases, services or frameworks.

## 5. Development Ownership

| Role           | Primary write scope         |
| -------------- | --------------------------- |
| Team Leader    | Shared root files and docs/ |
| Backend Agent  | backend/                    |
| Frontend Agent | frontend/                   |
| AI Agent       | ai_prompts/                 |

Agents may inspect other components for integration purposes but must not modify them without explicit approval.

Shared API contracts, schemas and security policies require coordinated approval.

## 6. Language, Voice & Scope Rules

- Support Sinhala (`si`), Tamil (`ta`) and English (`en`), and accept Singlish and Tanglish input.
- Prompt for language once on first app launch only, persist `preferred_reply_language` (`si`, `ta`, or `en`) in local device preferences (with an optional Settings switcher), and honor it across all sessions without silently switching language based on a follow-up word.
- Include a concise 1–2 sentence `voice_summary` in `reply_language` in every AI response for TTS playback.
- Use accessible, plain, everyday language without unexplained government acronyms or form codes.
- **Scope Split:** F01 (Voice Q&A) and F02 (Pre-Visit Path Advisor) are strictly limited to the confirmed service groups in `docs/PRODUCT_VISION.md`. F03–F09 work universally across any Sri Lankan government form, certificate, or letter (`OTHER_GOV` supported).

## 7. Government Information Accuracy

- Never invent government procedures, fees, office hours, required documents or eligibility rules.
- For F02, AI acts strictly as a Service Router returning `service_id`; backend retrieves verified catalog facts.
- Use verified catalog information and authoritative government sources.
- Represent unknown information explicitly.
- Preserve existing service IDs (`SVC-001`..`SVC-007`) unless an approved migration is required.
- Do not claim official document validity, authenticity or acceptance without sufficient evidence.

## 8. Responsible AI and Privacy

- Use synthetic personal data during development and testing.
- Never expose credentials or log raw PII (NICs, phone numbers, addresses, uploaded images, or OCR text).
- Never guess unclear document fields.
- Apply the F11 clarification workflow (`unclear_fields` + `clarifying_questions`) on photo-based features (F04–F07).
- Follow the F10 privacy requirements across Frontend, Backend, and AI.
- Do not silently replace failed real AI requests with mock results.
- Do not claim absolute privacy or zero external retention without verification.

## 9. Development Workflow

For every assigned task:

1. Read relevant specifications.
2. Inspect existing files.
3. Confirm the current Git branch.
4. Identify dependencies and risks.
5. Present an implementation plan.
6. Obtain human approval.
7. Implement only approved changes.
8. Execute relevant tests.
9. Review the code changes.
10. Report actual results and remaining limitations.

## 10. Git and Safety Rules

- Work only on the assigned branch.
- Do not delete or overwrite existing work without approval.
- Do not commit secrets, personal documents or generated sensitive files.
- Do not use force push.
- Do not automatically merge into main.
- Obtain approval before dependency changes, destructive operations, deployment or paid service usage.

## 11. Definition of Completion

A task is complete only when its implementation, relevant tests, contract compatibility and security requirements have been reviewed.

Mock functionality must be clearly identified.

The application is complete only after the approved acceptance tests pass.

## 12. Conflict Resolution

If project instructions conflict:

- Stop the affected change.
- Identify the conflicting files or requirements.
- Report the issue to the human supervisor.
- Obtain an approved decision.
- Update shared specifications before continuing.

Do not silently resolve product or architecture disagreements.
