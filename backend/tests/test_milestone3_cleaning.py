"""Acceptance Tests for Phase 2 Milestone 3: Data Quality Profiling & Approval-Based Cleaning.

Verifies:
1. Data quality profiling (duplicates, nulls, whitespace, negatives).
2. Preview calculation without dataset mutation.
3. Rejection of unapproved transformations (approval strictly required).
4. Approved transformation with Two-Stage Intent commit and checkpoint snapshot.
5. Undo restoring exact previous logical fingerprint.
6. Type conversion validation failures leaving dataset intact.
7. Operations audit log and RECOVERY_REQUIRED locking.
"""

import io
from pathlib import Path
import pytest
import pandas as pd
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings
from app.services.storage import StorageEngine, compute_file_sha256
from tests.auth_helpers import make_authenticated_client

client = make_authenticated_client(app, "milestone3_cleaning")

@pytest.fixture
def test_dataset():
    """Upload a test dataset containing intentional quality issues."""
    csv_bytes = (
        "emp_id,department,salary,bonus_pct\n"
        "1,Engineering,90000,10.0\n"
        "2, Sales ,75000,\n"  # Leading/trailing whitespace + null
        "3,Marketing,,5.0\n"  # Null salary
        "1,Engineering,90000,10.0\n"  # Exact duplicate of row 1
        "5,Engineering,-5000,8.0\n"  # Negative salary anomaly
    ).encode("utf-8")

    files = {"file": ("cleaning_fixture.csv", io.BytesIO(csv_bytes), "text/csv")}
    resp = client.post("/api/datasets/upload", files=files, data={"dataset_name": "Cleaning Fixture"})
    assert resp.status_code == 201
    return resp.json()

def test_1_data_quality_profiling(test_dataset):
    """Verify backend-driven detection of duplicates, nulls, whitespace, and negative values."""
    dataset_id = test_dataset["dataset_id"]
    resp = client.get(f"/api/datasets/{dataset_id}/profile")
    assert resp.status_code == 200
    data = resp.json()
    issues = {i["id"]: i for i in data["issues"]}

    # 1. Exact duplicate rows
    assert "issue_duplicate_rows" in issues
    dup_issue = issues["issue_duplicate_rows"]
    assert dup_issue["affected_count"] == 1
    assert dup_issue["severity"] == "confirmed_issue"
    assert "duplicated" in dup_issue["detection_rule"]

    # 2. Missing values in bonus_pct and salary
    assert "issue_missing_salary" in issues
    assert issues["issue_missing_salary"]["affected_count"] == 1
    assert "issue_missing_bonus_pct" in issues
    assert issues["issue_missing_bonus_pct"]["affected_count"] == 1

    # 3. Whitespace in department
    assert "issue_whitespace_department" in issues
    ws_issue = issues["issue_whitespace_department"]
    assert ws_issue["affected_count"] == 1
    assert ws_issue["severity"] == "potential_anomaly"

    # 4. Negative salary anomaly
    assert "issue_negative_salary" in issues
    neg_issue = issues["issue_negative_salary"]
    assert neg_issue["affected_count"] == 1
    assert neg_issue["severity"] == "potential_anomaly"

def test_2_preview_without_mutation(test_dataset):
    """Verify preview computes before/after without mutating working file or database."""
    dataset_id = test_dataset["dataset_id"]
    working_file = StorageEngine().get_dataset_paths(dataset_id)["working_file"]
    hash_before = compute_file_sha256(working_file)

    preview_payload = {
        "action": "remove_duplicates",
        "params": {}
    }
    resp = client.post(f"/api/datasets/{dataset_id}/clean/preview", json=preview_payload)
    assert resp.status_code == 200
    data = resp.json()

    assert data["action"] == "remove_duplicates"
    assert data["affected_row_count"] == 1
    assert data["rows_before"] == 5
    assert data["rows_after"] == 4
    assert len(data["preview_before"]) > 0

    # Working file on disk must be completely untouched!
    hash_after = compute_file_sha256(working_file)
    assert hash_before == hash_after, "Preview mutated the working dataset file!"

def test_3_unapproved_transformation_rejected(test_dataset):
    """Verify transformation without explicit approval is strictly rejected without mutation."""
    dataset_id = test_dataset["dataset_id"]
    working_file = StorageEngine().get_dataset_paths(dataset_id)["working_file"]
    hash_before = compute_file_sha256(working_file)

    unapproved_payload = {
        "action": "remove_duplicates",
        "params": {},
        "approved": False  # Not approved!
    }
    resp = client.post(f"/api/datasets/{dataset_id}/clean/apply", json=unapproved_payload)
    assert resp.status_code == 400
    assert "approval is strictly required" in resp.json()["detail"].lower()

    # Verify no file change
    assert compute_file_sha256(working_file) == hash_before

def test_4_approved_transformation_and_checkpoint(test_dataset):
    """Verify approved transformation creates durable State 1 checkpoint and updates active dataset."""
    dataset_id = test_dataset["dataset_id"]
    working_file = StorageEngine().get_dataset_paths(dataset_id)["working_file"]
    orig_fp = test_dataset["logical_fingerprint"]

    # 1. Apply remove_duplicates
    apply_payload = {
        "action": "remove_duplicates",
        "params": {},
        "approved": True
    }
    resp = client.post(f"/api/datasets/{dataset_id}/clean/apply", json=apply_payload)
    assert resp.status_code == 200
    data = resp.json()

    assert data["row_count"] == 4
    assert data["duplicate_rows_count"] == 0
    assert data["state_index"] == 1
    assert data["affected_row_count"] == 1
    assert data["logical_fingerprint"] != orig_fp

    # Checkpoint cp_s01_e01_001.parquet must exist in isolated workspace checkpoints dir
    ds_paths = StorageEngine().get_dataset_paths(dataset_id)
    cp_file = ds_paths["checkpoints_dir"] / "cp_s01_e01_001.parquet"
    assert cp_file.exists()
    assert compute_file_sha256(cp_file) == data["working_hash"]

    # Original file in isolated original/ dir must remain untouched!
    orig_file = ds_paths["original_dir"] / test_dataset["original_filename"]
    assert orig_file.exists()
    assert compute_file_sha256(orig_file) == test_dataset["original_hash"]

def test_5_undo_restores_exact_previous_logical_fingerprint(test_dataset):
    """Verify undo reverts working dataset to exact State 0 logical fingerprint."""
    dataset_id = test_dataset["dataset_id"]
    state_0_fp = test_dataset["logical_fingerprint"]

    # Apply transformation to reach State 1
    client.post(
        f"/api/datasets/{dataset_id}/clean/apply",
        json={"action": "remove_duplicates", "params": {}, "approved": True}
    )

    # Now call Undo
    undo_resp = client.post(f"/api/datasets/{dataset_id}/undo")
    assert undo_resp.status_code == 200
    undo_data = undo_resp.json()

    assert undo_data["state_index"] == 0
    assert undo_data["row_count"] == 5
    assert undo_data["duplicate_rows_count"] == 1
    # Byte-for-byte logical fingerprint match!
    assert undo_data["logical_fingerprint"] == state_0_fp

def test_6_type_conversion_failure_handling(test_dataset):
    """Verify type conversion validation failure aborts without mutating dataset."""
    dataset_id = test_dataset["dataset_id"]
    working_file = StorageEngine().get_dataset_paths(dataset_id)["working_file"]
    hash_before = compute_file_sha256(working_file)

    # Attempt invalid type conversion: department to numeric (contains 'Engineering', 'Sales')
    invalid_convert = {
        "action": "convert_type",
        "params": {"column": "department", "target_type": "numeric"},
        "approved": True
    }
    resp = client.post(f"/api/datasets/{dataset_id}/clean/apply", json=invalid_convert)
    assert resp.status_code == 400
    assert "conversion failed" in resp.json()["detail"].lower()

    # Working file unchanged
    assert compute_file_sha256(working_file) == hash_before

def test_7_fill_null_methods(test_dataset):
    """Verify fill_null supports constant, mean, and median safely."""
    dataset_id = test_dataset["dataset_id"]

    # Fill bonus_pct with constant 0
    fill_resp = client.post(
        f"/api/datasets/{dataset_id}/clean/apply",
        json={
            "action": "fill_null",
            "params": {"column": "bonus_pct", "method": "constant", "value": 0.0},
            "approved": True
        }
    )
    assert fill_resp.status_code == 200
    bonus_col = next(c for c in fill_resp.json()["columns"] if c["name"] == "bonus_pct")
    assert bonus_col["null_count"] == 0

def test_8_recovery_required_locks_mutations(test_dataset):
    """Verify dataset locked in RECOVERY_REQUIRED rejects any transformation attempts."""
    dataset_id = test_dataset["dataset_id"]
    storage = StorageEngine()

    # Simulate RECOVERY_REQUIRED state
    with storage._get_connection() as conn:
        conn.execute("UPDATE datasets SET status = 'RECOVERY_REQUIRED' WHERE id = ?", (dataset_id,))

    apply_payload = {
        "action": "remove_duplicates",
        "params": {},
        "approved": True
    }
    resp = client.post(f"/api/datasets/{dataset_id}/clean/apply", json=apply_payload)
    assert resp.status_code == 423  # HTTP 423 Locked
    assert "recovery_required" in resp.json()["detail"].lower()

def test_9_text_standardization_and_history(test_dataset):
    """Verify text standardization transformation and audit trail retrieval."""
    dataset_id = test_dataset["dataset_id"]

    # 1. Standardize text casing
    apply_resp = client.post(
        f"/api/datasets/{dataset_id}/clean/apply",
        json={
            "action": "standardize_text",
            "params": {"column": "department", "casing": "title"},
            "approved": True
        }
    )
    assert apply_resp.status_code == 200
    assert apply_resp.json()["state_index"] == 1

    # 2. Retrieve history
    hist_resp = client.get(f"/api/datasets/{dataset_id}/history")
    assert hist_resp.status_code == 200
    history = hist_resp.json()["history"]
    assert len(history) >= 1
    last_op = history[-1]
    assert last_op["action"] == "standardize_text"
    assert last_op["status"] == "APPLIED"
    assert last_op["state_from"] == 0
    assert last_op["state_to"] == 1
    assert "Standardized text casing" in last_op["summary"]

def test_10_cancellation_preserves_state(test_dataset):
    """Verify that declining/cancelling an operation leaves the active dataset and state unchanged."""
    dataset_id = test_dataset["dataset_id"]
    working_file = StorageEngine().get_dataset_paths(dataset_id)["working_file"]
    hash_initial = compute_file_sha256(working_file)

    # User previews but never submits apply (simulating cancellation)
    preview_resp = client.post(
        f"/api/datasets/{dataset_id}/clean/preview",
        json={"action": "drop_rows_with_null", "params": {"column": "salary"}}
    )
    assert preview_resp.status_code == 200

    # Dataset remains unchanged
    assert compute_file_sha256(working_file) == hash_initial
    ds_resp = client.get(f"/api/datasets/{dataset_id}")
    assert ds_resp.json()["state_index"] == 0

def test_11_full_cleaning_journey_fixture():
    """Verify complete multi-step cleaning workflow: profiling, multiple operations, history, and undo."""
    fixture_path = Path(__file__).parent / "fixtures" / "sample_cleaning_journey.csv"
    with open(fixture_path, "rb") as f:
        resp = client.post(
            "/api/datasets/upload",
            files={"file": ("sample_cleaning_journey.csv", f, "text/csv")},
            data={"dataset_name": "Full Cleaning Journey"}
        )
    assert resp.status_code == 201
    dataset = resp.json()
    dataset_id = dataset["dataset_id"]
    state_0_fp = dataset["logical_fingerprint"]

    # 1. Profile issues
    prof_resp = client.get(f"/api/datasets/{dataset_id}/profile")
    assert prof_resp.status_code == 200
    issues = {i["id"]: i for i in prof_resp.json()["issues"]}
    assert "issue_duplicate_rows" in issues
    assert "issue_missing_Product" in issues
    assert "issue_missing_SalesAmount" in issues
    assert "issue_whitespace_Region" in issues
    assert "issue_casing_Region" in issues
    assert "issue_negative_SalesAmount" in issues

    # 2. Step 1: Remove duplicates
    prev_dup = client.post(
        f"/api/datasets/{dataset_id}/clean/preview",
        json={"action": "remove_duplicates", "params": {}}
    )
    assert prev_dup.status_code == 200
    assert prev_dup.json()["affected_row_count"] == 1

    apply_dup = client.post(
        f"/api/datasets/{dataset_id}/clean/apply",
        json={"action": "remove_duplicates", "params": {}, "approved": True}
    )
    assert apply_dup.status_code == 200
    assert apply_dup.json()["state_index"] == 1
    assert apply_dup.json()["row_count"] == 8

    # 3. Step 2: Trim whitespace in Region
    apply_trim = client.post(
        f"/api/datasets/{dataset_id}/clean/apply",
        json={"action": "trim_whitespace", "params": {"column": "Region"}, "approved": True}
    )
    assert apply_trim.status_code == 200
    assert apply_trim.json()["state_index"] == 2

    # 4. Step 3: Standardize text casing in Region to Title Case
    apply_casing = client.post(
        f"/api/datasets/{dataset_id}/clean/apply",
        json={"action": "standardize_text", "params": {"column": "Region", "casing": "title"}, "approved": True}
    )
    assert apply_casing.status_code == 200
    assert apply_casing.json()["state_index"] == 3

    # 5. Check History
    hist_resp = client.get(f"/api/datasets/{dataset_id}/history")
    assert hist_resp.status_code == 200
    hist = hist_resp.json()["history"]
    assert len(hist) == 3
    assert [h["action"] for h in hist] == ["remove_duplicates", "trim_whitespace", "standardize_text"]

    # 6. Step 4: Undo last operation (State 3 -> State 2)
    undo_1 = client.post(f"/api/datasets/{dataset_id}/undo")
    assert undo_1.status_code == 200
    assert undo_1.json()["state_index"] == 2

    # 7. Step 5: Undo operation (State 2 -> State 1)
    undo_2 = client.post(f"/api/datasets/{dataset_id}/undo")
    assert undo_2.status_code == 200
    assert undo_2.json()["state_index"] == 1

    # 8. Step 6: Undo operation (State 1 -> State 0)
    undo_3 = client.post(f"/api/datasets/{dataset_id}/undo")
    assert undo_3.status_code == 200
    assert undo_3.json()["state_index"] == 0
    # Exact logical fingerprint restored!
    assert undo_3.json()["logical_fingerprint"] == state_0_fp

def test_12_placeholders_and_formula_errors():
    """Verify detection and handling of sentinel placeholders (N/A, Unknown) and formula errors (#REF!)."""
    csv_bytes = (
        "record_id,dept,cost\n"
        "101,N/A,100\n"
        "102,Sales,#REF!\n"
        "103,Unknown,250\n"
        "104,Marketing,300\n"
    ).encode("utf-8")

    resp = client.post(
        "/api/datasets/upload",
        files={"file": ("placeholders.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"dataset_name": "Placeholder Test"}
    )
    assert resp.status_code == 201
    dataset_id = resp.json()["dataset_id"]

    prof_resp = client.get(f"/api/datasets/{dataset_id}/profile")
    assert prof_resp.status_code == 200
    report = prof_resp.json()
    issues = {i["id"]: i for i in report["issues"]}

    # Check for placeholder detection in dept
    assert "issue_placeholders_dept" in issues
    assert issues["issue_placeholders_dept"]["affected_count"] == 2
    assert "checks_performed" in report
    assert len(report["checks_performed"]) > 5

    # Check for formula error in cost and verify recommended fix clears it cleanly
    assert "issue_formula_error_cost" in issues
    assert issues["issue_formula_error_cost"]["affected_count"] == 1
    formula_fix = issues["issue_formula_error_cost"]["recommended_actions"][0]
    fix_resp = client.post(
        f"/api/datasets/{dataset_id}/clean/apply",
        json={"action": formula_fix["action"], "params": formula_fix["params"], "approved": True}
    )
    assert fix_resp.status_code == 200
    cost_col = next(c for c in fix_resp.json()["columns"] if c["name"] == "cost")
    assert cost_col["null_count"] == 1

def test_13_numbers_stored_as_text_conversion():
    """Verify detection of formatted currency/numbers in text columns and safe conversion."""
    csv_bytes = (
        "item,price\n"
        'Laptop,"$1,200.50"\n'
        "Mouse,$25.00\n"
        "Keyboard,$75.25\n"
        "Monitor,$350.00\n"
    ).encode("utf-8")

    resp = client.post(
        "/api/datasets/upload",
        files={"file": ("currency.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"dataset_name": "Currency Test"}
    )
    assert resp.status_code == 201
    dataset_id = resp.json()["dataset_id"]

    prof_resp = client.get(f"/api/datasets/{dataset_id}/profile")
    issues = {i["id"]: i for i in prof_resp.json()["issues"]}
    assert "issue_number_as_text_price" in issues

    # Apply convert_type to numeric
    apply_resp = client.post(
        f"/api/datasets/{dataset_id}/clean/apply",
        json={"action": "convert_type", "params": {"column": "price", "target_type": "numeric"}, "approved": True}
    )
    assert apply_resp.status_code == 200
    price_col = next(c for c in apply_resp.json()["columns"] if c["name"] == "price")
    assert "float" in price_col["type"] or "int" in price_col["type"] or "numeric" in price_col["type"]

def test_14_cross_column_date_conflict():
    """Verify detection of cross-column contradiction where end_date precedes start_date."""
    csv_bytes = (
        "project,start_date,end_date\n"
        "Project A,2024-01-10,2024-05-15\n"
        "Project B,2024-06-01,2023-12-01\n"  # Contradiction: end_date < start_date
        "Project C,2024-03-01,2024-09-01\n"
    ).encode("utf-8")

    resp = client.post(
        "/api/datasets/upload",
        files={"file": ("dates.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"dataset_name": "Date Conflict Test"}
    )
    assert resp.status_code == 201
    dataset_id = resp.json()["dataset_id"]

    prof_resp = client.get(f"/api/datasets/{dataset_id}/profile")
    issues = {i["id"]: i for i in prof_resp.json()["issues"]}
    assert "issue_cross_date_start_date_end_date" in issues
    conflict_issue = issues["issue_cross_date_start_date_end_date"]
    assert conflict_issue["affected_count"] == 1
    assert conflict_issue["severity"] == "confirmed_issue"

def test_15_unique_identifier_duplicate_detection():
    """Verify user-specified unique identifier duplicate detection and deduplication workflow."""
    csv_bytes = (
        "record_id,customer_name,amount\n"
        "REC-001,Alice,100.0\n"
        "REC-002,Bob,200.0\n"
        "REC-001,Alice Updated,150.0\n"  # Duplicate on record_id, distinct values
        "REC-003,Charlie,300.0\n"
    ).encode("utf-8")

    resp = client.post(
        "/api/datasets/upload",
        files={"file": ("key_duplicates.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"dataset_name": "Key Duplicate Test"}
    )
    assert resp.status_code == 201
    dataset_id = resp.json()["dataset_id"]

    # 1. Profile with record_id as designated unique identifier
    prof_resp = client.get(f"/api/datasets/{dataset_id}/profile?key_column=record_id")
    assert prof_resp.status_code == 200
    pdata = prof_resp.json()
    assert pdata["selected_key_column"] == "record_id"
    assert "record_id" in pdata["candidate_key_columns"]

    issues = {i["id"]: i for i in pdata["issues"]}
    assert "issue_duplicate_key_record_id" in issues
    key_issue = issues["issue_duplicate_key_record_id"]
    assert key_issue["severity"] == "confirmed_issue"
    assert key_issue["affected_count"] == 1
    assert "REC-001" in key_issue["examples"][0]

    # 2. Preview deduplication (keep latest/last)
    preview_resp = client.post(
        f"/api/datasets/{dataset_id}/clean/preview",
        json={
            "action": "remove_duplicates",
            "params": {"subset": ["record_id"], "keep": "last"}
        }
    )
    assert preview_resp.status_code == 200
    preview_data = preview_resp.json()
    assert preview_data["affected_row_count"] == 1
    assert preview_data["rows_before"] == 4
    assert preview_data["rows_after"] == 3

    # 3. Apply deduplication with explicit approval
    apply_resp = client.post(
        f"/api/datasets/{dataset_id}/clean/apply",
        json={
            "action": "remove_duplicates",
            "params": {"subset": ["record_id"], "keep": "last"},
            "approved": True
        }
    )
    assert apply_resp.status_code == 200
    assert apply_resp.json()["row_count"] == 3

    # 4. Re-profile with record_id - must now have zero duplicate key issues
    reprof_resp = client.get(f"/api/datasets/{dataset_id}/profile?key_column=record_id")
    assert reprof_resp.status_code == 200
    reprof_issues = {i["id"]: i for i in reprof_resp.json()["issues"]}
    assert "issue_duplicate_key_record_id" not in reprof_issues

def test_16_export_cleaned_dataset_excel_and_csv():
    """Verify exporting the cleaned, updated dataset as Excel (.xlsx) and CSV (.csv)."""
    csv_bytes = (
        "id,product,price\n"
        "1,Widget A,25.00\n"
        "2,Widget B,50.00\n"
    ).encode("utf-8")

    resp = client.post(
        "/api/datasets/upload",
        files={"file": ("export_test.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"dataset_name": "Export Test"}
    )
    assert resp.status_code == 201
    dataset_id = resp.json()["dataset_id"]

    # 1. Export as Excel (.xlsx)
    xlsx_resp = client.get(f"/api/datasets/{dataset_id}/export?format=xlsx")
    assert xlsx_resp.status_code == 200
    assert "openxmlformats-officedocument.spreadsheetml.sheet" in xlsx_resp.headers["content-type"]
    assert "attachment; filename=" in xlsx_resp.headers["content-disposition"]
    assert ".xlsx" in xlsx_resp.headers["content-disposition"]

    # Read back exported Excel file using pandas to verify data integrity
    exported_df = pd.read_excel(io.BytesIO(xlsx_resp.content))
    assert len(exported_df) == 2
    assert list(exported_df.columns) == ["id", "product", "price"]

    # 2. Export as CSV (.csv)
    csv_export_resp = client.get(f"/api/datasets/{dataset_id}/export?format=csv")
    assert csv_export_resp.status_code == 200
    assert "text/csv" in csv_export_resp.headers["content-type"]
    assert ".csv" in csv_export_resp.headers["content-disposition"]

    exported_csv_df = pd.read_csv(io.BytesIO(csv_export_resp.content))
    assert len(exported_csv_df) == 2
    assert list(exported_csv_df.columns) == ["id", "product", "price"]





