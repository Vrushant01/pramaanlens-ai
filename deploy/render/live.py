"""Run with backend dependencies and the demo officer secret in the environment."""
import os
import re
import sys
import time

import httpx


def check(origin):
    if not re.fullmatch(r"https://[a-z0-9-]+\.onrender\.com", origin):
        raise ValueError("Use the exact HTTPS Render service origin")
    with httpx.Client(base_url=origin, timeout=600, trust_env=False) as c:
        start = time.monotonic()
        page = c.get("/").raise_for_status()
        print("Homepage seconds", round(time.monotonic() - start, 2))
        js = re.search(r'src="(/assets/[^"]+.js)"', page.text)[1]
        assert "Demo data resets" in c.get(js).raise_for_status().text
        assert c.get("/healthz").status_code == 204
        status = c.get("/api/auth/bootstrap-status").raise_for_status().json()
        assert status["demo_mode"] and not status["web_bootstrap_enabled"]
        auth = c.post("/api/auth/login", json={
            "username": "demo_officer", "password": os.environ["PRAMAAN_DEMO_OFFICER_PASS"]
        }).raise_for_status()
        assert len(c.cookies.jar) == 2 and all(cookie.secure for cookie in c.cookies.jar)
        assert c.post("/api/auth/logout").status_code == 403
        c.headers["X-CSRF-Token"] = auth.json()["csrf_token"]
        try:
            assert c.get("/api/admin/users").status_code == 403
            for path in ("auth/bootstrap", "screenings", "face/challenge", "face/challenge/evaluate"):
                assert c.post("/api/" + path).status_code in (404, 405)
            ids = []
            for sample in ("demo_registry_conflict", "specimen_dl_text_altered"):
                r = c.post(f"/api/demo/samples/{sample}/run").raise_for_status()
                result = r.json()
                ocr = result["ocr"]["ocr_status"]
                forensic = result["forensics"]["overall_status"]
                print(sample, r.elapsed.total_seconds(), ocr, forensic)
                assert ocr == "SUCCESS" and forensic not in ("ERROR", "FAILED", "INCONCLUSIVE")
                ids.append(result["id"])
            comparison = c.post("/api/cross-document/compare", json={
                "session_a_id": ids[0], "session_b_id": ids[1]
            }).raise_for_status().json()
            print("Comparison", comparison["overall_status"], comparison["inconsistent_count"])
            assert comparison["inconsistent_count"] > 0
            pdf = c.get(f"/api/screenings/{ids[0]}/report.pdf").raise_for_status()
            assert pdf.content.startswith(b"%PDF") and b"%%EOF" in pdf.content[-1024:]
            print("PDF bytes", len(pdf.content))
        finally:
            c.post("/api/auth/logout").raise_for_status()
        assert c.get("/api/auth/me").status_code == 401
        print("Officer workflow passed")


if __name__ == "__main__":
    check(sys.argv[1])
