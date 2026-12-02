# MAGA AI — Product Vision, Scope & Services

## 1. Project Identity

- **Project:** MAGA AI ("රස්තියාදුව නැති හෙටක්" — A Tomorrow Without Wasted Office Visits)
- **Team:** TEAM NOVA (AI Kasthiram, DevFest Sri Lanka 2026 — Track 1: Government Digitalisation)
- **Target Users:** Everyday Sri Lankan citizens interacting with government offices in **සිංහල (`si`)**, **தமிழ் (`ta`)**, **English (`en`)**, **Singlish**, and **Tanglish**.

---

## 2. User Journey Story (How MAGA AI Works)

Consider **Kamal**, a citizen living in **Gampaha**. He needs to renew his Driving Licence at the **Gampaha District Department of Motor Traffic (DMT) office** and also obtain a **Paththiru (පත්තිරු)** extract for a land parcel. Normally, Kamal has to wake up at 5:00 AM, stand in long queues, struggle to understand complex English forms, and often return home empty-handed because a stamp is missing, a signature was forgotten, or a certificate has expired.

With **MAGA AI**, Kamal's journey is completely transformed:

1. **First-Launch Language Lock:** On first app launch only, Kamal sees **සිංහල | தமிழ் | English** and selects **"සිංහල"** (saved in local device preferences so he is never asked again unless changed in Settings). From that moment on, the entire app consistently replies to him in simple, everyday Sinhala.
2. **F01 Multilingual AI Voice Assistant:** Kamal taps the microphone and asks in Singlish: _"Machan mage driving licence eka aluth karanne kohomada?"_
3. **F02 Smart Pre-Visit Path Advisor:** Within seconds, the app identifies the service (`DMT` — Driving Licence Renewal), explains that he should first get a medical certificate, book an online appointment, and visit the Gampaha District DMT office, displays a step-by-step checklist, and reads the summary aloud via **F01 TTS**.
4. **F06 AI Document Validity & Expiry Checker:** Before leaving home, Kamal snaps a photo of his Grama Niladhari (GN) certificate. The AI checks the visible date, stamp, and signature, warning him that it is over 6 months old (expired) and missing a clear seal—saving him a wasted trip.
5. **F08 "පත්තිරු" & Govt Jargon Simplifier:** At the Land Registry, when Kamal encounters a heavy legal term like _"පත්තිරු උද්ධෘතය"_, he taps/scans it and receives a 1-sentence plain-language meaning plus an everyday Sri Lankan example.
6. **F07 Live "Snap-to-Explain" Assistant:** Pointing his camera at a confusing blank English form, Kamal gets simple Step 1, Step 2 instructions in Sinhala showing what goes in each box.
7. **F04 Zero-Storage NIC Scan-to-Guide:** Kamal scans his NIC; without saving his data anywhere, the app maps his details directly to the target form fields.
8. **F11 Smart Unclear-Photo Confirmation:** If the birth year on Kamal's NIC photo is blurred by glare, the AI **never guesses**. It flags `birth_year` in `unclear_fields` and asks Kamal to type or speak to confirm the exact year.
9. **F03 AI Auto Document & Form Filler:** Once confirmed, the app generates a cleanly filled, downloadable/printable **PDF** of the form.
10. **F05 Pre-Submission Error Checker:** When Kamal fills a paper form by hand and takes a photo, the AI checks it before he reaches the counter—catching a missing signature, a blank compulsory field, or a wrong date format.
11. **F09 Official Letter & Affidavit Drafter:** When Kamal needs a formal request letter, he speaks his request and gets a properly formatted Sinhala, Tamil, or English official letter (exportable as a PDF via **F03**).
12. **F10 Zero-Storage Privacy Shield:** As soon as Kamal finishes, his NIC, address, and photos are cleared from memory and never stored in any database or server log.

---

## 3. Confirmed 11 Features Matrix

| ID      | Feature Name                          | Scope                             | Input -> Output                                      | Primary Owners                   |
| :------ | :------------------------------------ | :-------------------------------- | :--------------------------------------------------- | :------------------------------- |
| **F01** | Multilingual AI Voice Assistant       | 5 Depts (Voice Q&A) + All TTS     | Voice Audio -> Voice (TTS) + JSON                    | AI A+B, Backend, Frontend        |
| **F02** | Smart Pre-Visit Path Advisor          | Locked to 5 Depts (37 Services)   | Text/Voice -> Service Routing + Catalog Steps        | AI A (#1), Backend, Frontend     |
| **F03** | AI Auto Document & Form Filler        | Universal (`OTHER_GOV` supported) | Confirmed Fields -> Downloadable PDF                 | AI A+B, Backend PDF, Frontend    |
| **F04** | Zero-Storage NIC Scan-to-Guide        | Universal                         | Synthetic NIC/Doc Photo -> Field Mapping JSON        | AI A (#2), Backend, Frontend     |
| **F05** | Pre-Submission Error Checker          | Universal                         | Filled Form Photo -> Error List JSON                 | AI A (#3), Backend               |
| **F06** | AI Document Validity & Expiry Checker | Universal                         | Certificate Photo -> Validity Observations JSON      | AI B (#1), Backend               |
| **F07** | Live "Snap-to-Explain" Assistant      | Universal                         | Blank Form Photo -> Step-by-Step Guide JSON          | AI B (#2), Frontend              |
| **F08** | "පත්තිරු" & Govt Jargon Simplifier    | Universal                         | Text/Photo -> 1-Sentence Meaning + SL Example        | AI B (#3), Frontend              |
| **F09** | Official Letter & Affidavit Drafter   | Universal                         | Voice/Text -> Formal Letter JSON / PDF               | AI B (#4), Backend PDF, Frontend |
| **F10** | Zero-Storage Privacy Shield           | System-Wide Control               | All PII Inputs -> RAM-only + Redacted Logs           | AI A (#4), Backend, Frontend     |
| **F11** | Smart Unclear-Photo Confirmation      | All Photo Features (F04–F07)      | Blurry/Partial Photo -> `unclear_fields` + Questions | AI A+B, Backend, Frontend        |

---

## 4. Confirmed 5 Service Groups & 37 Services (F01 / F02 Scope)

> **Migration Rule:** Existing baseline IDs (`SVC-001`..`SVC-006`) MUST be preserved in `backend/data/service_catalog.json`. `SVC-007` ("General Certification Assistance") has no 1-to-1 match and must be explicitly retired/migrated. `Mode`: `Both` = Online + Physical, `Physical` = In-person office visit.

### Group 1: `DMT` — Department of Motor Traffic (8 Services)

| Scope ID | Service (English)                             | Mode     | Baseline ID |
| :------- | :-------------------------------------------- | :------- | :---------- |
| 1.1      | Driving Licence Renewal                       | Both     | `SVC-001`   |
| 1.2      | Duplicate Driving Licence                     | Both     | `SVC-002`   |
| 1.3      | New Driving Licence (Learner's & Trial)       | Physical | New         |
| 1.4      | Adding Vehicle Classes                        | Physical | New         |
| 1.5      | Licence Details Update                        | Physical | New         |
| 1.6      | Vehicle Ownership Transfer (Normal / One-Day) | Physical | New         |
| 1.7      | Duplicate CR Book                             | Physical | New         |
| 1.8      | Leasing / Mortgage Deletion                   | Physical | New         |

### Group 2: `IMMIGRATION` — Dept. of Immigration & Emigration (6 Services)

| Scope ID | Service (English)                             | Mode     | Baseline ID |
| :------- | :-------------------------------------------- | :------- | :---------- |
| 2.1      | New Passport (Normal / One-Day / Online)      | Both     | `SVC-003*`  |
| 2.2      | Passport Renewal                              | Both     | `SVC-004`   |
| 2.3      | Lost / Damaged Passport & Request Letter      | Physical | `SVC-005*`  |
| 2.4      | Child Passport (Under 16)                     | Physical | New         |
| 2.5      | Passport Amendments (Name / Profession / NIC) | Physical | New         |
| 2.6      | Emergency Certificates                        | Physical | New         |

### Group 3: `DS_GN` — Divisional Secretariat & Grama Niladhari (9 Services)

| Scope ID | Service (English)                                           | Mode     | Baseline ID |
| :------- | :---------------------------------------------------------- | :------- | :---------- |
| 3.1      | Residency & Character Certificates                          | Physical | `SVC-006*`  |
| 3.2      | Police Clearance GN Endorsement                             | Both     | New         |
| 3.3      | NIC Endorsements (New / Lost / Amendment)                   | Physical | New         |
| 3.4      | Business Name Registration & Renewal                        | Both     | New         |
| 3.5      | Vehicle Revenue Licence (at DS)                             | Both     | New         |
| 3.6      | Income Certificates (Mahapola / Scholarships / Medical Aid) | Physical | New         |
| 3.7      | Senior Citizen ID & Welfare Allowances                      | Physical | New         |
| 3.8      | Aswesuma / Public Assistance & Disaster Relief              | Physical | New         |
| 3.9      | Timber / Tree Felling Permits                               | Physical | New         |

### Group 4: `RGD_LAND` — Registrar General & Land Registry (7 Services)

| Scope ID | Service (English)                              | Mode     | Baseline ID |
| :------- | :--------------------------------------------- | :------- | :---------- |
| 4.1      | Paththiru / Encumbrance Extract Check          | Physical | New         |
| 4.2      | Land Deed Registration & Stamp Duty Guidance   | Physical | New         |
| 4.3      | Birth, Marriage & Death (BMD) Certified Copies | Both     | New         |
| 4.4      | Birth Certificate Amendments                   | Physical | New         |
| 4.5      | Late Birth / Death Registration                | Physical | New         |
| 4.6      | Marriage Registration Guidance                 | Physical | New         |
| 4.7      | Title Document Check                           | Physical | New         |

### Group 5: `LOCAL_GOV` — Municipal / Urban / Pradeshiya Sabha (7 Services)

| Scope ID | Service (English)                               | Mode     | Baseline ID |
| :------- | :---------------------------------------------- | :------- | :---------- |
| 5.1      | Assessment Tax (Varipanam) & Ownership Mutation | Both     | New         |
| 5.2      | Street Line & Building Line Certificates        | Physical | New         |
| 5.3      | Building Plan Approval                          | Physical | New         |
| 5.4      | Certificate of Conformity (COC)                 | Physical | New         |
| 5.5      | Trade Licence                                   | Both     | New         |
| 5.6      | Land Subdivision Approval                       | Physical | New         |
| 5.7      | Local Permit Inquiries                          | Physical | New         |

---

## 5. Known Limitations & Non-Goals

- **No Legal Guarantee:** AI document checks (`F05`/`F06`) provide pre-visit visual observations only and do not guarantee legal validity or official counter acceptance.
- **No Official Fact Invention:** Fees, office hours, and procedures must come from verified catalog entries; unknown values are represented as `null` / `"unknown"`.
- **No Persistent User Database:** User NICs, photos, and addresses are never persisted to a database; demos and tests use synthetic data only.
