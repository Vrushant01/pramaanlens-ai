import secrets
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
SCRATCH = Path(os.getenv("PRAMAAN_QA_SCREENSHOT_DIR") or tempfile.mkdtemp(prefix="p9e_screens_"))


def _resolve_python_exe() -> str:
    override = os.getenv("PRAMAAN_PYTHON_EXE")
    if override:
        return override
    for cand in (
        ROOT / "backend" / ".venv" / "Scripts" / "python.exe",
        ROOT / "backend" / ".venv" / "bin" / "python",
    ):
        if cand.is_file():
            return str(cand)
    return sys.executable


def _resolve_npm_cmd() -> str:
    return "npm.cmd" if os.name == "nt" else "npm"


def _resolve_browser_launch_kwargs() -> dict[str, object]:
    kwargs: dict[str, object] = {"headless": True, "args": ["--no-sandbox"]}
    override = (os.getenv("PRAMAAN_PLAYWRIGHT_BROWSER_PATH") or "").strip()
    if override:
        p = Path(override)
        if not p.is_file():
            raise FileNotFoundError(f"PRAMAAN_PLAYWRIGHT_BROWSER_PATH points to missing binary: {override}")
        kwargs["executable_path"] = str(p)
        return kwargs

    for cmd in ("chrome", "google-chrome", "msedge", "chromium", "chromium-browser"):
        resolved = shutil.which(cmd)
        if resolved:
            kwargs["executable_path"] = resolved
            return kwargs

    for fallback in (
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path("/usr/bin/google-chrome"),
        Path("/usr/bin/chromium"),
        Path("/usr/bin/chromium-browser"),
    ):
        if fallback.is_file():
            kwargs["executable_path"] = str(fallback)
            return kwargs

    # Fall back to Playwright's managed Chromium installation
    return kwargs


PY_EXE = _resolve_python_exe()
NPM_CMD = _resolve_npm_cmd()


def wait_http(url: str, timeout: float = 25.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urlopen(url, timeout=2) as r:
                if r.status < 500:
                    return
        except Exception:
            time.sleep(0.3)
    raise RuntimeError(f"Timed out waiting for {url}")


def kill_tree(proc: subprocess.Popen | None) -> None:
    if proc is None:
        return
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        else:
            proc.terminate()
    except Exception:
        pass


def _pick_free_port(preferred: int) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex(("127.0.0.1", preferred)) != 0:
            return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def main(capture=None, *, demo_check=None) -> int:
    SCRATCH.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(tempfile.mkdtemp(prefix="p9e_pw_"))
    be_port = _pick_free_port(8000)
    fe_port = _pick_free_port(5173)
    fe_base = f"http://127.0.0.1:{fe_port}"

    env_be = os.environ.copy()
    env_be["PRAMAAN_STORAGE_BACKEND"] = "sqlite"
    env_be["VERIDOC_STORAGE_BACKEND"] = "sqlite"
    env_be["VERIDOC_DATA_DIR"] = str(tmp_dir)
    env_be["VERIDOC_DB_PATH"] = str(tmp_dir / "pw_qa.db")
    env_be["VERIDOC_DEMO_MODE"] = "0"
    if demo_check:
        env_be["VERIDOC_DEMO_MODE"] = "1"
        passwords = {role: secrets.token_hex(16) + "Z9!" for role in ("admin", "officer", "reviewer")}
        for role, password in passwords.items():
            env_be[f"PRAMAAN_DEMO_{role.upper()}_PASS"] = password
    env_be["VERIDOC_ALLOW_WEB_BOOTSTRAP"] = "1"
    env_be["ALLOWED_ORIGINS"] = f"{fe_base},http://localhost:{fe_port}"

    env_fe = os.environ.copy()
    env_fe["VITE_API_PROXY_TARGET"] = f"http://127.0.0.1:{be_port}"

    be_proc = None
    fe_proc = None
    console_errors: list[str] = []
    http_errors: list[str] = []
    allow_400 = False

    try:
        be_proc = subprocess.Popen(
            [PY_EXE, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(be_port)],
            cwd=str(ROOT / "backend"),
            env=env_be,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        fe_proc = subprocess.Popen(
            [NPM_CMD, "run", "dev", "--", "--host", "127.0.0.1", "--port", str(fe_port), "--strictPort"],
            cwd=str(ROOT / "frontend"),
            env=env_fe,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        wait_http(f"http://127.0.0.1:{be_port}/api/health", 25.0)
        wait_http(f"{fe_base}/", 25.0)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(**_resolve_browser_launch_kwargs())
            if demo_check:
                demo_check(browser, fe_base, passwords)
                browser.close()
                return 0
            ctx = browser.new_context(
                viewport={"width": 1920, "height": 1080},
                accept_downloads=True,
            )
            page = ctx.new_page()
            page.on(
                "console",
                lambda msg: console_errors.append(msg.text) if msg.type == "error" else None,
            )
            page.on(
                "response",
                lambda res: (
                    http_errors.append(f"{res.status} {res.url}")
                    if res.status >= 400 and not allow_400 and not (res.status == 401 and "/api/auth/me" in res.url)
                    else None
                ),
            )

            # 1. Login & First-Run Administrator Bootstrap
            page.goto(f"{fe_base}/", wait_until="domcontentloaded")
            page.wait_for_selector("text=Initial Administrator Setup", timeout=12000)
            if capture:
                capture(page, 'setup')
            pw_input = page.locator("#login-password")
            assert pw_input.get_attribute("type") == "password"
            page.get_by_label("Show password").click()
            assert pw_input.get_attribute("type") == "text"
            page.get_by_label("Hide password").click()
            assert pw_input.get_attribute("type") == "password"

            page.fill("#login-username", "qa_admin")
            page.fill("#bootstrap-fullname", "QA Lead Administrator")
            page.fill("#login-password", secrets.token_hex(16) + "Z9!")
            page.click('button[type="submit"]')
            page.wait_for_selector("text=Total Screenings", timeout=10000)

            # 2. Sidebar Collapse / Expand & Overview
            page.get_by_label("Collapse sidebar").click()
            page.wait_for_timeout(250)
            page.get_by_label("Expand sidebar").click()
            page.get_by_label("Dismiss notification").first.wait_for(state="hidden")
            page.screenshot(path=str(SCRATCH / "qa_overview_empty_1920.png"))

            # 3. New Screening: verify 12 demo thumbnails + run 3 specimens + invalid upload check
            page.get_by_role("button", name="New Screening", exact=True).first.click()
            page.get_by_role("button", name="Demo samples", exact=True).click()
            page.wait_for_selector("text=Fictional samples", timeout=8000)
            thumbs = page.locator("img[src*='/api/demo/samples/']")
            assert thumbs.count() >= 12
            for i in range(thumbs.count()):
                nw = thumbs.nth(i).evaluate(
                    "el => el.complete ? el.naturalWidth : new Promise(res => { el.addEventListener('load', () => res(el.naturalWidth)); el.addEventListener('error', () => res(0)); })"
                )
                assert nw > 0, f"Thumbnail {i} failed to load"

            if capture:
                capture(page, 'screening')
            # Unsupported extension check stays client-side cleanly
            allow_400 = True
            page.get_by_role("button", name="Upload document", exact=True).click()
            page.set_input_files("#document-upload-input", str(ROOT / "sample_data" / "unsupported_document.txt"))
            assert page.locator("[role='alert']").is_visible()
            allow_400 = False
            page.get_by_role("button", name="Demo samples", exact=True).click()

            # Run 3 realistic specimens: Baseline Passport, National ID + QR, Permit
            for title_prefix in (
                "1. Consistent Baseline Passport",
                "7. National ID Card + QR Consistency",
                "10. Entry Permit",
            ):
                card = page.locator("div[data-demo-card='true']", has_text=title_prefix).filter(
                    has=page.locator("button:has-text('Screen')")
                ).last
                card.locator("button:has-text('Screen')").click()
                page.wait_for_selector("button:has-text('Inspect Results')", timeout=30000)
                page.wait_for_timeout(150)

            # 4. Screening Results: Gauge, Expand/Collapse, Heatmap Overlay, PDF Download, Officer Review
            page.locator("button:has-text('Inspect Results')").click()
            page.wait_for_selector("text=Original document", timeout=10000)
            assert page.locator("img[alt*='Preserved document']").evaluate("el => el.naturalWidth > 0")
            if capture:
                capture(page, 'results')
            page.get_by_role("button", name="Validation", exact=True).click()
            page.get_by_role("button", name="Expand All").click()
            page.get_by_role("button", name="Collapse All").click()
            page.get_by_role("button", name="Review", exact=True).click()
            page.fill("#review-notes", "Playwright automated verification note")
            page.get_by_role("button", name="Record Officer Decision").click()
            page.wait_for_selector("text=Recorded Decisions (1)", timeout=8000)

            with page.expect_download() as dl_info:
                page.get_by_role("link", name="Export PDF Report").click()
            dl_path = dl_info.value.path()
            assert Path(dl_path).read_bytes().startswith(b"%PDF-1.")
            page.get_by_label("Dismiss notification").first.wait_for(state="hidden")
            page.screenshot(path=str(SCRATCH / "qa_results_1920.png"))

            # 5. Forensic Lab: Modes, Keyboard Zoom/Reset, Fullscreen
            page.get_by_role("button", name="Forensic Lab").first.click()
            page.wait_for_selector("text=Individual Forensic Signals", timeout=8000)
            if capture:
                capture(page, 'forensics')
            for tab in ("Overlay", "Original", "Heatmap", "Side-by-Side"):
                page.get_by_role("tab", name=tab).click()
                page.wait_for_timeout(150)
            page.keyboard.press("+")
            page.keyboard.press("0")
            page.keyboard.press("f")
            assert page.get_by_role("dialog", name="Fullscreen forensic evidence inspection").is_visible()
            page.keyboard.press("Escape")

            # 6. Cross-Document Check
            page.get_by_role("button", name="Cross-Document Check").click()
            page.wait_for_selector("text=1:1 Cross-Document Identity Verification", timeout=8000)
            page.get_by_role("button", name="Compare", exact=True).click()
            page.wait_for_selector("text=Comparison Matrix", timeout=8000)

            if capture:
                capture(page, 'comparison')
            # 7. Audit & System Health
            page.get_by_role("button", name="Audit & System Health").click()
            page.wait_for_selector("text=Verify Chain", timeout=8000)
            page.get_by_role("button", name="Verify Chain").click()
            page.get_by_role("button", name="Verify Bytes").click()
            page.wait_for_selector("text=Stored File Verification", timeout=8000)
            page.get_by_role("button", name="Show Full Hashes").click()

            if capture:
                capture(page, 'audit')
            # 8. Users & Roles + Account Password Modal
            page.get_by_role("button", name="Users & Roles").click()
            page.wait_for_selector("text=Provision Account", timeout=8000)
            page.fill("#new-username", "officer_pw_test")
            page.fill("#new-fullname", "Test Officer")
            page.fill("#new-password", secrets.token_hex(16) + "Z9!")
            page.get_by_role("button", name="Create Account").click()
            page.wait_for_selector("text=@officer_pw_test", timeout=8000)

            if capture:
                capture(page, 'users')
            page.get_by_label("Open account menu").click()
            page.get_by_role("menuitem", name="Account Password").click()
            assert page.get_by_role("dialog").is_visible()
            page.keyboard.press("Escape")

            # 9. Case Management + ConfirmDialog Delete
            page.get_by_role("button", name="Case Management").click()
            page.wait_for_selector("text=Case Registry", timeout=8000)
            if capture:
                capture(page, 'cases')
            before_rows = page.locator("tbody tr").count()
            page.locator("button:has-text('Delete')").first.click()
            assert page.get_by_role("dialog").is_visible()
            page.get_by_role("button", name="Delete Case").click()
            page.wait_for_timeout(500)
            assert page.locator("tbody tr").count() == before_rows - 1

            # 10. Responsive checks at 1366x768 & 390x844 mobile + Overview populated screenshot
            for vp_name, vp in [("1920x1080", {"width": 1920, "height": 1080}), ("1366x768", {"width": 1366, "height": 768}), ("390x844", {"width": 390, "height": 844})]:
                page.set_viewport_size(vp)
                page.wait_for_timeout(200)
                overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
                assert not overflow, f"Horizontal overflow on Cases at {vp_name}"

            # Check Overview populated on 1366x768 & mobile
            page.set_viewport_size({"width": 1366, "height": 768})
            page.get_by_role("button", name="Overview").click()
            page.wait_for_timeout(450)
            assert not page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1"), "Overflow on Overview 1366x768"
            page.get_by_label("Dismiss notification").first.wait_for(state="hidden")
            page.screenshot(path=str(SCRATCH / "qa_overview_1366.png"))

            if capture:
                capture(page, 'overview')
            page.set_viewport_size({"width": 390, "height": 844})
            page.wait_for_timeout(250)
            assert not page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1"), "Overflow on Overview 390x844"
            page.get_by_label("Dismiss notification").first.wait_for(state="hidden")
            page.screenshot(path=str(SCRATCH / "qa_overview_mobile.png"))

            # Reduced motion context check
            rm_ctx = browser.new_context(viewport={"width": 1366, "height": 768}, reduced_motion="reduce")
            rm_page = rm_ctx.new_page()
            rm_page.goto(f"{fe_base}/", wait_until="networkidle")
            assert rm_page.evaluate("window.matchMedia('(prefers-reduced-motion: reduce)').matches") is True
            if capture:
                rm_page.wait_for_selector("text=Workstation Sign In")
                capture(rm_page, "login")
            rm_ctx.close()

            ctx.close()
            browser.close()

        print("PLAYWRIGHT_QA_PASS")
        print("Console errors:", len(console_errors), console_errors)
        print("Unexpected HTTP >=400 errors:", len(http_errors), http_errors)
        return 0 if (len(console_errors) == 0 and len(http_errors) == 0) else 1
    finally:
        kill_tree(fe_proc)
        kill_tree(be_proc)


if __name__ == "__main__":
    raise SystemExit(main())
