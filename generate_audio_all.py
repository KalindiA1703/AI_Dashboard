import subprocess
import os
import json

FFMPEG = r"C:\Users\hp\.vscode\extensions\kilocode.kilo-code-7.4.1-win32-x64\bin\ffmpeg.exe"
AUDIO_DIR = r"C:\Users\hp\Desktop\dashboard_screens\audio"
os.makedirs(AUDIO_DIR, exist_ok=True)

SCENES = [
    {
        "id": "scene_00_intro",
        "title": "Autonomous Executive Dashboard Platform",
        "badge": "PERSONAL AI DATA ANALYST V3",
        "narration": "Welcome to Personal AI Data Analyst Version 3. A local-first, air-gapped platform designed to transform raw tabular spreadsheets into executive-ready boardroom dashboards with verified calculations and deep automated intelligence."
    },
    {
        "id": "scene_01_upload",
        "title": "Local Data Ingestion & Security",
        "badge": "01 / LOCAL DATA INGESTION",
        "image": r"C:\Users\hp\Desktop\dashboard_screens\01_opening_upload_screen.png",
        "narration": "The workflow begins at the local ingestion hub. Users can drag and drop raw CSV or Excel datasets. With fifty-megabyte streaming guardrails and deterministic SHA-256 fingerprinting, data remains completely private on your local machine."
    },
    {
        "id": "scene_02_cleaning",
        "title": "Guided Quality Profiling & Deduplication",
        "badge": "02 / APPROVAL-BASED DATA CLEANING",
        "image": r"C:\Users\hp\Desktop\dashboard_screens\02_guided_data_cleaning_screen.png",
        "narration": "Next, the platform performs guided data cleaning. It automatically identifies candidate unique keys, detects duplicate rows, missing values, and formatting anomalies. Every transformation requires explicit user approval, preserving a verified audit trail."
    },
    {
        "id": "scene_03_theme",
        "title": "C-Suite Theme Gallery & Styling",
        "badge": "03 / EXECUTIVE THEME GALLERY",
        "image": r"C:\Users\hp\Desktop\dashboard_screens\03_theme_selection_screen.png",
        "narration": "For presentation-ready visuals, users select from five handcrafted executive design themes, including Midnight Executive, Emerald Nebula, and Solar Horizon, with real-time palette simulation and high-contrast boardroom clarity."
    },
    {
        "id": "scene_04_brand",
        "title": "Brand Identity & Header Configuration",
        "badge": "04 / BRAND IDENTITY & HEADER",
        "image": r"C:\Users\hp\Desktop\dashboard_screens\04_header_and_logo_selection_screen.png",
        "narration": "Dashboard configuration starts with brand identity. The engine suggests grounded executive titles based on dataset domain and allows instant logo uploading with custom header alignments."
    },
    {
        "id": "scene_05_kpi",
        "title": "AST Formula Engine & Metric Definition",
        "badge": "05 / DETERMINISTIC KPI FORMULAS",
        "image": r"C:\Users\hp\Desktop\dashboard_screens\05_kpi_adding_screen.png",
        "narration": "Metric creation is driven by a safe Abstract Syntax Tree formula engine. Users can define simple aggregations or ratio metrics with custom filters, units, and decimal precision, validated with instant calculation previews to eliminate hallucinations."
    },
    {
        "id": "scene_06_charts",
        "title": "Smart Chart Topology & AI Recommendation",
        "badge": "06 / SMART CHART TOPOLOGY",
        "image": r"C:\Users\hp\Desktop\dashboard_screens\06_charts_addition_and_recommendation_screen.png",
        "narration": "The platform automatically profiles categorical and continuous fields to recommend optimal chart topologies, providing clear analytical reasoning and interactive live previews across eight chart types."
    },
    {
        "id": "scene_07_dashboard",
        "title": "Executive Runtime & Cross-Filtering",
        "badge": "07 / EXECUTIVE DASHBOARD RUNTIME",
        "image": r"C:\Users\hp\Desktop\dashboard_screens\07_dashboard_ready_screen.png",
        "narration": "The resulting dashboard delivers a fast, production runtime. Multi-dimensional slicers allow real-time cross-filtering across thousands of records, while dynamic number scale switchers support global format standards with zero lag."
    },
    {
        "id": "scene_08_analysis",
        "title": "Automated Executive Story & Narrative",
        "badge": "08 / AI ANALYSIS & EXECUTIVE STORY",
        "image": r"C:\Users\hp\Desktop\dashboard_screens\08_ai_analysis_screen.png",
        "narration": "With a single click, the platform generates a comprehensive executive insights report. It synthesizes verified KPI snapshots, categorical findings, business implications, and actionable recommendations ready for Word or PDF export."
    },
    {
        "id": "scene_09_3d",
        "title": "Interactive 3D WebGL Chart Explorer",
        "badge": "09 / 3D WEBGL CHART EXPLORER",
        "image": r"C:\Users\hp\Desktop\dashboard_screens\09_3d_charts_screen.png",
        "narration": "For spatial and volumetric analysis, any chart can be launched into an interactive 3D WebGL canvas powered by Three.js, complete with orbit controls, dynamic lighting, and projected floating data labels."
    },
    {
        "id": "scene_10_insights",
        "title": "Universal Hidden Insights Engine",
        "badge": "10 / UNIVERSAL HIDDEN INSIGHTS",
        "image": r"C:\Users\hp\Desktop\dashboard_screens\10_unique_ai_insight_screen.png",
        "narration": "Finally, the Universal Hidden Insights Engine cross-examines every remaining column in the dataset, uncovering interaction effects, subgroup performance disparities, risk rate multipliers, and structured mitigation roadmaps in plain English."
    },
    {
        "id": "scene_11_closing",
        "title": "Transparent, Local, Production-Ready",
        "badge": "ENTERPRISE PRIVACY & VERIFIED ACCURACY",
        "narration": "Personal AI Data Analyst Version 3. Delivering transparent, secure, and automated intelligence directly from your local desktop."
    }
]

def get_audio_duration(wav_path):
    cmd = [
        FFMPEG, "-i", wav_path
    ]
    res = subprocess.run(cmd, stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True, errors="replace")
    for line in res.stderr.splitlines():
        if "Duration:" in line:
            # Duration: 00:00:10.50, ...
            part = line.split("Duration:")[1].split(",")[0].strip()
            h, m, s = part.split(":")
            return float(h)*3600 + float(m)*60 + float(s)
    return 10.0

def main():
    print("Generating audio files for all 12 scenes...")
    results = []
    total_sec = 0.0

    for i, sc in enumerate(SCENES):
        wav_file = os.path.join(AUDIO_DIR, f"{sc['id']}.wav")
        clean_text = sc["narration"].replace("'", "''")
        
        # Call PowerShell SAPI
        ps_cmd = f"""
        Add-Type -AssemblyName System.Speech
        $speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
        $speaker.SelectVoice('Microsoft David Desktop')
        $speaker.Rate = 0
        $speaker.Volume = 100
        $speaker.SetOutputToWaveFile('{wav_file}')
        $speaker.Speak('{clean_text}')
        $speaker.Dispose()
        """
        subprocess.run(["powershell", "-Command", ps_cmd], check=True)
        dur = get_audio_duration(wav_file)
        sc["duration"] = dur
        sc["audio"] = wav_file
        total_sec += dur
        print(f"[{i+1}/12] {sc['id']}: {dur:.2f}s -> {sc['badge']}")
        results.append(sc)

    print(f"\nTotal narration duration: {total_sec:.2f} seconds ({total_sec/60:.2f} minutes)")
    with open(os.path.join(AUDIO_DIR, "scenes_metadata.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

if __name__ == "__main__":
    main()
