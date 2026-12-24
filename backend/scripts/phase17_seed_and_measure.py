"""Phase 17: Verify all 14 DEMO_TEST_DOCUMENTS locally, set local demo credentials,
seed curated genuine cases into live Supabase, and measure real response times.

NEVER prints passwords, service-role keys, or DB URLs.
NEVER deletes existing database records or audit history.
"""
from __future__ import annotations

import json
import os
import secrets
import sys
import tempfile
import time
from pathlib import Path

if sys.platform == "win32":
    os.environ.setdefault("OPENCV_OPENCL_RUNTIME", "disabled")

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
DEMO_DOCS = ROOT / "DEMO_TEST_DOCUMENTS"
CRED_FILE = ROOT / ".demo_credentials.local"

sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "tests"))

ALL_14_SPECS = [
    ("01_passport_consistent_aarav.jpg", "passport", None, "Consistent baseline passport"),
    ("02_passport_mrz_inconsistency_ananya.jpg", "passport", None, "MRZ check-digit inconsistency"),
    ("03_passport_expired_meera.jpg", "passport", None, "Expired passport (2021)"),
    ("04_passport_poor_quality_scan.jpg", "passport", None, "Poor-quality scan -> INCONCLUSIVE"),
    ("05_passport_registry_conflict_vikram.jpg", "passport", None, "Synthetic registry conflict"),
    ("06_passport_face_match_aarav.jpg", "passport", "portraits/06_aarav_selfie.jpg", "Portrait match pair"),
    ("07_national_id_aadhaar_qr_aarav.png", "aadhaar", None, "National ID + QR consistency"),
    ("08_visa_consistent_aarav.jpg", "visa", None, "Consistent entry visa"),
    ("09_driving_licence_altered_text.jpg", "driving_license", None, "Altered text region (DL)"),
    ("10_border_permit_stamp_crossdoc_conflict.png", "permit", None, "Stamp + cross-doc conflict"),
    ("11_passport_portrait_replaced.jpg", "passport", None, "Suspected portrait replacement"),
    ("12_passport_face_mismatch_meera.jpg", "passport", "portraits/12_marcus_portrait.jpg", "Portrait mismatch pair"),
    ("13_tax_id_pan_consistent_aarav.png", "pan", None, "Consistent Tax ID (PAN)"),
    ("14_passport_inconsistent_fields_elena.jpg", "passport", None, "Inconsistent visual vs MRZ fields"),
]


def _load_dotenv_process() -> None:
    env_path = ROOT / ".env"
    if not env_path.is_file():
        raise RuntimeError("Missing .env in PramaanLens_AI_V2 root.")
    for line in env_path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        os.environ[k.strip()] = v.strip().strip('"').strip("'")


def _upload_case(client, fname: str, hint: str, face_rel: str | None) -> tuple[dict, int]:
    doc_path = DEMO_DOCS / fname
    mime = "image/png" if doc_path.suffix.lower() == ".png" else "image/jpeg"
    files = {"document": (fname, doc_path.read_bytes(), mime)}
    if face_rel:
        fp = DEMO_DOCS / face_rel
        fmime = "image/png" if fp.suffix.lower() == ".png" else "image/jpeg"
        files["comparison_face"] = (fp.name, fp.read_bytes(), fmime)
    t0 = time.perf_counter()
    res = client.post("/api/screenings", data={"doc_category_hint": hint}, files=files)
    ms = int((time.perf_counter() - t0) * 1000)
    assert res.status_code == 201, f"{fname} failed: {res.status_code} {res.text}"
    return res.json(), ms


def run_local_14_benchmark() -> list[dict]:
    """Run all 14 upload-ready DEMO_TEST_DOCUMENTS through a disposable local SQLite pipeline."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="p17_local14_"))
    prev_backend = os.environ.get("PRAMAAN_STORAGE_BACKEND")
    os.environ["PRAMAAN_STORAGE_BACKEND"] = "sqlite"
    os.environ["VERIDOC_STORAGE_BACKEND"] = "sqlite"
    os.environ["VERIDOC_DATA_DIR"] = str(tmp_dir)
    os.environ["VERIDOC_DB_PATH"] = str(tmp_dir / "p17.db")
    os.environ["VERIDOC_DEMO_MODE"] = "0"

    from app.config import get_settings
    get_settings.cache_clear()
    from fastapi.testclient import TestClient
    from app.main import app
    from conftest import bootstrap_and_login_admin

    rows: list[dict] = []
    with TestClient(app) as client:
        bootstrap_and_login_admin(client)
        for fname, hint, face_rel, desc in ALL_14_SPECS:
            b, ms = _upload_case(client, fname, hint, face_rel)
            rows.append({
                "filename": fname,
                "scenario": desc,
                "type": b["classification"]["final_type"],
                "ocr_status": b["ocr"]["ocr_status"],
                "validation": b["validation"]["overall_status"],
                "forensics": b["forensics"]["overall_status"],
                "ela_status": b["forensics"]["ela_status"],
                "meta_status": b["forensics"]["metadata_anomalies"]["status"],
                "qr_status": (b.get("qr_analysis") or {}).get("status"),
                "registry": (b.get("registry_check") or {}).get("status"),
                "face": b["face_verification"]["execution_status"],
                "face_sim": b["face_verification"].get("similarity"),
                "score": b["risk_assessment"]["review_priority_score"],
                "category": b["risk_assessment"]["category"],
                "local_ms": ms,
            })
    get_settings.cache_clear()
    if prev_backend is not None:
        os.environ["PRAMAAN_STORAGE_BACKEND"] = prev_backend
    return rows


def ensure_local_demo_credentials() -> dict[str, str]:
    """Ensure admin, officer_demo, reviewer_demo have local working credentials in .demo_credentials.local."""
    from app.modules.auth.passwords import hash_password
    from app.storage import supabase_adapter

    if CRED_FILE.is_file():
        creds: dict[str, str] = {}
        for line in CRED_FILE.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                creds[k.strip()] = v.strip()
        if all(u in creds for u in ("admin", "officer_demo", "reviewer_demo")):
            return creds

    creds = {
        "admin": f"PramaanAdmin-{secrets.token_hex(4)}9!",
        "officer_demo": f"PramaanOfficer-{secrets.token_hex(4)}9!",
        "reviewer_demo": f"PramaanReviewer-{secrets.token_hex(4)}9!",
    }
    for uname, pw in creds.items():
        row = supabase_adapter.fetch_user_by_username(uname)
        assert row is not None, f"Expected bootstrapped user '{uname}' in Supabase."
        supabase_adapter.update_user_password_row(row["id"], hash_password(pw), must_change_password=False)
        if not row["is_active"]:
            supabase_adapter.update_user_status_row(row["id"], True)

    CRED_FILE.write_text(
        "# Local PramaanLens AI Workstation Credentials (Git-ignored; DO NOT COMMIT)\n"
        f"admin={creds['admin']}\n"
        f"officer_demo={creds['officer_demo']}\n"
        f"reviewer_demo={creds['reviewer_demo']}\n",
        encoding="utf-8",
    )
    return creds


def seed_live_supabase_and_measure(creds: dict[str, str]) -> dict:
    """Seed curated genuine cases into live Supabase (additive only) and measure real timings."""
    from app.config import get_settings
    from app.modules.audit.logger import verify_audit_and_evidence_integrity
    from app.storage import supabase_adapter

    get_settings.cache_clear()
    from fastapi.testclient import TestClient
    from app.main import app

    existing_count = supabase_adapter.count_sessions()
    timings: dict[str, dict] = {"login_ms": {}, "screenings": [], "cross_doc": []}
    seeded_by_file: dict[str, dict] = {}

    officer_batch = [
        ("01_passport_consistent_aarav.jpg", "passport", None),
        ("06_passport_face_match_aarav.jpg", "passport", "portraits/06_aarav_selfie.jpg"),
        ("07_national_id_aadhaar_qr_aarav.png", "aadhaar", None),
        ("09_driving_licence_altered_text.jpg", "driving_license", None),
        ("10_border_permit_stamp_crossdoc_conflict.png", "permit", None),
        ("13_tax_id_pan_consistent_aarav.png", "pan", None),
    ]
    admin_batch = [
        ("02_passport_mrz_inconsistency_ananya.jpg", "passport", None),
        ("04_passport_poor_quality_scan.jpg", "passport", None),
        ("12_passport_face_mismatch_meera.jpg", "passport", "portraits/12_marcus_portrait.jpg"),
        ("14_passport_inconsistent_fields_elena.jpg", "passport", None),
    ]

    with TestClient(app) as c_off, TestClient(app) as c_adm, TestClient(app) as c_rev:
        for role_key, cli in (("officer_demo", c_off), ("admin", c_adm), ("reviewer_demo", c_rev)):
            t0 = time.perf_counter()
            r = cli.post("/api/auth/login", json={"username": role_key, "password": creds[role_key]})
            assert r.status_code == 200, f"Login failed for {role_key}: {r.status_code}"
            cli.headers["X-CSRF-Token"] = r.json()["csrf_token"]
            timings["login_ms"][role_key] = int((time.perf_counter() - t0) * 1000)

        if existing_count == 0:
            for fname, hint, face_rel in officer_batch:
                b, ms = _upload_case(c_off, fname, hint, face_rel)
                seeded_by_file[fname] = b
                timings["screenings"].append({"filename": fname, "owner": "officer_demo", "id": b["id"], "ms": ms, "score": b["risk_assessment"]["review_priority_score"], "category": b["risk_assessment"]["category"]})

            for fname, hint, face_rel in admin_batch:
                b, ms = _upload_case(c_adm, fname, hint, face_rel)
                seeded_by_file[fname] = b
                timings["screenings"].append({"filename": fname, "owner": "admin", "id": b["id"], "ms": ms, "score": b["risk_assessment"]["review_priority_score"], "category": b["risk_assessment"]["category"]})

            # Reviewer records 1 genuine review on DL altered case
            dl_id = seeded_by_file["09_driving_licence_altered_text.jpg"]["id"]
            rev_res = c_rev.post(
                f"/api/screenings/{dl_id}/review",
                json={
                    "reviewer": "Compliance Reviewer",
                    "decision": "SECONDARY_REVIEW",
                    "notes": "Confirmed GIMP metadata and compressed text-patch divergence for secondary verification.",
                },
            )
            assert rev_res.status_code == 201, rev_res.text

            # Cross-document consistent & inconsistent comparisons
            p01_id = seeded_by_file["01_passport_consistent_aarav.jpg"]["id"]
            p07_id = seeded_by_file["07_national_id_aadhaar_qr_aarav.png"]["id"]
            p10_id = seeded_by_file["10_border_permit_stamp_crossdoc_conflict.png"]["id"]

            for label, sid_a, sid_b in (
                ("Consistent (Aarav Passport vs Aadhaar)", p01_id, p07_id),
                ("Inconsistent (Aarav Passport vs Meera Permit)", p01_id, p10_id),
            ):
                t0 = time.perf_counter()
                cd = c_off.post("/api/cross-document/compare", json={"session_a_id": sid_a, "session_b_id": sid_b})
                cd_ms = int((time.perf_counter() - t0) * 1000)
                assert cd.status_code == 200, cd.text
                timings["cross_doc"].append({"pair": label, "status": cd.json()["overall_status"], "ms": cd_ms})

        # Measure Dashboard /api/screenings list per role (verifies case isolation too)
        t0 = time.perf_counter()
        off_list = c_off.get("/api/screenings?limit=50")
        timings["dashboard_officer_ms"] = int((time.perf_counter() - t0) * 1000)
        assert off_list.status_code == 200

        t0 = time.perf_counter()
        adm_list = c_adm.get("/api/screenings?limit=50")
        timings["dashboard_admin_ms"] = int((time.perf_counter() - t0) * 1000)
        assert adm_list.status_code == 200

        t0 = time.perf_counter()
        rev_list = c_rev.get("/api/screenings?limit=50")
        timings["dashboard_reviewer_ms"] = int((time.perf_counter() - t0) * 1000)
        assert rev_list.status_code == 200

        off_ids = [s["id"] for s in off_list.json()]
        adm_ids = [s["id"] for s in adm_list.json()]
        rev_ids = [s["id"] for s in rev_list.json()]

        # Verify case isolation: officer sees only their 6, admin & reviewer see all 10
        assert len(off_ids) < len(adm_ids), (len(off_ids), len(adm_ids))
        assert len(rev_ids) == len(adm_ids)

        sample_id = off_ids[0]
        t0 = time.perf_counter()
        img_res = c_off.get(f"/api/screenings/{sample_id}/image")
        timings["evidence_image_ms"] = int((time.perf_counter() - t0) * 1000)
        assert img_res.status_code == 200 and len(img_res.content) > 1000

        t0 = time.perf_counter()
        hm_res = c_off.get(f"/api/screenings/{sample_id}/forensics-heatmap")
        timings["heatmap_ms"] = int((time.perf_counter() - t0) * 1000)
        assert hm_res.status_code == 200 and hm_res.content.startswith(b"\x89PNG")

        t0 = time.perf_counter()
        pdf_res = c_off.get(f"/api/screenings/{sample_id}/report.pdf")
        timings["pdf_export_ms"] = int((time.perf_counter() - t0) * 1000)
        assert pdf_res.status_code == 200 and pdf_res.content.startswith(b"%PDF-1.")

        # Officer cannot open Admin's case
        admin_only_id = next(sid for sid in adm_ids if sid not in off_ids)
        assert c_off.get(f"/api/screenings/{admin_only_id}").status_code == 403

    integ = verify_audit_and_evidence_integrity()
    assert integ["valid"] is True, integ

    with supabase_adapter._connect() as conn:
        counts = {
            "users": int(conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]),
            "screening_sessions": int(conn.execute("SELECT COUNT(*) AS c FROM screening_sessions").fetchone()["c"]),
            "ocr_results": int(conn.execute("SELECT COUNT(*) AS c FROM ocr_results").fetchone()["c"]),
            "validation_results": int(conn.execute("SELECT COUNT(*) AS c FROM validation_results").fetchone()["c"]),
            "forensics_results": int(conn.execute("SELECT COUNT(*) AS c FROM forensics_results").fetchone()["c"]),
            "risk_results": int(conn.execute("SELECT COUNT(*) AS c FROM risk_results").fetchone()["c"]),
            "registry_results": int(conn.execute("SELECT COUNT(*) AS c FROM registry_results").fetchone()["c"]),
            "human_reviews": int(conn.execute("SELECT COUNT(*) AS c FROM human_reviews").fetchone()["c"]),
            "audit_events": int(conn.execute("SELECT COUNT(*) AS c FROM audit_events").fetchone()["c"]),
        }

    return {
        "role_case_counts": {"officer_demo": len(off_ids), "admin": len(adm_ids), "reviewer_demo": len(rev_ids)},
        "supabase_table_counts": counts,
        "integrity": {"valid": integ["valid"], "evidence_checked": integ["evidence_files_checked"], "mismatches": len(integ["evidence_mismatches"])},
        "timings": timings,
    }


def main() -> int:
    print("Step A: Running all 14 DEMO_TEST_DOCUMENTS through real local pipeline...")
    local_results = run_local_14_benchmark()
    print(json.dumps({"local_14": local_results}, indent=2))

    print("Step B: Loading live Supabase config & seeding curated cases...")
    _load_dotenv_process()
    from app.config import get_settings
    get_settings.cache_clear()
    creds = ensure_local_demo_credentials()
    live_summary = seed_live_supabase_and_measure(creds)
    print(json.dumps({"live_supabase": live_summary}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
