import os
import json
import base64
from playwright.sync_api import sync_playwright

FRAMES_DIR = r"C:\Users\hp\Desktop\dashboard_screens\frames"
os.makedirs(FRAMES_DIR, exist_ok=True)

with open(r"C:\Users\hp\Desktop\dashboard_screens\audio\scenes_metadata.json", encoding="utf-8") as f:
    scenes = json.load(f)

HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;600;700&display=swap');
    
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      width: 1920px;
      height: 1080px;
      background: #070A11;
      color: #F8FAFC;
      font-family: 'Plus Jakarta Sans', sans-serif;
      overflow: hidden;
      position: relative;
    }

    /* Container for screenshot */
    .screenshot-container {
      position: absolute;
      top: 0;
      left: 0;
      width: 1920px;
      height: 1080px;
      display: flex;
      align-items: center;
      justify-content: center;
      background: #070A11;
    }

    .screenshot-img {
      width: 1920px;
      height: 1080px;
      object-fit: contain;
    }

    /* Top Left Feature Pill Badge */
    .top-badge-container {
      position: absolute;
      top: 32px;
      left: 44px;
      display: flex;
      align-items: center;
      gap: 12px;
      z-index: 100;
    }

    .badge-pill {
      background: rgba(11, 15, 25, 0.90);
      backdrop-filter: blur(20px);
      border: 1px solid rgba(99, 102, 241, 0.5);
      box-shadow: 0 10px 30px rgba(0, 0, 0, 0.6), 0 0 20px rgba(99, 102, 241, 0.2);
      border-radius: 9999px;
      padding: 9px 20px;
      display: flex;
      align-items: center;
      gap: 10px;
    }

    .badge-dot {
      width: 9px;
      height: 9px;
      border-radius: 50%;
      background: #10B981;
      box-shadow: 0 0 10px #10B981;
    }

    .badge-text {
      font-family: 'JetBrains Mono', monospace;
      font-size: 13.5px;
      font-weight: 700;
      letter-spacing: 0.08em;
      color: #A5B4FC;
      text-transform: uppercase;
    }

    .badge-title {
      background: rgba(11, 15, 25, 0.82);
      backdrop-filter: blur(16px);
      border: 1px solid rgba(255, 255, 255, 0.12);
      box-shadow: 0 8px 24px rgba(0, 0, 0, 0.5);
      border-radius: 9999px;
      padding: 9px 18px;
      font-size: 14.5px;
      font-weight: 600;
      color: #F1F5F9;
    }

    /* Bottom Subtitle / Narration Bar */
    .bottom-caption-bar {
      position: absolute;
      bottom: 28px;
      left: 50%;
      transform: translateX(-50%);
      width: 1720px;
      background: rgba(11, 15, 25, 0.94);
      backdrop-filter: blur(24px);
      border: 1px solid rgba(255, 255, 255, 0.14);
      box-shadow: 0 16px 40px rgba(0, 0, 0, 0.7);
      border-radius: 14px;
      padding: 14px 28px;
      display: flex;
      align-items: center;
      justify-content: center;
      z-index: 100;
      text-align: center;
    }

    .caption-text {
      font-size: 18px;
      font-weight: 500;
      line-height: 1.45;
      color: #F8FAFC;
      letter-spacing: -0.01em;
    }

    /* Title Card Specific Styles */
    .title-card-wrapper {
      width: 100%;
      height: 100%;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      text-align: center;
      padding: 80px;
      background: radial-gradient(circle at center, #1E1B4B 0%, #070A11 75%);
      position: relative;
    }

    .glow-circle {
      position: absolute;
      width: 650px;
      height: 650px;
      border-radius: 50%;
      background: radial-gradient(circle, rgba(99, 102, 241, 0.22) 0%, transparent 70%);
      pointer-events: none;
    }

    .title-badge {
      display: inline-flex;
      align-items: center;
      gap: 10px;
      padding: 8px 24px;
      border-radius: 9999px;
      background: rgba(99, 102, 241, 0.15);
      border: 1px solid rgba(99, 102, 241, 0.4);
      color: #818CF8;
      font-family: 'JetBrains Mono', monospace;
      font-size: 14px;
      font-weight: 700;
      letter-spacing: 0.1em;
      text-transform: uppercase;
      margin-bottom: 28px;
    }

    .main-title {
      font-size: 64px;
      font-weight: 800;
      letter-spacing: -0.03em;
      line-height: 1.15;
      background: linear-gradient(135deg, #FFFFFF 30%, #94A3B8 100%);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
      margin-bottom: 20px;
    }

    .subtitle {
      font-size: 26px;
      color: #94A3B8;
      font-weight: 500;
      max-width: 950px;
      line-height: 1.5;
      margin-bottom: 48px;
    }

    .features-row {
      display: flex;
      gap: 24px;
      margin-top: 10px;
    }

    .feature-card {
      background: rgba(255, 255, 255, 0.04);
      backdrop-filter: blur(12px);
      border: 1px solid rgba(255, 255, 255, 0.08);
      border-radius: 14px;
      padding: 16px 28px;
      display: flex;
      align-items: center;
      gap: 12px;
      font-size: 16px;
      font-weight: 600;
      color: #E2E8F0;
    }

    .feature-card span.icon {
      font-size: 20px;
    }
  </style>
</head>
<body>
  __CONTENT__
</body>
</html>
"""

def render_scenes():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1920, "height": 1080})

        for i, sc in enumerate(scenes):
            out_img = os.path.join(FRAMES_DIR, f"{sc['id']}.png")
            
            if sc["id"] == "scene_00_intro":
                content = f"""
                <div class="title-card-wrapper">
                  <div class="glow-circle"></div>
                  <div class="title-badge">
                    <span style="width:8px;height:8px;border-radius:50%;background:#10B981;box-shadow:0 0 8px #10B981;"></span>
                    LOCAL-FIRST • AIR-GAPPED • DETERMINISTIC BI
                  </div>
                  <h1 class="main-title">Personal AI Data Analyst</h1>
                  <p class="subtitle">Autonomous Executive Dashboard & Deep Data Intelligence Platform</p>
                  <div class="features-row">
                    <div class="feature-card"><span class="icon">🔒</span> Air-Gapped Local Ingestion</div>
                    <div class="feature-card"><span class="icon">⚡</span> Zero-Hallucination AST Math</div>
                    <div class="feature-card"><span class="icon">🧊</span> Three.js 3D Visualizer</div>
                    <div class="feature-card"><span class="icon">🔮</span> Universal Hidden Insights</div>
                  </div>
                  <div class="bottom-caption-bar">
                    <div class="caption-text">{sc['narration']}</div>
                  </div>
                </div>
                """
            elif sc["id"] == "scene_11_closing":
                content = f"""
                <div class="title-card-wrapper">
                  <div class="glow-circle" style="background: radial-gradient(circle, rgba(16, 185, 129, 0.18) 0%, transparent 70%);"></div>
                  <div class="title-badge" style="border-color: rgba(16, 185, 129, 0.4); color: #34D399; background: rgba(16, 185, 129, 0.12);">
                    <span style="width:8px;height:8px;border-radius:50%;background:#34D399;box-shadow:0 0 8px #34D399;"></span>
                    VERSION 3.0.0 RELEASE VALIDATED
                  </div>
                  <h1 class="main-title">Personal AI Data Analyst</h1>
                  <p class="subtitle">Delivering transparent, secure, and automated intelligence directly from your local desktop.</p>
                  <div class="features-row">
                    <div class="feature-card" style="border-color: rgba(99, 102, 241, 0.3);"><span class="icon">✓</span> 100% Passing Backend Test Suite</div>
                    <div class="feature-card" style="border-color: rgba(16, 185, 129, 0.3);"><span class="icon">✓</span> Production Cleaned Audit Trails</div>
                    <div class="feature-card" style="border-color: rgba(56, 189, 248, 0.3);"><span class="icon">✓</span> Boardroom Executive Dashboards</div>
                  </div>
                  <div class="bottom-caption-bar">
                    <div class="caption-text">{sc['narration']}</div>
                  </div>
                </div>
                """
            else:
                with open(sc["image"], "rb") as img_file:
                    b64_data = base64.b64encode(img_file.read()).decode("utf-8")
                img_data_uri = f"data:image/png;base64,{b64_data}"
                
                content = f"""
                <div class="screenshot-container">
                  <img class="screenshot-img" src="{img_data_uri}" />
                </div>
                <div class="top-badge-container">
                  <div class="badge-pill">
                    <div class="badge-dot"></div>
                    <span class="badge-text">{sc['badge']}</span>
                  </div>
                  <div class="badge-title">{sc['title']}</div>
                </div>
                <div class="bottom-caption-bar">
                  <div class="caption-text">{sc['narration']}</div>
                </div>
                """

            full_html = HTML_TEMPLATE.replace("__CONTENT__", content)
            page.set_content(full_html)
            page.wait_for_timeout(350)
            page.screenshot(path=out_img)
            print(f"Rendered Frame [{i+1}/12]: {out_img}")

        browser.close()
        print("All 12 scene frames rendered with base64 data URIs!")

if __name__ == "__main__":
    render_scenes()
