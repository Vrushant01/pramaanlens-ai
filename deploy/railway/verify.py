"""Run from repo root with Python 3 and Docker. No published ports or live credentials."""
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time

IMAGE = "pramaanlens:14b"
ROLES = ("admin", "officer", "reviewer")


def client(restart, render=False):
    import httpx

    port = 10000 if render else 8080
    with httpx.Client(base_url=f"http://127.0.0.1:{port}/api/", timeout=300 if render else 115, trust_env=False) as c:
        for _ in range(90):
            try:
                health = c.get("health").json()
                break
            except httpx.ConnectError:
                time.sleep(1)
        else:
            raise RuntimeError("Server not ready")
        assert health["demo_mode"] and health["face_models"]["available"] and health["ocr"]["available"]
        status = c.get("auth/bootstrap-status").json()
        assert status["user_count"] == 3 and not status["web_bootstrap_enabled"]

        def login(role):
            c.headers.pop("Cookie", None)
            c.headers.pop("X-CSRF-Token", None)
            c.cookies.clear()
            r = c.post("auth/login", json={"username": "demo_" + role,
                       "password": os.environ[f"PRAMAAN_DEMO_{role.upper()}_PASS"]})
            assert r.status_code == 200, r.status_code
            cookies = r.headers.get_list("set-cookie")
            assert len(cookies) == 2 and all("secure" in h.lower() and "samesite=lax" in h.lower()
                and "domain=" not in h.lower() for h in cookies)
            assert all(("httponly" in h.lower()) == h.startswith("pramaanlens_session=") for h in cookies)
            # Emulate TLS termination only on this private shared loopback.
            c.headers["Cookie"] = "; ".join(h.split(";")[0] for h in cookies)
            assert c.post("auth/logout").status_code == 403
            c.headers["X-CSRF-Token"] = r.json()["csrf_token"]
            assert c.get("auth/me").status_code == 200

        login("admin")
        if render and restart:
            assert c.get("screenings").json() == []
            print("Restart: empty demo database verified")
            return
        if restart:
            rows = c.get("screenings").json()
            assert len(rows) == 12
            assert c.get("screenings/" + rows[0]["id"] + "/image").is_success
            assert c.get("audit-events/verify").json()["valid"]
            print("Replacement: 12 persisted cases, image and audit chain OK")
            return
        for route in ("auth/bootstrap", "screenings", "face/challenge", "face/challenge/evaluate"):
            assert c.post(route).status_code in (404, 405), route
        assert not c.get("screenings").json()
        specs = c.get("demo/samples?include_extended=true").json()
        assert len(specs) == 12
        ids = {}
        for spec in specs:
            name = spec["id"]
            t = time.monotonic()
            r = c.post(f"demo/samples/{name}/run")
            assert r.status_code == 201, (name, r.status_code)
            b = r.json()
            ids[name] = b["id"]
            face = b["face_verification"]["execution_status"]
            ocr = b["ocr"]["ocr_status"]
            risk = b["risk_assessment"]
            forensic = b["forensics"]["overall_status"]
            print(name, round(time.monotonic()-t, 2), ocr, forensic, face, risk["review_priority_score"], flush=True)
            assert ocr != "ENGINE_ERROR" and forensic not in ("ERROR", "FAILED")
            if name == "demo_poor_quality":
                assert risk["category"] != "NO ANOMALIES DETECTED IN COMPLETED CHECKS"
            if name == "demo_face_comparison":
                assert face == "MATCH_CANDIDATE"
            if name == "specimen_face_mismatch":
                assert face == "MISMATCH_CANDIDATE"
        assert len(set(ids.values())) == 12
        baseline = ids["demo_consistent_baseline"]
        for name, expected in [("specimen_aadhaar_valid", "CONSISTENT"),
                               ("specimen_permit_stamp_anomaly", "INCONSISTENT")]:
            r = c.post("cross-document/compare", json={"session_a_id": baseline, "session_b_id": ids[name]})
            r.raise_for_status()
            result = r.json()
            print("Comparison", result["overall_status"], result["matched_count"], result["inconsistent_count"])
            assert result["overall_status"] == expected
            assert (result["inconsistent_count"] == 0 if expected == "CONSISTENT" else result["inconsistent_count"] >= 1)
        assert c.get(f"screenings/{baseline}/report.pdf").content.startswith(b"%PDF")
        assert c.post("auth/logout").is_success and c.get("auth/me").status_code == 401
        login("officer")
        assert c.get("screenings").json() == []
        assert c.get(f"screenings/{baseline}").status_code == 403
        assert c.get("admin/users").status_code == 403
        login("reviewer")
        assert c.get(f"screenings/{baseline}").status_code == 200
        assert c.post("demo/samples/demo_consistent_baseline/run").status_code == 403
        print("12/12, 2/2, PDF, cookies, CSRF, RBAC and intake restrictions OK")


def run(limit):
    name = "pramaan-test-" + secrets.token_hex(6)
    env = os.environ.copy()
    flags = []
    for role in ROLES:
        key = f"PRAMAAN_DEMO_{role.upper()}_PASS"
        env[key] = secrets.token_urlsafe(28) + "9A"
        flags.extend(["-e", key])

    def docker(*args, **kwargs):
        return subprocess.run(["docker", *args], env=env, check=True, **kwargs)

    def stats():
        docker("exec", name, "sh", "-c", "cd /sys/fs/cgroup && for f in memory.max memory.swap.max memory.current memory.peak memory.events cpu.max; do echo $f; cat $f; done")
        maximum = docker("exec", name, "cat", "/sys/fs/cgroup/memory.max", capture_output=True).stdout
        assert int(maximum) == limit * 1024 * 1024
        assert int(docker("exec", name, "cat", "/sys/fs/cgroup/memory.swap.max", capture_output=True).stdout) == 0

    print(f"TEST {limit} MiB", flush=True)
    docker("volume", "create", name)
    try:
        for mode in ("client", "restart"):
            if mode == "restart":
                docker("rm", "-f", name)
            docker("run", "--network", "none", "-d", "--name", name, "--cpus=1", "--memory", f"{limit}m",
                   "--memory-swap", f"{limit}m", "-v", name + ":/data", *flags, IMAGE)
            docker("run", "--rm", "-i", "--network", "container:" + name, "--user", "10001:10001",
                   *flags, IMAGE, "python", "-u", "-", mode, input=Path(__file__).read_bytes())
            stats()
        docker("exec", name, "du", "-sk", "/data/pramaan-demo")
    except Exception:
        docker("inspect", "--format", "{{.State.Status}} OOM={{.State.OOMKilled}} exit={{.State.ExitCode}}", name)
        docker("logs", "--tail", "20", name)
        raise
    finally:
        subprocess.run(["docker", "rm", "-f", name])
        docker("volume", "rm", name)


if __name__ == "__main__":
    if sys.argv[1:] in (["render-client"], ["render-restart"]):
        client(sys.argv[1] == "render-restart", render=True)
    elif sys.argv[1:] in (["client"], ["restart"]):
        client(sys.argv[1] == "restart")
    else:
        failures = []
        for size in map(int, sys.argv[1:] or [512, 1024]):
            try:
                run(size)
            except Exception as error:
                print(type(error).__name__, str(error), flush=True)
                failures.append(size)
        if failures:
            raise SystemExit(f"Failed limits: {failures}")
