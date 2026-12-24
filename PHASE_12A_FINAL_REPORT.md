# PramaanLens AI — Phase 12A final acceptance

23 December 2026 · Local Windows verification · Approved for the Phase 13 source release

## Corrections

- The generic formatter mapped every SUCCESS, including lowercase audit outcomes, to an OCR description. Generic success now displays “Success”. Only OCR uses “Readable Text Extracted”. The Playwright run checked both Human Review Recorded and Evidence Uploaded against real temporary-workspace events. No stored values changed.
- Overview, Case Management and Cross-Document Check now show a swipe and arrow-key hint when their table overflows. The region becomes keyboard focusable. At 1366×768, case badges wrap and Inspect and Delete stack in a pinned column. The screenshot shows all three pairs in full. On mobile the last column is reached by horizontal scrolling.
- The forensic return link uses #C7D2FE on #1C2030, a calculated contrast ratio of 10.84 to 1. The case picker and return link have lighter keyboard focus indicators. Existing shortcuts and reduced-motion rules remain.
- Windows evaluation completed its checks but stalled at shutdown. Removing the forced exit and releasing model resources alone did not resolve it. A one-specimen probe isolated a working OpenCL setting. The Windows CLI now disables the OpenCV OpenCL runtime before importing the demo library and returns through SystemExit. This setting is confined to the evaluation process. All prior specimen and comparison checks remain. Earlier stalled diagnostic launchers required manual cleanup. Final acceptance runs needed no forced termination.

## Results

| Check | Result |
|---|---|
| Existing backend suite | 46 passed in 288.09 s, exit 0. Unique temporary pytest directory, cache disabled. |
| New evaluator subprocess tests | 2 passed in 58.22 s, exit 0. The normal child exited 0. One deliberately misdirected sample request caused exit 1 with the expected failure message. Both comparisons still ran. |
| Direct evaluation | 12 of 12 specimens and both comparisons passed, natural exit 0. Consistent pair had 3 matches and 0 conflicts. Inconsistent pair had 1 match and 2 conflicts. |
| TypeScript and production build | npm run build ran tsc --noEmit and Vite 6.4.6, exit 0. 2,271 modules, 8.19 s Vite build. |
| Standard Playwright workflow | PLAYWRIGHT_QA_PASS, exit 0. Zero console errors and zero unexpected HTTP errors under the runner filters. Includes bootstrap, intake, officer decision, PDF download, forensic shortcuts, comparison, audit, account creation and isolated case deletion. |
| Responsive checks | 30 of 30 page and viewport combinations passed document and main-width checks. Tested keyboard scrolling where overflow occurred and action bounds at both desktop scroll extremes and the mobile right edge. |
| Demo roles | All three independent browser contexts passed, exit 0. See coverage below. |
| Screenshots | 34 PNG files verified. All 30 matrix images have the requested width and at least the viewport height. The runner waited for transient notifications to disappear. |
| git diff --check | Passed, exit 0. Git reported Windows line-ending notices. |

## Role verification

The demo runner used one newly created temporary database shared by three separate browser contexts for access checks. The standard workflow used a separate temporary database. Passwords were generated for each run. Each role selected its demo tile, verified the username and blank password, signed in, checked navigation, signed out and received 401 from the session endpoint. Authorization checks used the corresponding browser session and CSRF token unless testing its absence.

| Role | Allowed | Restricted |
|---|---|---|
| Administrator | Opened user provisioning, listed users, verified the chain and screened a fictional passport | Screening without CSRF proof returned 403 |
| Screening officer | Screened and opened own passport and saw only own case | Admin case absent from UI and list. Direct detail, image, PDF, deletion, own-case review, user management and global chain verification returned 403 |
| Reviewer | Saw both cases, verified chain, exported PDF and recorded a decision through the UI | Intake hidden. Screening, deletion and user management returned 403 |

The existing backend suite also covers isolation between two officers. An initial browser test created a case outside the UI and read stale page state. The final test uses the screening controls for both case creators.

## Files changed during Phase 12A

- Frontend under `frontend/src/` — `design/formatters.ts`, `components/ui/ScrollTable.tsx` (new), `index.css`, and `pages/{CasesPage,CrossDocumentPage,OverviewPage,ForensicLabPage,ScreeningResultsPage}.tsx`.
- Verification under `backend/scripts/` — `eval_phase9c.py`, `playwright_e2e_qa.py`, `verify_phase11c_full.py` and new `verify_demo_roles.py`. New tests in `backend/tests/test_phase12a_eval_exit.py`.
- Documentation and captures — `README.md`, `DESIGN_SYSTEM.md`, `PHASE_12A_FINAL_REPORT.md` and `docs/phase12a/`. Earlier edits and archives remain in the working tree.

## Limitations

The browser runner resizes a desktop browser at checkpoints. Physical touch devices, other browser engines and a full accessibility audit remain unverified. Role checks ran at 1366×768. The sign-in screenshot uses reduced motion. Full-page captures extend below the viewport. Both pytest runs emitted a Starlette warning about the deprecated AnyIO BlockingPortal alias. The Windows OpenCL workaround was verified on this machine only. No application backend, scoring, authentication architecture, schema or existing database changes were made. No commit, push or deployment.

## Fictional specimen screenshot index

| View | Desktop | Laptop | Mobile |
|---|---|---|---|
| login | [1920x1080](docs/phase12a/login_1920x1080.png) | [1366x768](docs/phase12a/login_1366x768.png) | [390x844](docs/phase12a/login_390x844.png) |
| setup | [1920x1080](docs/phase12a/setup_1920x1080.png) | [1366x768](docs/phase12a/setup_1366x768.png) | [390x844](docs/phase12a/setup_390x844.png) |
| overview | [1920x1080](docs/phase12a/overview_1920x1080.png) | [1366x768](docs/phase12a/overview_1366x768.png) | [390x844](docs/phase12a/overview_390x844.png) |
| screening | [1920x1080](docs/phase12a/screening_1920x1080.png) | [1366x768](docs/phase12a/screening_1366x768.png) | [390x844](docs/phase12a/screening_390x844.png) |
| results | [1920x1080](docs/phase12a/results_1920x1080.png) | [1366x768](docs/phase12a/results_1366x768.png) | [390x844](docs/phase12a/results_390x844.png) |
| forensics | [1920x1080](docs/phase12a/forensics_1920x1080.png) | [1366x768](docs/phase12a/forensics_1366x768.png) | [390x844](docs/phase12a/forensics_390x844.png) |
| comparison | [1920x1080](docs/phase12a/comparison_1920x1080.png) | [1366x768](docs/phase12a/comparison_1366x768.png) | [390x844](docs/phase12a/comparison_390x844.png) |
| audit | [1920x1080](docs/phase12a/audit_1920x1080.png) | [1366x768](docs/phase12a/audit_1366x768.png) | [390x844](docs/phase12a/audit_390x844.png) |
| users | [1920x1080](docs/phase12a/users_1920x1080.png) | [1366x768](docs/phase12a/users_1366x768.png) | [390x844](docs/phase12a/users_390x844.png) |
| cases | [1920x1080](docs/phase12a/cases_1920x1080.png) | [1366x768](docs/phase12a/cases_1366x768.png) | [390x844](docs/phase12a/cases_390x844.png) |

[qa_overview_1366.png](docs/phase12a/qa_overview_1366.png)

[qa_overview_empty_1920.png](docs/phase12a/qa_overview_empty_1920.png)

[qa_overview_mobile.png](docs/phase12a/qa_overview_mobile.png)

[qa_results_1920.png](docs/phase12a/qa_results_1920.png)
