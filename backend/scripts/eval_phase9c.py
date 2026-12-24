"""Phase 9C/10A portable evaluation script for all 12 fictional PramaanLens AI specimens."""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "tests"))

# Configure the evaluator before cv2 is imported, including TestClient worker threads.
# CPU execution avoids Windows OpenCL driver teardown after the checks finish.
if sys.platform == "win32" and __name__ == "__main__":
    os.environ["OPENCV_OPENCL_RUNTIME"] = "disabled"

from app.modules.demo.library import ALL_SCENARIOS, ensure_demo_library


def main() -> int:
    lib = ensure_demo_library()
    print("Generated files in demo_library:", len(list(lib.glob("*"))))

    tmp_dir = Path(tempfile.mkdtemp(prefix="pramaan_eval9c_"))
    os.environ["PRAMAAN_STORAGE_BACKEND"] = "sqlite"
    os.environ["VERIDOC_STORAGE_BACKEND"] = "sqlite"
    os.environ["VERIDOC_DATA_DIR"] = str(tmp_dir)
    os.environ["VERIDOC_DB_PATH"] = str(tmp_dir / "eval9c.db")
    os.environ["VERIDOC_DEMO_MODE"] = "0"

    from app.config import get_settings

    get_settings.cache_clear()
    from fastapi.testclient import TestClient
    from app.main import app
    from conftest import bootstrap_and_login_admin

    sids: dict[str, str] = {}
    failures: list[str] = []
    expected_ids = [spec["id"] for spec in ALL_SCENARIOS]
    try:
        with TestClient(app) as client:
            bootstrap_and_login_admin(client)
            for spec in ALL_SCENARIOS:
                t0 = time.perf_counter()
                res = client.post(f"/api/demo/samples/{spec['id']}/run")
                wall_ms = int((time.perf_counter() - t0) * 1000)
                if res.status_code != 201:
                    failures.append(f"Specimen '{spec['id']}' failed with HTTP {res.status_code}")
                    print(f"{spec['id']} | FAILED http={res.status_code} | {res.text}")
                    continue
                b = res.json()
                sids[spec["id"]] = b["id"]
                f = b["forensics"]
                rk = b["risk_assessment"]
                rg = b.get("registry_check") or {}
                fv = b["face_verification"]
                qr = b.get("qr_analysis") or {}
                if spec["id"] == "demo_poor_quality" and rk["category"] == "NO ANOMALIES DETECTED IN COMPLETED CHECKS":
                    failures.append("demo_poor_quality erroneously classified as anomaly-free")
                if spec["id"] == "specimen_face_mismatch" and fv.get("execution_status") != "MISMATCH_CANDIDATE":
                    failures.append(f"specimen_face_mismatch expected MISMATCH_CANDIDATE, got {fv.get('execution_status')}")
                print(
                    f"{spec['id']} | http={res.status_code} | wall={wall_ms}ms "
                    f"ocr={b['processing_metrics']['ocr_ms']}ms face={b['processing_metrics']['face_ms']}ms | "
                    f"type={b['classification']['final_type']} | ocr={b['ocr']['ocr_status']} | "
                    f"val={b['validation']['overall_status']} | qr={qr.get('status')} | "
                    f"stamp={f['stamp_analysis']['status']} | "
                    f"forn={f['overall_status']} (ela={f['ela_status']},cm={f['copy_move']['status']},"
                    f"meta={f['metadata_anomalies']['status']},port={f['portrait_consistency']['status']},"
                    f"txt={f['text_consistency']['status']}) | reg={rg.get('status')} | "
                    f"face={fv['execution_status']}({fv.get('similarity')}) | "
                    f"score={rk['review_priority_score']} ({rk['category']})"
                )

            missing = [sid for sid in expected_ids if sid not in sids]
            if missing:
                failures.append(f"Missing evaluated scenarios: {missing}")

            if "demo_consistent_baseline" in sids and "specimen_aadhaar_valid" in sids:
                cd_match_res = client.post(
                    "/api/cross-document/compare",
                    json={
                        "session_a_id": sids["demo_consistent_baseline"],
                        "session_b_id": sids["specimen_aadhaar_valid"],
                    },
                )
                if cd_match_res.status_code != 200:
                    failures.append(f"CrossDoc Match failed with HTTP {cd_match_res.status_code}")
                else:
                    cd_match = cd_match_res.json()
                    print("CrossDoc Match:", cd_match["overall_status"], cd_match["matched_count"], cd_match["inconsistent_count"])
                    if cd_match.get("overall_status") != "CONSISTENT" or cd_match.get("inconsistent_count", 1) != 0:
                        failures.append(f"CrossDoc Match unexpected outcome: {cd_match}")
            else:
                failures.append("Cannot verify CrossDoc Match: missing baseline or aadhaar specimen")

            if "demo_consistent_baseline" in sids and "specimen_permit_stamp_anomaly" in sids:
                cd_diff_res = client.post(
                    "/api/cross-document/compare",
                    json={
                        "session_a_id": sids["demo_consistent_baseline"],
                        "session_b_id": sids["specimen_permit_stamp_anomaly"],
                    },
                )
                if cd_diff_res.status_code != 200:
                    failures.append(f"CrossDoc Inconsistent failed with HTTP {cd_diff_res.status_code}")
                else:
                    cd_diff = cd_diff_res.json()
                    print("CrossDoc Inconsistent:", cd_diff["overall_status"], cd_diff["matched_count"], cd_diff["inconsistent_count"])
                    if cd_diff.get("overall_status") != "INCONSISTENT" or cd_diff.get("inconsistent_count", 0) < 1:
                        failures.append(f"CrossDoc Inconsistent unexpected outcome: {cd_diff}")
            else:
                failures.append("Cannot verify CrossDoc Inconsistent: missing baseline or permit specimen")
    finally:
        get_settings.cache_clear()

    if failures:
        print("EVAL_FAILURES:", "; ".join(failures), file=sys.stderr)
        return 1

    print(f"EVAL_ALL_PASSED: {len(sids)}/{len(expected_ids)} specimens + 2 cross-doc checks verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
