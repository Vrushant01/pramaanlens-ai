"""Run after docker build -f Dockerfile.render -t lens:render ."""
import os
from pathlib import Path
import secrets
import subprocess
import time

name = "render-" + secrets.token_hex(6)
env = os.environ.copy()
flags = []
for role in ("ADMIN", "OFFICER", "REVIEWER"):
    key = f"PRAMAAN_DEMO_{role}_PASS"
    env[key] = secrets.token_urlsafe(30) + "9A"
    flags.extend(["-e", key])


def docker(*args, **kwargs):
    return subprocess.run(["docker", *args], env=env, check=True, **kwargs)


suite = (Path(__file__).parents[1] / "railway/verify.py").read_bytes()
probe = b"""
import httpx, re
with httpx.Client(base_url="http://127.0.0.1:10000", trust_env=False) as c:
    for _ in range(150):
        try:
            assert c.get("/healthz").status_code == 204
            break
        except httpx.ConnectError:
            time.sleep(0.5)
    else:
        raise RuntimeError("Startup failed")
    html = c.get("/").raise_for_status().text
    js = re.search(r'src="(/assets/[^"]+.js)"', html)[1]
    assert "Demo data resets" in c.get(js).raise_for_status().text
    print("Frontend and health ready")
"""
try:
    for restart in (False, True):
        t = time.monotonic()
        if restart:
            docker("restart", name)
        else:
            docker("run", "-d", "--network", "none", "--name", name, "--cpus=0.1",
                   "--memory=512000000", "--memory-swap=512000000", "-e", "PORT=10000",
                   *flags, "lens:render")
        command = ["run", "--rm", "-i", "--network", "container:" + name,
                   *flags, "lens:render", "python", "-u", "-", "render-restart" if restart else "render-client"]
        docker(*command, input=b"import time\n" + probe)
        print("Startup including Docker client and JS check", round(time.monotonic()-t, 2), flush=True)
        try:
            docker(*command, input=suite)
        finally:
            docker("exec", name, "sh", "-c",
                   "cd /sys/fs/cgroup && for f in memory.max memory.swap.max cpu.max memory.peak memory.events; do echo $f; cat $f; done")
finally:
    subprocess.run(["docker", "logs", "--tail", "12", name])
    subprocess.run(["docker", "rm", "-f", name])
