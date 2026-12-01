"""Phase 3 Tests: Smart sentinel guard, hidden chars, mixed booleans, fuzzy categories, and date bounds."""

import pandas as pd
from app.services.cleaning import profile_data_quality, execute_cleaning_action


def test_smart_sentinel_guard_protects_north_america_code():
    df = pd.DataFrame({
        "Region": ["NA", "EU", "APAC", "LATAM"],
        "Sales": [100, 200, 150, 120],
    })
    issues = profile_data_quality(df, mode="advanced")
    assert not any(i["id"] == "issue_placeholders_Region" for i in issues)


def test_control_chars_and_internal_multispace_cleaned():
    df = pd.DataFrame({
        "City": ["New  York", "San\u00a0Francisco", "Chicago", "Austin"],
        "Sales": [10, 20, 30, 40],
    })
    issues = profile_data_quality(df, mode="advanced")
    ws_issue = next((i for i in issues if i["id"] == "issue_control_multispace_City"), None)
    assert ws_issue is not None
    act = ws_issue["recommended_actions"][0]
    new_df, affected, _ = execute_cleaning_action(df, act["action"], act["params"])
    assert affected == 2
    assert new_df["City"].tolist() == ["New York", "San Francisco", "Chicago", "Austin"]


def test_mixed_boolean_standardized():
    df = pd.DataFrame({
        "Active": ["Yes", "Y", "true", "1", "No", "0"],
        "Val": [1, 2, 3, 4, 5, 6],
    })
    issues = profile_data_quality(df, mode="advanced")
    bool_issue = next((i for i in issues if i["id"] == "issue_mixed_boolean_Active"), None)
    assert bool_issue is not None
    act = bool_issue["recommended_actions"][0]
    new_df, _, _ = execute_cleaning_action(df, act["action"], act["params"])
    assert new_df["Active"].tolist() == ["Yes", "Yes", "Yes", "Yes", "No", "No"]


def test_fuzzy_category_variants_clustered_and_merged():
    df = pd.DataFrame({
        "Channel": ["Facebook Ads", "Facebook Ads", "Facebok Ads", "Google Ads", "Google Ads", "U.S.A.", "USA", "USA"],
        "Spend": [100, 120, 80, 200, 210, 50, 60, 70],
    })
    issues = profile_data_quality(df, mode="advanced")
    fuzzy_issue = next((i for i in issues if i["id"] == "issue_fuzzy_categories_Channel"), None)
    assert fuzzy_issue is not None
    act = fuzzy_issue["recommended_actions"][0]
    new_df, affected, _ = execute_cleaning_action(df, act["action"], act["params"])
    assert affected == 2
    assert set(new_df["Channel"].unique()) == {"Facebook Ads", "Google Ads", "USA"}


def test_implausible_dates_detected_and_nullified():
    df = pd.DataFrame({
        "Order_Date": pd.to_datetime(["2024-05-01", "1750-01-01", "2250-06-15", "2024-06-01"]),
        "Amount": [10, 20, 30, 40],
    })
    issues = profile_data_quality(df, mode="advanced")
    oob_issue = next((i for i in issues if i["id"] == "issue_implausible_dates_Order_Date"), None)
    assert oob_issue is not None
    act = oob_issue["recommended_actions"][0]
    new_df, affected, _ = execute_cleaning_action(df, act["action"], act["params"])
    assert affected == 2
    assert pd.isna(new_df.loc[1, "Order_Date"])
    assert pd.isna(new_df.loc[2, "Order_Date"])
    assert new_df.loc[0, "Order_Date"] == pd.Timestamp("2024-05-01")
