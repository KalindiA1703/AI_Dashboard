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

        print("Navigating to http://127.0.0.1:5174/ ...")
        page.goto("http://127.0.0.1:5174/", wait_until="networkidle")
        time.sleep(1)

        # 1. Opening page
        print("Taking 01_opening_page_upload.png...")
        page.screenshot(path=f"{SCREENSHOT_DIR}/01_opening_page_upload.png")

        # Click on "Data Cleaning Journey (5 Quality Issues)" sample button
        print("Clicking sample dataset for guided cleaning...")
        cleaning_sample_btn = page.locator("button:has-text('Data Cleaning Journey')")
        if cleaning_sample_btn.count() > 0:
            cleaning_sample_btn.click()
            time.sleep(1)
            # Click Ingest & Profile Dataset button
            ingest_btn = page.locator("button:has-text('Ingest & Profile Dataset')")
            if ingest_btn.count() > 0:
                ingest_btn.click()
            else:
                upload_btn = page.locator("button:has-text('Upload')")
                if upload_btn.count() > 0:
                    upload_btn.click()
            
            page.wait_for_selector("text=Data Health Score", timeout=15000)
            time.sleep(1.5)

        # 2. Guided Data Cleaning & Data Transformation
        print("Navigating to guided cleaning tab...")
        guided_btn = page.locator("button:has-text('Guided Resolution')")
        if guided_btn.count() > 0:
            guided_btn.first.click()
            time.sleep(1)
        else:
            guided_tab = page.locator("button:has-text('Guided')")
            if guided_tab.count() > 0:
                guided_tab.first.click()
                time.sleep(1)
        
        print("Taking 02_guided_data_cleaning_transformation.png...")
        page.screenshot(path=f"{SCREENSHOT_DIR}/02_guided_data_cleaning_transformation.png")

        # Next: proceed to theme selection
        print("Confirming dataset readiness to proceed to Theme Selection...")
        ready_btn = page.locator("button:has-text('Confirm Readiness & Proceed')")
        if ready_btn.count() == 0:
            ready_btn = page.locator("button:has-text('Proceed to Theme Selection')")
        if ready_btn.count() == 0:
            ready_btn = page.locator("button:has-text('Confirm Readiness')")
        if ready_btn.count() == 0:
            ready_btn = page.locator("button:has-text('Proceed')")
        
        if ready_btn.count() > 0:
            ready_btn.first.click()
            time.sleep(1.5)
        
        # 3. Theme selection
        print("Taking 03_theme_selection.png...")
        page.screenshot(path=f"{SCREENSHOT_DIR}/03_theme_selection.png")

        # Click proceed to dashboard builder
        print("Proceeding to dashboard builder...")
        theme_next_btn = page.locator("button:has-text('Configure Dashboard Layout & Metrics')")
        if theme_next_btn.count() == 0:
            theme_next_btn = page.locator("button:has-text('Proceed')")
        if theme_next_btn.count() > 0:
            theme_next_btn.first.click()
            time.sleep(1.5)

        # 4. Header and Logo Selection (identity step)
        print("Taking 04_header_and_logo_selection.png...")
        page.screenshot(path=f"{SCREENSHOT_DIR}/04_header_and_logo_selection.png")

        # 5. KPI adding
        print("Navigating to KPI adding step...")
        kpi_step_btn = page.locator("button:has-text('KPIs')")
        if kpi_step_btn.count() > 0:
            kpi_step_btn.first.click()
            time.sleep(1.5)
        else:
            kpi_tab = page.locator("button:has-text('Executive KPIs')")
            if kpi_tab.count() > 0:
                kpi_tab.first.click()
                time.sleep(1.5)

        print("Taking 05_kpi_adding.png...")
        page.screenshot(path=f"{SCREENSHOT_DIR}/05_kpi_adding.png")

        # 6. Charts addition & recommendation
        print("Navigating to Charts step...")
        charts_step_btn = page.locator("button:has-text('Charts')")
        if charts_step_btn.count() > 0:
            charts_step_btn.first.click()
            time.sleep(1.5)
        
        print("Taking 06_charts_addition_recommendation.png...")
        page.screenshot(path=f"{SCREENSHOT_DIR}/06_charts_addition_recommendation.png")

        browser.close()
        print("Steps 1-6 captured successfully!")

if __name__ == "__main__":
    run()
