"""Run the isolated workflow and capture each page at three viewport sizes."""
import os
from pathlib import Path

os.environ.setdefault("PRAMAAN_QA_SCREENSHOT_DIR", str(Path(__file__).resolve().parents[2] / "docs" / "phase11c"))
from playwright_e2e_qa import SCRATCH, main


def capture(page, name):
    original = page.viewport_size
    page.wait_for_load_state("networkidle")
    page.get_by_label("Dismiss notification").first.wait_for(state="hidden")
    if name == "audit":
        for event in ("HUMAN_REVIEW_RECORDED", "EVIDENCE_UPLOADED"):
            row = page.locator(f'[title="{event}"]').first.locator("..")
            assert row.get_by_text("Success", exact=True).is_visible(), event
        assert not page.get_by_text("Readable Text Extracted", exact=True).count()
    if name == "forensics":
        link = page.get_by_role("button", name="Back to Screening Results").first
        assert link.evaluate("el => getComputedStyle(el).color") == "rgb(199, 210, 254)"
    for width, height in [(1920, 1080), (1366, 768), (390, 844)]:
        page.set_viewport_size({"width": width, "height": height})
        page.evaluate("window.scrollTo(0,0)")
        page.wait_for_timeout(450)
        path = SCRATCH / f"{name}_{width}x{height}.png"
        page.screenshot(path=path, full_page=True, animations="disabled")
        print(path.name, flush=True)
        if name in ("overview", "cases", "comparison"):
            region = page.locator('div[role="region"]:has(> table)').first
            if region.evaluate("el => el.scrollWidth > el.clientWidth"):
                assert page.get_by_text("Swipe or use arrow keys", exact=False).first.is_visible()
                region.focus()
                page.keyboard.press("ArrowRight")
                page.wait_for_function("el => el.scrollLeft > 0", arg=region.element_handle(), timeout=3000)
                region.evaluate("el => el.scrollLeft = el.scrollWidth")
            if name == "cases":
                assert region.locator("tbody button:has-text('Delete')").count() == 3
                for position in ([0, 1] if width >= 768 else [1]):
                    region.evaluate("(el, end) => el.scrollLeft = end * el.scrollWidth", position)
                    assert region.locator("tr > :last-child button").evaluate_all("""buttons => buttons.every(b => {
                        const r = b.getBoundingClientRect(), v = b.closest('[role=region]').getBoundingClientRect();
                        return r.left >= v.left && r.right <= v.right;
                    })"""), (width, position)
            region.evaluate("el => el.scrollLeft = 0")
        assert page.evaluate("""[document.documentElement, ...document.querySelectorAll('main')]
            .every(el => el.scrollWidth <= el.clientWidth + 1)"""), path.name
    page.set_viewport_size(original)
    page.wait_for_timeout(300)


if __name__ == "__main__":
    raise SystemExit(main(capture))
