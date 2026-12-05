"""Regression & performance tests for 50k+ row datasets and batch cleaning."""

import io
import time
import pandas as pd

from app.main import app
from app.core.config import settings
from tests.auth_helpers import make_authenticated_client

client = make_authenticated_client(app, "perf50k")


def test_50k_row_upload_profile_clean_batch_and_undo():
    """Verify 50,000-row dataset uploads, profiles, applies transforms + batch fixes, and undoes quickly."""
    assert settings.MAX_ROWS >= 250_000

    n_rows = 50_000
    df = pd.DataFrame({
        "Order_ID": [f"ORD-{i:06d}" for i in range(n_rows)],
        "Order_Date": [("2024-01-15" if i % 2 == 0 else "2024-02-20") for i in range(n_rows)],
        "Region": [(" North " if i % 3 == 0 else ("south" if i % 3 == 1 else "East")) for i in range(n_rows)],
        "Revenue_Text": [f"${100 + (i % 500)}.50" for i in range(n_rows)],
        "Units": [1 + (i % 10) for i in range(n_rows)],
    })
    buf = io.BytesIO()
    df.to_csv(buf, index=False)
    buf.seek(0)

    t0 = time.perf_counter()
    up = client.post(
        "/api/datasets/upload",
        files={"file": ("sales_50k.csv", buf, "text/csv")},
        data={"dataset_name": "Sales 50K", "analysis_mode": "auto"},
    )
    upload_secs = time.perf_counter() - t0
    assert up.status_code == 201, up.text
    ds = up.json()
    assert ds["row_count"] == n_rows
    assert ds["analysis_mode"] == "advanced"
    assert upload_secs < 15.0, f"50k upload took too long: {upload_secs:.2f}s"

    ds_id = ds["dataset_id"]
    state0_fp = ds["logical_fingerprint"]

    # Profile
    t1 = time.perf_counter()
    prof = client.get(f"/api/datasets/{ds_id}/profile")
    profile_secs = time.perf_counter() - t1
    assert prof.status_code == 200, prof.text
    issues = {i["id"]: i for i in prof.json()["issues"]}
    assert "issue_whitespace_Region" in issues
    assert "issue_number_as_text_Revenue_Text" in issues
    assert "issue_unparsed_date_Order_Date" in issues
    assert profile_secs < 10.0, f"50k profile took too long: {profile_secs:.2f}s"

    # Apply datetime conversion (previously ~32s+, now <1s)
    t2 = time.perf_counter()
    dt_resp = client.post(
        f"/api/datasets/{ds_id}/clean/apply",
        json={
            "action": "convert_type",
            "params": {"column": "Order_Date", "target_type": "datetime", "on_error": "coerce"},
            "approved": True,
        },
    )
    dt_secs = time.perf_counter() - t2
    assert dt_resp.status_code == 200, dt_resp.text
    assert dt_resp.json()["state_index"] == 1
    assert dt_secs < 10.0, f"50k datetime convert took too long: {dt_secs:.2f}s"

    # Batch apply whitespace + numeric conversion in one pass
    t3 = time.perf_counter()
    batch_resp = client.post(
        f"/api/datasets/{ds_id}/clean/apply-batch",
        json={
            "actions": [
                {"action": "trim_whitespace", "params": {"column": "Region"}},
                {"action": "convert_type", "params": {"column": "Revenue_Text", "target_type": "numeric", "on_error": "coerce"}},
            ],
            "approved": True,
        },
    )
    batch_secs = time.perf_counter() - t3
    assert batch_resp.status_code == 200, batch_resp.text
    batch_data = batch_resp.json()
    assert batch_data["state_index"] == 2
    assert batch_data["batch_applied_count"] == 2
    assert batch_data["sample_rows"][0]["Region"] == "North"
    assert isinstance(batch_data["sample_rows"][0]["Revenue_Text"], float)
    assert batch_secs < 10.0, f"50k batch apply took too long: {batch_secs:.2f}s"

    # Undo twice -> restores exact state 0 fingerprint
    u1 = client.post(f"/api/datasets/{ds_id}/undo")
    assert u1.status_code == 200
    assert u1.json()["state_index"] == 1
    u2 = client.post(f"/api/datasets/{ds_id}/undo")
    assert u2.status_code == 200
    assert u2.json()["state_index"] == 0
    assert u2.json()["logical_fingerprint"] == state0_fp
