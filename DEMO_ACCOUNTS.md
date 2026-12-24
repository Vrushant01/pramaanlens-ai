# Account Setup & Isolated Demo Credentials — PramaanLens AI

PramaanLens AI enforces **zero hardcoded production passwords** in source code. Initial setup depends on whether you launch the **Standard Local Workspace** (`start_dev.bat`) or the **Isolated Demo Workspace** (`start_demo.bat`).

---

## 1. Standard Workspace Initial Administrator Bootstrap (`backend/data/veridoc.db`)

When the SQLite `users` table is empty (`bootstrap_required: true`), choose **one** of three clean bootstrap methods:

### Option A — First-Run Web UI Setup (Simplest)
1. Launch `start_dev.bat` and open `http://127.0.0.1:5173/`.
2. The application detects `bootstrap_required: true` and presents the one-time **Initial Administrator Setup** form (`POST /api/auth/bootstrap`).
3. Create your administrator account (password minimum 10 characters with letters and at least one digit/symbol). Once created, `POST /api/auth/bootstrap` is permanently locked (`403`).

### Option B — Interactive CLI Script
```bat
cd backend
.venv\Scripts\activate
python scripts\bootstrap_accounts.py --admin --username admin --full-name "System Administrator"
```
You will be prompted interactively (`getpass`) for the initial password.

### Option C — Environment Variables Before Server Start
Set before starting `uvicorn`:
- `PRAMAAN_BOOTSTRAP_ADMIN_USER`
- `PRAMAAN_BOOTSTRAP_ADMIN_PASS` (min 10 chars, letters + digit/symbol)
- `PRAMAAN_BOOTSTRAP_ADMIN_NAME` (optional, default `System Administrator`)

After signing in as Administrator, open **User Management** in the sidebar (`AdminUsersPage`) to create `screening_officer` and `reviewer` accounts, activate/deactivate accounts, assign roles, or issue temporary password resets.

---

## 2. Isolated Demo Accounts (`backend/demo_data/demo_veridoc.db`)

`start_demo.bat` isolates all activity to `VERIDOC_DATA_DIR=backend\demo_data` with `VERIDOC_DEMO_MODE=1` and executes:
```bat
backend\.venv\Scripts\python.exe backend\scripts\bootstrap_accounts.py --demo
```

- When `demo_veridoc.db` has zero users:
  - If `PRAMAAN_DEMO_ADMIN_PASS`, `PRAMAAN_DEMO_OFFICER_PASS`, or `PRAMAAN_DEMO_REVIEWER_PASS` are set in the environment (minimum 10 characters), those passwords are hashed with Argon2id.
  - Otherwise, `bootstrap_accounts.py --demo` generates **ephemeral random passwords** (`Demo-<token>9!`) and prints them once to the launcher console for the three isolated demo accounts:
    - `demo_admin` (`administrator`)
    - `demo_officer` (`screening_officer`)
    - `demo_reviewer` (`reviewer`)
- `--demo` refuses to run unless `VERIDOC_DEMO_MODE=1`, and `--admin` refuses to run in demo mode, keeping standard and demo credentials strictly separated.

---

## 3. Role Summary

| Role | Screening & Uploads | Case Visibility | Human Review Decisions | Audit Integrity Verify | User Admin & Demo Bulk Reset/Load |
|---|---|---|---|---|---|
| `administrator` | Full access | All cases | Allowed | Allowed | Allowed |
| `screening_officer` | Upload, run single demo sample, doc-type override, delete own cases | **Own cases only** (`created_by_user_id`) | Blocked (`403`) | Blocked (`403`) | Blocked (`403`) |
| `reviewer` | Blocked (`403`) from upload/modify/delete | All cases | Allowed | Allowed | Blocked (`403`) |
