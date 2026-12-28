"""Run from this folder with Playwright and Chromium installed."""
from pathlib import Path
from shutil import which
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=which("chromium"))
    page = browser.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True,device_scale_factor=2)
    page.goto(Path("index.html").resolve().as_uri())
    page.evaluate("document.fonts.ready")
    def save(name):
        page.wait_for_timeout(900)
        page.screenshot(path=f"screenshots/{name}.png", animations="disabled")
    def tap(text):
        page.get_by_text(text,exact=True).tap(timeout=3500)
    page.locator(".notice").wait_for(timeout=4000)
    save("01-reward")
    tap("View card")
    save("02-front")
    page.locator(".card").tap()
    save("03-back")
    tap("View game pack →")
    save("04-pack")
    box=page.locator(".wrap").bounding_box()
    x,y=box["x"]+30,box["y"]+box["height"]*.12
    session=page.context.new_cdp_session(page)
    def gesture(kind,offset):
        session.send("Input.dispatchTouchEvent",dict(type=kind,touchPoints=[] if kind=="touchEnd" else [dict(x=x+box["width"]*offset,y=y)]))
    gesture("touchStart",0)
    gesture("touchMove",.43)
    save("05-rip")
    gesture("touchMove",.8)
    gesture("touchEnd",0)
    page.get_by_text("1 OF 3").wait_for(timeout=3000)
    save("06-reveal")
    tap("Next card →")
    save("07-goal")
    tap("Next card →")
    save("08-rivalry")
    tap("View collection")
    save("09-collection")
    browser.close()
