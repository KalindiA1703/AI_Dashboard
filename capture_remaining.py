import time
import os
from playwright.sync_api import sync_playwright

SCREENSHOT_DIR = "C:/Users/hp/Desktop/dashboard_screens"
os.makedirs(SCREENSHOT_DIR, exist_ok=True)

def run():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
        page = context.new_page()

        # ---------------------------------------------------------------------
        # ENHANCE SCREEN 6: Charts Addition & Recommendation (with live preview)
        # ---------------------------------------------------------------------
        print("Enhancing Screen 6: Charts Addition & Recommendation...")
        page.goto("http://127.0.0.1:5174/", wait_until="networkidle")
        time.sleep(1)

        # Resume executive_workforce draft in config stage
        draft_card = page.locator("div.card:has-text('DRAFT •')").first
        if draft_card.count() > 0:
            draft_card.locator("button:has-text('Resume Work')").click()
            time.sleep(1.5)
            # Click Charts tab
            page.wait_for_selector("#step-tab-charts", timeout=15000)
            page.click("#step-tab-charts")
            time.sleep(1.5)

            # In Chart 1, select Department and Monthly_Revenue
            dept_pill = page.locator("button:has-text('+ Department')").first
            if dept_pill.count() > 0:
                dept_pill.click()
                time.sleep(0.4)
            rev_pill = page.locator("button:has-text('+ Monthly_Revenue')").first
            if rev_pill.count() > 0:
                rev_pill.click()
                time.sleep(0.4)
            
            # Click Recommend Best Visual
            rec_btn = page.locator("button:has-text('Recommend Best Visual')").first
            if rec_btn.count() > 0:
                rec_btn.click()
                time.sleep(2)
            
            path6 = os.path.join(SCREENSHOT_DIR, "06_charts_addition_and_recommendation_screen.png")
            page.screenshot(path=path6)
            print(f"Captured enhanced: {path6}")

        # ---------------------------------------------------------------------
        # SCREEN 7: Dashboard Ready (Executive Runtime)
        # ---------------------------------------------------------------------
        print("Screen 7: Dashboard Ready...")
        page.goto("http://127.0.0.1:5174/", wait_until="networkidle")
        time.sleep(1.5)

        # Click the 'Completed (2)' tab filter to reveal completed projects
        completed_tab = page.locator("button:has-text('Completed')")
        if completed_tab.count() > 0:
            completed_tab.first.click()
            time.sleep(1)

        # Find the card with 'Workforce' in its text
        workforce_card = page.locator("div.card:has-text('Workforce')").first
        if workforce_card.count() > 0:
            resume_btn = workforce_card.locator("button:has-text('Resume Work')")
            resume_btn.click()
            page.wait_for_selector("h1:has-text('Workforce')", timeout=20000)
            time.sleep(2.5)

        path7 = os.path.join(SCREENSHOT_DIR, "07_dashboard_ready_screen.png")
        page.screenshot(path=path7)
        print(f"Captured: {path7}")

        # ---------------------------------------------------------------------
        # SCREEN 8: AI Analysis (Executive Narrative Report)
        # ---------------------------------------------------------------------
        print("Screen 8: AI Analysis...")
        report_btn = page.locator("#generate-analysis-story-btn")
        if report_btn.count() == 0:
            report_btn = page.locator("button:has-text('Executive Report')")
        
        if report_btn.count() > 0:
            report_btn.first.click()
            time.sleep(3)
            page.wait_for_selector("text=Executive Summary", timeout=15000)
            time.sleep(1)

        path8 = os.path.join(SCREENSHOT_DIR, "08_ai_analysis_screen.png")
        page.screenshot(path=path8)
        print(f"Captured: {path8}")

        # Close the AI report modal by pressing Escape
        print("Closing AI report modal...")
        page.keyboard.press("Escape")
        time.sleep(1.5)

        # ---------------------------------------------------------------------
        # SCREEN 9: 3D Charts (Interactive 3D WebGL Chart Explorer)
        # ---------------------------------------------------------------------
        print("Screen 9: 3D Charts...")
        # Look for 3D View button on the charts
        three_d_btns = page.locator("button:has-text('3D View')")
        count_3d = three_d_btns.count()
        print(f"Found {count_3d} 3D View buttons on dashboard")
        if count_3d > 0:
            # Click the pie chart (usually 2nd chart) or 1st chart
            idx = 1 if count_3d > 1 else 0
            three_d_btns.nth(idx).click()
            page.wait_for_selector("text=Interactive 3D Explorer", timeout=15000)
            time.sleep(3.5) # Wait for WebGL 3D canvas and lights to render

            path9 = os.path.join(SCREENSHOT_DIR, "09_3d_charts_screen.png")
            page.screenshot(path=path9)
            print(f"Captured: {path9}")

            # -----------------------------------------------------------------
            # SCREEN 10: Unique AI Insight Screenshot (Universal Hidden Insights)
            # -----------------------------------------------------------------
            print("Screen 10: Unique AI Insight...")
            # Inside the ChartExplorerModal, scroll down to the Universal Hidden Insights
            insights_elem = page.locator("text=Universal Hidden Insights").first
            if insights_elem.count() > 0:
                insights_elem.scroll_into_view_if_needed()
                time.sleep(2)
            else:
                # Scroll the modal dialog
                modal_body = page.locator(".modal-body, div[style*='overflow-y']").first
                if modal_body.count() > 0:
                    modal_body.evaluate("e => e.scrollTop = 600")
                else:
                    page.mouse.wheel(0, 600)
                time.sleep(2)

            path10 = os.path.join(SCREENSHOT_DIR, "10_unique_ai_insight_screen.png")
            page.screenshot(path=path10)
            print(f"Captured: {path10}")

        browser.close()
        print("\nSCREENS 6-10 COMPLETED SUCCESSFULLY!")

if __name__ == "__main__":
    run()
