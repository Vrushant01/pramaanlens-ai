# PramaanLens AI — Phase 12 UI review

## Design changes

The graphite shell groups workstation and governance tools. Active navigation and primary actions use royal indigo against a soft lavender workspace. White panels share heading sizes, control spacing, table styling and focus states. The mobile header keeps the page title visible. Forensic display modes use a two-column layout on small screens.

The overview uses the signed-in role and existing intake permission check. Four cards summarize visible sessions. Recent activity spans the workspace, followed by priority cases when present, category distribution and local engine diagnostics. Registry conflicts are an independent count across visible cases. Sign-in and administrator setup use a solid card over softly animated lavender and indigo shapes. Reduced-motion support remains in place.

Changes are limited to frontend presentation, this report and screenshots. Existing Phase 11C files are retained. No dependency, backend, evidence-handling, database, authentication, authorization, CSRF, inference, scoring or API changes were made in Phase 12.

## Verification

| Check | Observed result |
|---|---|
| TypeScript | Passed. The first check caught an invalid table row key. Corrected to the session ID, then passed tsc --noEmit as part of npm run build. |
| Vite production build | Passed, exit 0. Vite 6.4.6 transformed 2,270 modules in 6.80 s. |
| Backend regression suite | 46 passed in 250.88 s, exit 0. One Starlette warning about the deprecated AnyIO BlockingPortal alias. Used a unique temporary pytest directory and disabled cacheprovider. |
| Playwright E2E | Passed twice, exit 0. Final run reported zero console errors and zero unexpected HTTP errors under the existing runner filters. |
| Responsive checks | All 30 document and main-content horizontal overflow assertions passed across ten views. Verified 34 PNGs including four extra workflow captures. |

The existing backend/scripts/verify_phase11c_full.py invokes playwright_e2e_qa.py with PRAMAAN_QA_SCREENSHOT_DIR set for this run to docs/phase12. It uses isolated test accounts and synthetic specimens. It exercises setup, navigation, screening, results, PDF export, officer review, forensic tools, comparison, audit, account creation and test-case deletion.

The runner resizes the same browser at checkpoints. It does not repeat all interactions at each width. Login is captured with reduced motion. Demo-only role selection and separate non-admin journeys were not exercised in the browser. Wide tables scroll inside their panels. Full-page screenshots can exceed the viewport height and may include temporary notifications. Visual review was by spot checks.

## Screenshot index

| View | Desktop | Laptop | Mobile |
|---|---|---|---|
| login | [1920x1080](docs/phase12/login_1920x1080.png) | [1366x768](docs/phase12/login_1366x768.png) | [390x844](docs/phase12/login_390x844.png) |
| setup | [1920x1080](docs/phase12/setup_1920x1080.png) | [1366x768](docs/phase12/setup_1366x768.png) | [390x844](docs/phase12/setup_390x844.png) |
| overview | [1920x1080](docs/phase12/overview_1920x1080.png) | [1366x768](docs/phase12/overview_1366x768.png) | [390x844](docs/phase12/overview_390x844.png) |
| screening | [1920x1080](docs/phase12/screening_1920x1080.png) | [1366x768](docs/phase12/screening_1366x768.png) | [390x844](docs/phase12/screening_390x844.png) |
| results | [1920x1080](docs/phase12/results_1920x1080.png) | [1366x768](docs/phase12/results_1366x768.png) | [390x844](docs/phase12/results_390x844.png) |
| forensics | [1920x1080](docs/phase12/forensics_1920x1080.png) | [1366x768](docs/phase12/forensics_1366x768.png) | [390x844](docs/phase12/forensics_390x844.png) |
| comparison | [1920x1080](docs/phase12/comparison_1920x1080.png) | [1366x768](docs/phase12/comparison_1366x768.png) | [390x844](docs/phase12/comparison_390x844.png) |
| audit | [1920x1080](docs/phase12/audit_1920x1080.png) | [1366x768](docs/phase12/audit_1366x768.png) | [390x844](docs/phase12/audit_390x844.png) |
| users | [1920x1080](docs/phase12/users_1920x1080.png) | [1366x768](docs/phase12/users_1366x768.png) | [390x844](docs/phase12/users_390x844.png) |
| cases | [1920x1080](docs/phase12/cases_1920x1080.png) | [1366x768](docs/phase12/cases_1366x768.png) | [390x844](docs/phase12/cases_390x844.png) |

[qa_overview_1366.png](docs/phase12/qa_overview_1366.png)

[qa_overview_empty_1920.png](docs/phase12/qa_overview_empty_1920.png)

[qa_overview_mobile.png](docs/phase12/qa_overview_mobile.png)

[qa_results_1920.png](docs/phase12/qa_results_1920.png)
