import time
import os
from playwright.sync_api import sync_playwright

SCREENSHOT_DIR = "C:/Users/hp/Desktop/dashboard_screens"
os.makedirs(SCREENSHOT_DIR, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=True)
    page = browser.new_page(viewport={"width": 1920, "height": 1080})
    page.goto("http://127.0.0.1:5174", wait_until="networkidle")
    time.sleep(1)

    print("Clicking Completed Dashboard card...")
    # Find card that contains COMPLETED DASHBOARD
    completed_card = page.locator("div.card:has-text('COMPLETED DASHBOARD')").first
    print("Found completed cards:", completed_card.count())
    completed_card.click()

    page.wait_for_selector("text=Attrition Composition", timeout=15000)
    time.sleep(2)
    print("Runtime dashboard loaded!")

    # Capture Screen 7
    page.screenshot(path=f"{SCREENSHOT_DIR}/07_dashboard_ready_screen.png")
    print("07_dashboard_ready_screen.png saved!")

    # Click Executive Report button for Screen 8
    rep_btn = page.locator("#generate-analysis-story-btn")
    if rep_btn.count() > 0:
        rep_btn.click()
        page.wait_for_selector("text=Executive Summary", timeout=15000)
        time.sleep(2)
        page.screenshot(path=f"{SCREENSHOT_DIR}/08_ai_analysis_screen.png")
        print("08_ai_analysis_screen.png saved!")

        # Close report modal
        page.keyboard.press("Escape")
        time.sleep(1.5)

    # Click 3D View button for Screen 9
    three_d_btns = page.locator("button:has-text('3D View')")
    print(f"Found {three_d_btns.count()} 3D View buttons")
    if three_d_btns.count() > 0:
        # Click the pie chart's 3D button (usually second, or first)
        three_d_btns.last.click()
        page.wait_for_selector("text=Interactive 3D Explorer", timeout=15000)
        time.sleep(4) # Three.js render
        page.screenshot(path=f"{SCREENSHOT_DIR}/09_3d_charts_screen.png")
        print("09_3d_charts_screen.png saved!")

        # Screen 10: Scroll down inside modal for Universal Hidden Insights
        print("Scrolling down to Universal Hidden Insights...")
        insights_title = page.locator("text=Universal Hidden Insights").first
        if insights_title.count() > 0:
            insights_title.scroll_into_view_if_needed()
            time.sleep(2)
        else:
            page.mouse.wheel(0, 750)
            time.sleep(2)

        page.screenshot(path=f"{SCREENSHOT_DIR}/10_unique_ai_insight_screen.png")
        print("10_unique_ai_insight_screen.png saved!")

    browser.close()
    print("All done!")
