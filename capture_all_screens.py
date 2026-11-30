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
        # SCREEN 1: Opening page where user can upload their data
        # ---------------------------------------------------------------------
        print("Screen 1: Opening Upload Page...")
        page.goto("http://127.0.0.1:5174/", wait_until="networkidle")
        page.wait_for_selector("text=Local Data Ingestion & Analytics Platform")
        time.sleep(1)
        path1 = os.path.join(SCREENSHOT_DIR, "01_opening_upload_screen.png")
        page.screenshot(path=path1)
        print(f"Captured: {path1}")

        # ---------------------------------------------------------------------
        # SCREEN 2: Guided Data Cleaning and Transformation
        # ---------------------------------------------------------------------
        print("Screen 2: Guided Data Cleaning & Transformation...")
        cleaning_btn = page.locator("button:has-text('Data Cleaning Journey')")
        if cleaning_btn.count() > 0:
            cleaning_btn.first.click()
            time.sleep(0.8)
            upload_inspect_btn = page.locator("button:has-text('Upload & Inspect')")
            if upload_inspect_btn.count() > 0:
                upload_inspect_btn.first.click()
            page.wait_for_selector("text=Data Quality & Cleaning", timeout=20000)
            time.sleep(1.5)

            # Switch to Guided Review
            guided_btn = page.locator("button:has-text('Begin Guided Review')")
            if guided_btn.count() > 0:
                guided_btn.first.click()
                time.sleep(1)

        path2 = os.path.join(SCREENSHOT_DIR, "02_guided_data_cleaning_screen.png")
        page.screenshot(path=path2)
        print(f"Captured: {path2}")

        # ---------------------------------------------------------------------
        # SCREEN 3: Theme Selection
        # ---------------------------------------------------------------------
        print("Screen 3: Theme Selection...")
        # Return to home to load a clean dataset for theme and config walkthrough
        page.goto("http://127.0.0.1:5174/", wait_until="networkidle")
        time.sleep(1)
        
        # Click clean sample dataset
        workforce_btn = page.locator("button:has-text('Executive Workforce (Clean, 16 rows)')")
        if workforce_btn.count() > 0:
            workforce_btn.first.click()
            time.sleep(0.8)
            upload_inspect_btn = page.locator("button:has-text('Upload & Inspect')")
            if upload_inspect_btn.count() > 0:
                upload_inspect_btn.first.click()
            
            page.wait_for_selector("text=Data Quality & Cleaning", timeout=20000)
            time.sleep(1.5)

            # Click Confirm Readiness & Choose Theme button
            ready_btn = page.locator("#zero-issues-confirm-readiness-btn")
            if ready_btn.count() == 0:
                ready_btn = page.locator("button:has-text('Confirm Readiness')")
            if ready_btn.count() > 0:
                ready_btn.first.click()
                page.wait_for_selector("text=Dashboard Theme & Visual Harmony", timeout=15000)
                time.sleep(1.5)

        path3 = os.path.join(SCREENSHOT_DIR, "03_theme_selection_screen.png")
        page.screenshot(path=path3)
        print(f"Captured: {path3}")

        # ---------------------------------------------------------------------
        # SCREEN 4: Header & Logo Selection (Identity step)
        # ---------------------------------------------------------------------
        print("Screen 4: Header & Logo Selection...")
        proceed_builder_btn = page.locator("button:has-text('Proceed to Next Stage')")
        if proceed_builder_btn.count() == 0:
            proceed_builder_btn = page.locator("button:has-text('Configure Dashboard Layout')")
        if proceed_builder_btn.count() > 0:
            proceed_builder_btn.first.click()
            page.wait_for_selector("#step-tab-identity", timeout=15000)
            time.sleep(1.5)

        path4 = os.path.join(SCREENSHOT_DIR, "04_header_and_logo_selection_screen.png")
        page.screenshot(path=path4)
        print(f"Captured: {path4}")

        # ---------------------------------------------------------------------
        # SCREEN 5: KPI Adding
        # ---------------------------------------------------------------------
        print("Screen 5: KPI Adding...")
        page.click("#step-tab-kpis")
        time.sleep(1.5)
        path5 = os.path.join(SCREENSHOT_DIR, "05_kpi_adding_screen.png")
        page.screenshot(path=path5)
        print(f"Captured: {path5}")

        # ---------------------------------------------------------------------
        # SCREEN 6: Charts Addition & Recommendation
        # ---------------------------------------------------------------------
        print("Screen 6: Charts Addition & Recommendation...")
        page.click("#step-tab-charts")
        time.sleep(2)
        path6 = os.path.join(SCREENSHOT_DIR, "06_charts_addition_and_recommendation_screen.png")
        page.screenshot(path=path6)
        print(f"Captured: {path6}")

        # ---------------------------------------------------------------------
        # SCREEN 7: Dashboard Ready (Executive Runtime)
        # ---------------------------------------------------------------------
        print("Screen 7: Dashboard Ready...")
        page.goto("http://127.0.0.1:5174/", wait_until="networkidle")
        time.sleep(1.5)

        # Resume the completed dashboard project
        resume_btn = page.locator("button:has-text('Resume Work')").first
        if resume_btn.count() > 0:
            resume_btn.click()
            page.wait_for_selector("text=Workforce & Headcount Analytics", timeout=20000)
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

        # Close report modal
        close_btn = page.locator("button:has-text('Close')")
        if close_btn.count() > 0:
            close_btn.first.click()
        else:
            page.keyboard.press("Escape")
        time.sleep(1.5)

        # ---------------------------------------------------------------------
        # SCREEN 9: 3D Charts (Interactive 3D WebGL Chart Explorer)
        # ---------------------------------------------------------------------
        print("Screen 9: 3D Charts...")
        three_d_btns = page.locator("button:has-text('3D View')")
        print(f"Found {three_d_btns.count()} 3D View buttons")
        if three_d_btns.count() > 0:
            # Click the pie chart's 3D View (second 3D button or first)
            if three_d_btns.count() > 1:
                three_d_btns.nth(1).click()
            else:
                three_d_btns.first.click()
            
            page.wait_for_selector("text=Interactive 3D Explorer", timeout=15000)
            time.sleep(3.5) # Wait for WebGL Three.js render and animation

        path9 = os.path.join(SCREENSHOT_DIR, "09_3d_charts_screen.png")
        page.screenshot(path=path9)
        print(f"Captured: {path9}")

        # ---------------------------------------------------------------------
        # SCREEN 10: Unique AI Insight Screenshot (Universal Hidden Insights)
        # ---------------------------------------------------------------------
        print("Screen 10: Unique AI Insight...")
        # Scroll the modal down to reveal the Universal Hidden Insights cards
        insights_header = page.locator("text=Universal Hidden Insights")
        if insights_header.count() > 0:
            insights_header.first.scroll_into_view_if_needed()
            time.sleep(1.5)
        else:
            page.mouse.wheel(0, 800)
            time.sleep(1.5)

        path10 = os.path.join(SCREENSHOT_DIR, "10_unique_ai_insight_screen.png")
        page.screenshot(path=path10)
        print(f"Captured: {path10}")

        browser.close()
        print("\nALL 10 SCREENSHOTS CAPTURED AND SAVED TO C:\\Users\\hp\\Desktop\\dashboard_screens!")

if __name__ == "__main__":
    run()
