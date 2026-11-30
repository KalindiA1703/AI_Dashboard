import time
import os
from playwright.sync_api import sync_playwright

SCREENSHOT_DIR = "C:/Users/hp/Desktop/dashboard_screens"
os.makedirs(SCREENSHOT_DIR, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=True)
    page = browser.new_page(viewport={"width": 1920, "height": 1080})
    page.goto("http://127.0.0.1:5174", wait_until="networkidle")
    time.sleep(1.5)

    print("Opening completed dashboard...")
    completed_card = page.locator("div.card:has-text('COMPLETED DASHBOARD')").first
    completed_card.click()

    page.wait_for_selector("text=Attrition Composition by Gender", timeout=15000)
    time.sleep(2)

    # Click the 3D View button on the pie chart
    print("Clicking 3D View button on chart...")
    three_d_btns = page.locator("button:has-text('3D View')")
    print(f"Found {three_d_btns.count()} 3D View buttons")
    # Click the second 3D View button (on the pie chart)
    if three_d_btns.count() > 1:
        three_d_btns.nth(1).click()
    else:
        three_d_btns.first.click()

    page.wait_for_selector("text=Interactive 3D Explorer", timeout=15000)
    print("3D Explorer modal opened! Waiting for WebGL render...")
    time.sleep(4) # Let Three.js initialize, render canvas, and apply 3D lighting

    path9 = os.path.join(SCREENSHOT_DIR, "09_3d_charts_screen.png")
    page.screenshot(path=path9)
    print(f"Captured: {path9}")

    # Scroll modal down to Universal Hidden Insights
    print("Scrolling to Universal Hidden Insights...")
    # The modal content has overflow-y: auto
    modal_scrollable = page.locator("div[style*='overflow-y: auto']").first
    if modal_scrollable.count() > 0:
        modal_scrollable.evaluate("el => el.scrollTop = 700")
        time.sleep(2)
    else:
        insights_heading = page.locator("text=Universal Hidden Insights").first
        if insights_heading.count() > 0:
            insights_heading.scroll_into_view_if_needed()
            time.sleep(2)
        else:
            page.mouse.wheel(0, 750)
            time.sleep(2)

    path10 = os.path.join(SCREENSHOT_DIR, "10_unique_ai_insight_screen.png")
    page.screenshot(path=path10)
    print(f"Captured: {path10}")

    browser.close()
    print("Screens 9 and 10 captured successfully!")
