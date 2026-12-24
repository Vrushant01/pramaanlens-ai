# PramaanLens AI — Approved interface (Phase 12A)

The current interface uses graphite navigation (`#15171E`), royal indigo actions (`#4338CA`), a brighter focus accent (`#6366F1`), white panels and a lavender workspace (`#F6F5FB`). Green, amber and red communicate outcomes alongside text. The centered sign-in card and role-aware overview share the same type hierarchy and rounded controls.

Use light indigo (`#C7D2FE`) for the return link on the dark forensic toolbar. Wide tables expose a focusable scroll region and a swipe or arrow-key hint when needed. Preserve reduced-motion preferences. Use “Success” for successful audit events and reserve “Readable Text Extracted” for OCR.

[Approved UI screenshots and verification](PHASE_12A_FINAL_REPORT.md)

## Historical Phase 9D specification

The notes below document the earlier design and are retained for reference.


**Project:** PramaanLens AI — Document Intelligence & Forensics  
**Tagline:** *Verify with intelligence. Review with confidence.*  
**Problem Statement:** HACK-A-THRONE 2027 · PS 8  
**Last Updated:** 2026-12-23

---

## 1. Visual Identity & Product Principles

The Phase 9B redesign evolves **PramaanLens AI** from an initial functional prototype into a cohesive, quiet, high-density **enterprise cybersecurity and forensic document screening workstation**:

- **Architectural Crispness (No Generic SaaS / AI Clutter):** Zero glassmorphism, ambient glows, decorative gradients, rounded-pill noise, or fabricated statistics. Structure relies on crisp `1px` warm borders (`#E5E4DE` / `#D0CFC7`), restrained `rounded-[4px]` geometry, hairline dividers, and intentional asymmetric grids.
- **Midnight Navy & Warm Alabaster Contrast:** Anchors global navigation, brand panels, and dark forensic evidence stages in `#0E172A` while resting analytical tables, intake forms, and dossiers on a warm off-white canvas (`#F7F6F2`) and crisp `#FFFFFF` sheets.
- **Evidence-First Hierarchy:** Prioritizes material risk/registry anomalies, preserved raw evidence stages, separated forensic signals, and clear missing/optional check indicators — never disguising heuristic priority (`0–100`) as fraud probability.

---

## 2. Color Tokens (`frontend/src/index.css` & `frontend/src/design/tokens.ts`)

| Token | CSS Variable | Hex Value | Usage |
|---|---|---|---|
| **Navigation Surface** | `--vd-nav-bg` | `#0E172A` | Collapsible midnight navy sidebar, split login canvas, MRZ slabs |
| **Navigation Active Surface** | `--vd-nav-surface` | `#162238` | Active route surface paired with `2.5px` `#14B8A6` left indicator |
| **Dark Forensic Canvas** | `.forensic-stage-grid` | `#0B1220` | Technical dotted viewport stage (`16px` dot grid) for evidence & ELA maps |
| **Workspace Background** | `--vd-bg` | `#F7F6F2` | Warm off-white workspace canvas |
| **Content Sheet Surface** | `--vd-surface` | `#FFFFFF` | Primary panels, forms, tables, and dialogs |
| **Header Subtle Surface** | `--vd-surface-subtle` | `#FAFAF7` | Panel headers, grouped summary bars, and secondary slabs |
| **Hairline Border** | `--vd-border` | `#E5E4DE` | Crisp `1px` structural dividers (`#D0CFC7` on form inputs & dialogs) |
| **Primary Ink** | `--vd-text` | `#101828` | Primary labels, headings, and tabular values |
| **Secondary Ink** | `--vd-text-secondary` | `#344054` | Body explanations, metadata fields, and controls |
| **Muted Ink** | `--vd-text-muted` | `#5F6B7A` | Micro-labels, timestamps, and non-PII hints |
| **Primary Action (Teal)** | `--vd-primary` | `#0F766E` | Primary CTAs, completeness tracks, and keyboard focus rings |
| **Semantic Status Tones** | `--vd-success`, `--vd-warning`, `--vd-danger` | `#047857`, `#B45309`, `#B91C1C` | Paired subtle status chips with dot indicators (`#ECFDF5`, `#FFFBEB`, `#FEF2F2`) |

---

## 3. Typography & Hierarchy

- **UI Stack:** `"Segoe UI Variable Text", "Segoe UI", system-ui, -apple-system, Roboto, "Helvetica Neue", Arial, sans-serif` (zero external web-font network requests).
- **Monospace Telemetry Stack:** `"Cascadia Code", "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace` with `tabular-nums` enabled globally across `.font-mono` and `<pre>`/`<code>` for aligned Case IDs, SHA-256 digests, similarity metrics, scores, timestamps, and MRZ blocks.

---

## 4. Layout & Workspace Compositions (`frontend/src/`)

| View / Component | File | Composition Highlights |
|---|---|---|
| **Authentication / Bootstrap** | `pages/LoginPage.tsx` | Split-screen composition: `#0E172A` intelligence schematic & architecture brief paired with focused sign-in / first-run Argon2id admin bootstrap form + password visibility toggle. |
| **Application Shell** | `layouts/AppShell.tsx` | Grouped midnight navy collapsible sidebar (`Workstation` / `Custody & Governance`), breadcrumb header, live connectivity & hash-chain pills, role-filtered navigation, and profile dropdown (`Escape`/outside-click close). |
| **Operational Overview** | `pages/OverviewPage.tsx` | Segmented 4-metric telemetry band (`Total Screenings`, `Review Queue`, `High Priority & Conflicts`, `Engine Readiness`), sorted Priority Review Queue, case ledger, and live-computed triage/category distributions. |
| **New Screening Intake** | `pages/NewScreeningPage.tsx` | 4-step strip, raw-byte JPG/PNG dropzone with dark-stage preview, optional RAM-only face comparison & experimental webcam challenge, and 6 curated synthetic demo specimens. |
| **Screening Results** | `pages/ScreeningResultsPage.tsx` | SVG Priority Triage Gauge (`0–100`), completeness segments, quick-jump section strip, sticky dark-stage viewer with clickable anomaly boxes, prioritized `FAIL`/`WARN`-first validation findings, separated forensic signals, key-value extracted attributes, PDF export, and role-gated officer review. |
| **Forensic Lab** | `pages/ForensicLabPage.tsx` | Dark toolbar (`Side-by-Side`, `Overlay`, `Original`, `Heatmap`), synchronized drag-to-pan & zoom (`50%–300%`), clickable localized regions, anchored heatmap legend, separated signal breakdown, and EXIF ledger. |
| **Supporting Workspaces** | `CrossDocumentPage.tsx`, `CasesPage.tsx`, `AuditHealthPage.tsx`, `AdminUsersPage.tsx`, `PasswordModal.tsx` | Consistent warm-white surface language with Case ID swap (`CrossDocumentPage`), inline score meters (`CasesPage`), toggleable SHA-256 hash chain view (`AuditHealthPage`), and password visibility toggles (`AdminUsersPage`, `PasswordModal`). |

---

## 5. Motion System, Accessibility & Reduced Motion (`Phase 9D`)

- **Lightweight CPU-Friendly Motion Tokens (`frontend/src/index.css`):** Uses pure CSS transform/opacity keyframes (`pl-fade-up`, `pl-fade-in`, `pl-scale-in`, `pl-scan-sweep`, `pl-reticle-pulse`, `pl-highlight-pulse`) paired with `--pl-ease-out: cubic-bezier(0.16, 1, 0.3, 1)` and zero external animation dependencies.
- **Data-Driven Animation Hooks (`frontend/src/hooks/useCountUp.ts`):** Animates actual returned metrics (`OverviewPage` KPI counts, `ScreeningResultsPage` SVG Review-Priority dial and SFace similarity score) via `requestAnimationFrame` with instant snap when `prefers-reduced-motion: reduce` is active.
- **Honest Loading States:** Indeterminate scanning sweep (`animate-pl-scan-line`) + real-time elapsed timer (`performance.now()`) run strictly while live backend requests are in-flight (`NewScreeningPage`); skeleton placeholders render during initial data loads (`OverviewPage`). Never simulates fake completion stages or fabricated statistics.
- **Global Notification Feedback (`components/ui/ToastProvider.tsx`):** Accessible `aria-live="polite"` toast stack confirms copies, PDF exports, manual overrides, review submissions, integrity checks, user lifecycle changes, and deletions.
- **Keyboard & Focus Discipline:** Global `:focus-visible` outline (`2px solid #0F766E`, `outline-offset: 2px`), `Escape` modal/menu/fullscreen dismissal, Forensic Lab shortcuts (`+`/`-`/`0`/`F`), and `@media (prefers-reduced-motion: reduce)` collapsing all animation/transition durations to `0.01ms` and resetting `scroll-behavior: auto`.
