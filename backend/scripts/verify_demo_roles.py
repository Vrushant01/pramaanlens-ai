"""Browser demo sign-in and authorization checks on the QA launcher's disposable DB."""
from playwright_e2e_qa import main, SCRATCH


def capture_layouts(page, view):
    for width, height in [(1920, 1080), (390, 844), (1366, 768)]:
        page.set_viewport_size({"width": width, "height": height})
        page.wait_for_timeout(400)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.screenshot(path=str(SCRATCH / f"{view}-{width}.png"), full_page=True)


def verify_roles(browser, base, passwords):
    cases = []
    for role, title in (("admin", "Administrator"), ("officer", "Screening Officer"), ("reviewer", "Reviewer")):
        ctx = browser.new_context(base_url=base, viewport={"width": 1366, "height": 768})
        page = ctx.new_page()
        page.goto("/")
        choice = page.get_by_role("button", name=title, exact=True)
        choice.click()
        assert choice.get_attribute("aria-pressed") == "true"
        assert page.input_value("#login-username") == "demo_" + role
        assert not page.input_value("#login-password")
        page.fill("#login-password", passwords[role])
        with page.expect_response("**/api/auth/login") as login:
            page.click('button[type="submit"]')
        assert login.value.ok
        auth = login.value.json()
        assert auth["user"]["username"] == "demo_" + role
        page.get_by_text("Welcome, " + title, exact=True).wait_for()
        nav = page.get_by_role("navigation")
        assert nav.get_by_text("Users & Roles").is_visible() == (role == "admin")
        assert nav.get_by_text("New Screening").is_visible() == (role != "reviewer")

        def check(method, path, status, data=None):
            response = ctx.request.fetch("/api/" + path, method=method, data=data,
                                         headers={"X-CSRF-Token": auth["csrf_token"]}, timeout=60000)
            assert response.status == status, (role, path, response.status)
            return response

        check("GET", "admin/users", 200 if role == "admin" else 403)
        check("GET", "audit-events/verify", 403 if role == "officer" else 200)
        run = "demo/samples/demo_consistent_baseline/run"
        if role != "reviewer":
            if role == "admin":
                # Even administrators must provide CSRF proof for a state change.
                assert ctx.request.post("/api/" + run).status == 403
                nav.get_by_text("Users & Roles").click()
                page.get_by_text("Provision Account", exact=True).wait_for()
            if role == "officer":
                page.route("**/demo_consistent_baseline/image", lambda route: route.abort(), times=1)
            nav.get_by_text("New Screening").click()
            if role == "officer":
                page.get_by_role("button", name="Retry", exact=True).click()
                page.wait_for_function("""() => {
                    const images = [...document.querySelectorAll('[data-demo-card] img')];
                    return images.length >= 12 && images.every(img => img.naturalWidth > 0)
                        && !document.body.innerText.includes('No preview');
                }""")
                assert check("GET", "screenings", 200).json() == []
                capture_layouts(page, "samples")
            card = page.locator("[data-demo-card=true]", has_text="1. Consistent Baseline Passport").last
            with page.expect_response("**/api/" + run, timeout=60000) as created:
                card.get_by_role("button", name="Screen", exact=True).click()
            assert created.value.status == 201
            cases.append(created.value.json()["id"])
            page.get_by_text("Inspect Results", exact=True).first.wait_for()
            nav.get_by_text("Case Management").click()
            page.get_by_text(cases[-1], exact=True).first.wait_for()
            if role == "officer":
                assert {c["id"] for c in check("GET", "screenings", 200).json()} == {cases[1]}
                assert not page.get_by_text(cases[0], exact=True).count()
                for suffix in ("", "/image", "/report.pdf"):
                    check("GET", "screenings/" + cases[0] + suffix, 403)
                check("DELETE", "screenings/" + cases[0], 403)
                check("POST", "screenings/" + cases[1] + "/review", 403,
                      {"reviewer": title, "decision": "SECONDARY_REVIEW", "notes": "Role test"})
                page.get_by_role("button", name="Inspect", exact=True).first.click()
                page.get_by_text("Original document").first.wait_for()
                page.get_by_label("Dismiss notification").first.wait_for(state="hidden")
                capture_layouts(page, "summary")
                for label in ("Identity", "Validation", "Forensics", "Fields", "Review", "Summary"):
                    button = page.get_by_role("button", name=label, exact=True)
                    button.click()
                    assert page.locator("#" + button.get_attribute("aria-controls")).is_visible()
                assert not page.locator("#review-notes").count()
        else:
            assert {c["id"] for c in check("GET", "screenings", 200).json()} == set(cases)
            check("POST", run, 403)
            check("DELETE", "screenings/" + cases[1], 403)
            check("GET", "screenings/" + cases[1] + "/report.pdf", 200)
            nav.get_by_text("Case Management").click()
            row = page.get_by_role("row").filter(has_text=cases[1])
            row.get_by_role("button", name="Inspect").click()
            page.get_by_role("button", name="Review", exact=True).click()
            page.fill("#review-notes", "Fictional specimen reviewed")
            page.get_by_role("button", name="Record Officer Decision").click()
            page.get_by_text("Recorded Decisions (1)").first.wait_for()

        page.get_by_label("Open account menu").click()
        page.get_by_role("menuitem", name="Sign Out").click()
        page.locator("#login-password").wait_for()
        check("GET", "auth/me", 401)
        ctx.close()
        print("ROLE_PASS", role, flush=True)


if __name__ == "__main__":
    raise SystemExit(main(demo_check=verify_roles))
