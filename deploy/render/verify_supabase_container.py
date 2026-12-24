"""Phase 19B Linux container verification under Render Free-equivalent limits (512 MB RAM, 0.1 vCPU).

Builds/runs `Dockerfile.render` locally against the dedicated PramaanLens Supabase project,
verifies single-origin React + FastAPI, Secure cookies, CSRF, all 3 roles, specimen screening,
PDF export, private evidence retrieval, and persistence across container replacement.
Reads server env vars from `.env` and workstation logins from `.demo_credentials.local`
without printing or embedding any secrets.
"""
from __future__ import annotations

import os
import re
import secrets
import subprocess
import sys
import time
from pathlib import Path

import dotenv
import httpx

ROOT = Path(__file__).resolve().parents[2]
IMAGE = os.getenv("PRAMAAN_DOCKER_IMAGE", "pramaanlens:render19b")


def load_demo_creds() -> dict[str, tuple[str, str]]:
    creds_path = ROOT / ".demo_credentials.local"
    if not creds_path.is_file():
        raise RuntimeError(f"Missing {creds_path}")
    out: dict[str, tuple[str, str]] = {}
    for line in creds_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        sep = ":" if ":" in line else ("=" if "=" in line else None)
        if not sep:
            continue
        uname, pw = [x.strip() for x in line.split(sep, 1)]
        out[uname.lower()] = (uname, pw)
    return out


def docker_run_cmd(*args: str, capture: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["docker", *args],
        cwd=str(ROOT),
        check=True,
        text=True,
        capture_output=capture,
    )


def build_image() -> int:
    t0 = time.monotonic()
    docker_run_cmd("build", "-f", "Dockerfile.render", "-t", IMAGE, ".")
    build_s = round(time.monotonic() - t0, 2)
    inspect_out = docker_run_cmd("image", "inspect", IMAGE, "--format", "{{.Size}}", capture=True).stdout.strip()
    size_bytes = int(inspect_out)
    print(f"DOCKER_IMAGE_BUILT tag={IMAGE} size_bytes={size_bytes} ({round(size_bytes / (1024 * 1024), 1)} MiB) build_s={build_s}")
    return size_bytes


def start_container(name: str, port: int, env_vars: dict[str, str]) -> float:
    cmd = [
        "run",
        "-d",
        "--name",
        name,
        "--cpus=0.1",
        "--memory=512m",
        "--memory-swap=512m",
        "-p",
        f"127.0.0.1:{port}:10000",
        "-e",
        "PORT=10000",
    ]
    for key in (
        "PRAMAAN_STORAGE_BACKEND",
        "SUPABASE_URL",
        "SUPABASE_SERVICE_ROLE_KEY",
        "SUPABASE_DB_URL",
        "SUPABASE_EVIDENCE_BUCKET",
        "SUPABASE_FORENSICS_BUCKET",
    ):
        cmd.extend(["-e", f"{key}={env_vars[key]}"])
    cmd.append(IMAGE)

    t0 = time.monotonic()
    docker_run_cmd(*cmd)
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=30.0, trust_env=False) as c:
        for _ in range(240):
            try:
                if c.get("/healthz").status_code == 204:
                    break
            except (httpx.ConnectError, httpx.RemoteProtocolError, httpx.ReadTimeout):
                time.sleep(0.5)
        else:
            logs = subprocess.run(["docker", "logs", "--tail", "40", name], text=True, capture_output=True)
            raise RuntimeError(f"Container {name} failed healthz check:\n{logs.stdout}\n{logs.stderr}")
    startup_s = round(time.monotonic() - t0, 2)
    print(f"CONTAINER_READY name={name} startup_s={startup_s}")
    return startup_s


def stats_snapshot(name: str) -> str:
    res = docker_run_cmd(
        "stats",
        "--no-stream",
        "--format",
        "cpu={{.CPUPerc}} mem={{.MemUsage}} ({{.MemPerc}})",
        name,
        capture=True,
    )
    return res.stdout.strip()


def cgroup_metrics(name: str) -> dict[str, str]:
    out = {}
    for metric in ("memory.current", "memory.peak", "memory.max", "cpu.max", "cpu.stat"):
        res = subprocess.run(
            ["docker", "exec", name, "cat", f"/sys/fs/cgroup/{metric}"],
            text=True,
            capture_output=True,
        )
        if res.returncode == 0:
            out[metric] = res.stdout.strip().replace("\n", "; ")
    return out


def login_container(c: httpx.Client, username: str, password: str) -> None:
    c.headers.pop("Cookie", None)
    c.headers.pop("X-CSRF-Token", None)
    c.cookies.clear()
    res = c.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, f"Login failed for {username}: {res.status_code} {res.text}"
    cookies = res.headers.get_list("set-cookie")
    assert len(cookies) == 2, cookies
    assert all("secure" in h.lower() and "samesite=lax" in h.lower() for h in cookies), cookies
    assert any("httponly" in h.lower() and h.startswith("pramaanlens_session=") for h in cookies), cookies
    # Emulate Render TLS termination over private loopback only: forward Secure cookie manually.
    c.headers["Cookie"] = "; ".join(h.split(";")[0] for h in cookies)
    # Verify CSRF rejection before adding X-CSRF-Token
    assert c.post("/api/auth/logout").status_code == 403
    c.headers["X-CSRF-Token"] = res.json()["csrf_token"]
    assert c.get("/api/auth/me").status_code == 200


def main() -> int:
    dotenv.load_dotenv(ROOT / ".env")
    env_vars = {
        "PRAMAAN_STORAGE_BACKEND": "supabase",
        "SUPABASE_URL": os.environ["SUPABASE_URL"],
        "SUPABASE_SERVICE_ROLE_KEY": os.environ["SUPABASE_SERVICE_ROLE_KEY"],
        "SUPABASE_DB_URL": os.environ["SUPABASE_DB_URL"],
        "SUPABASE_EVIDENCE_BUCKET": os.getenv("SUPABASE_EVIDENCE_BUCKET", "pramaanlens-evidence"),
        "SUPABASE_FORENSICS_BUCKET": os.getenv("SUPABASE_FORENSICS_BUCKET", "pramaanlens-forensics"),
    }
    creds = load_demo_creds()
    admin_u, admin_p = creds["admin"]
    off_u, off_p = creds["officer_demo"]
    rev_u, rev_p = creds["reviewer_demo"]

    build_image()

    port = int(os.getenv("PRAMAAN_DOCKER_PORT", "18080"))
    name1 = f"pramaan-19b-a-{secrets.token_hex(4)}"
    name2 = f"pramaan-19b-b-{secrets.token_hex(4)}"
    created_sid: str | None = None

    try:
        start_container(name1, port, env_vars)
        print("CGROUP_IDLE:", cgroup_metrics(name1))
        print("STATS_IDLE:", stats_snapshot(name1))

        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=600.0, trust_env=False) as c:
            html = c.get("/").raise_for_status().text
            assert "PramaanLens AI" in html
            js_match = re.search(r'src="(/assets/[^"]+\.js)"', html)
            assert js_match, "Built JS bundle missing in /"
            js_res = c.get(js_match.group(1)).raise_for_status()
            assert len(js_res.content) > 100000

            bstat = c.get("/api/auth/bootstrap-status").raise_for_status().json()
            assert bstat["demo_mode"] is False and bstat["web_bootstrap_enabled"] is False
            health = c.get("/api/health").raise_for_status().json()
            assert health["storage_backend"] == "supabase" and health["uploads_enabled"] is False

            # Hosted restriction checks (arbitrary uploads and bootstrap blocked)
            assert c.post("/api/auth/bootstrap").status_code in (403, 404, 405)
            login_container(c, off_u, off_p)
            assert c.post("/api/screenings").status_code in (404, 405)
            assert c.post("/api/face/challenge").status_code in (404, 405)
            assert c.get("/api/admin/users").status_code == 403

            # Screen one bundled fictional specimen via authorized officer account
            t_scr = time.monotonic()
            scr_res = c.post("/api/demo/samples/demo_consistent_baseline/run")
            scr_s = round(time.monotonic() - t_scr, 2)
            assert scr_res.status_code == 201, scr_res.text
            created_sid = scr_res.json()["id"]
            print(f"CONTAINER_SCREENING_OK sid={created_sid} seconds={scr_s} stats={stats_snapshot(name1)}")

            # Verify private evidence, heatmap, and PDF export
            img_r = c.get(f"/api/screenings/{created_sid}/image").raise_for_status()
            assert len(img_r.content) > 1000
            hm_r = c.get(f"/api/screenings/{created_sid}/forensics-heatmap").raise_for_status()
            assert hm_r.content.startswith(b"\x89PNG")
            pdf_r = c.get(f"/api/screenings/{created_sid}/report.pdf").raise_for_status()
            assert pdf_r.content.startswith(b"%PDF-1.")
            print("CGROUP_AFTER_SCREENING:", cgroup_metrics(name1))
            c.post("/api/auth/logout").raise_for_status()

            # Verify Reviewer & Admin logins
            login_container(c, rev_u, rev_p)
            assert c.get(f"/api/screenings/{created_sid}").status_code == 200
            assert c.post("/api/demo/samples/demo_consistent_baseline/run").status_code == 403
            c.post("/api/auth/logout").raise_for_status()

            login_container(c, admin_u, admin_p)
            assert len(c.get("/api/admin/users").raise_for_status().json()) == 3
            c.post("/api/auth/logout").raise_for_status()

        # Replace container completely and verify persistence from Supabase PostgreSQL + private Storage
        subprocess.run(["docker", "rm", "-f", name1], check=False)
        start_container(name2, port, env_vars)
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=300.0, trust_env=False) as c2:
            login_container(c2, off_u, off_p)
            assert c2.get(f"/api/screenings/{created_sid}").status_code == 200
            assert c2.get(f"/api/screenings/{created_sid}/image").status_code == 200
            assert c2.get(f"/api/screenings/{created_sid}/report.pdf").content.startswith(b"%PDF-1.")
            print("CONTAINER_REPLACEMENT_PERSISTENCE_OK sid=" + created_sid)
            # Clean up ONLY the temporary container verification case
            c2.delete(f"/api/screenings/{created_sid}").raise_for_status()
            created_sid = None
            c2.post("/api/auth/logout").raise_for_status()

        print("PHASE19B_DOCKER_VERIFICATION_PASS")
    finally:
        for cname in (name1, name2):
            subprocess.run(["docker", "rm", "-f", cname], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
