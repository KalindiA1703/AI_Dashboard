"""Privacy-preserving aggregate metrics service for the Admin Analytics Dashboard.

Only computes aggregate counts (COUNT / COUNT DISTINCT / GROUP BY date).
Never reads user dataset contents, files, rows, emails, or passwords.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from app.services.storage import StorageEngine


def _scalar_int(conn: Any, sql: str, params: tuple[Any, ...] = ()) -> int:
    row = conn.execute(sql, params).fetchone()
    if not row:
        return 0
    val = row[0]
    return int(val or 0)


def get_admin_aggregate_metrics() -> Dict[str, Any]:
    """Return aggregate user, upload, cleaning, dashboard, and trend counts."""
    now = datetime.now(timezone.utc)
    cutoff_24h = (now - timedelta(hours=24)).isoformat()
    cutoff_7d = (now - timedelta(days=7)).isoformat()
    cutoff_14d = (now - timedelta(days=13)).date().isoformat()  # inclusive 14-day window

    storage = StorageEngine()
    with storage._get_connection() as conn:
        # 1. Accounts & Logins
        total_accounts = _scalar_int(conn, "SELECT COUNT(*) FROM users")
        active_accounts = _scalar_int(conn, "SELECT COUNT(*) FROM users WHERE is_active = 1")
        logged_in_users = _scalar_int(
            conn, "SELECT COUNT(*) FROM users WHERE last_login_at IS NOT NULL"
        )
        total_logins = _scalar_int(
            conn,
            "SELECT COALESCE(SUM(CASE WHEN COALESCE(login_count, 0) > 0 THEN login_count WHEN last_login_at IS NOT NULL THEN 1 ELSE 0 END), 0) FROM users",
        )
        signups_last_24h = _scalar_int(
            conn, "SELECT COUNT(*) FROM users WHERE created_at >= ?", (cutoff_24h,)
        )
        signups_last_7d = _scalar_int(
            conn, "SELECT COUNT(*) FROM users WHERE created_at >= ?", (cutoff_7d,)
        )
        active_users_last_24h = _scalar_int(
            conn, "SELECT COUNT(*) FROM users WHERE last_login_at >= ?", (cutoff_24h,)
        )
        active_users_last_7d = _scalar_int(
            conn, "SELECT COUNT(*) FROM users WHERE last_login_at >= ?", (cutoff_7d,)
        )

        # 2. Datasets & Uploads
        users_who_uploaded = _scalar_int(
            conn,
            "SELECT COUNT(DISTINCT owner_user_id) FROM datasets WHERE owner_user_id IS NOT NULL",
        )
        total_datasets_uploaded = _scalar_int(conn, "SELECT COUNT(*) FROM datasets")
        csv_uploads = _scalar_int(
            conn,
            "SELECT COUNT(*) FROM datasets WHERE LOWER(original_filename) LIKE ?",
            ("%.csv",),
        )
        xlsx_uploads = _scalar_int(
            conn,
            "SELECT COUNT(*) FROM datasets WHERE LOWER(original_filename) LIKE ? OR LOWER(original_filename) LIKE ?",
            ("%.xlsx", "%.xls"),
        )
        uploads_last_7d = _scalar_int(
            conn, "SELECT COUNT(*) FROM datasets WHERE created_at >= ?", (cutoff_7d,)
        )

        # 3. Cleaning & Transformations
        users_who_cleaned = _scalar_int(
            conn,
            """
            SELECT COUNT(DISTINCT d.owner_user_id)
            FROM operations o
            JOIN datasets d ON o.dataset_id = d.id
            WHERE o.status = 'APPLIED' AND d.owner_user_id IS NOT NULL
            """,
        )
        total_cleaning_operations = _scalar_int(
            conn, "SELECT COUNT(*) FROM operations WHERE status = 'APPLIED'"
        )
        datasets_cleaned = _scalar_int(
            conn, "SELECT COUNT(DISTINCT dataset_id) FROM operations WHERE status = 'APPLIED'"
        )

        # 4. Dashboards & Projects
        users_with_dashboards = _scalar_int(
            conn,
            """
            SELECT COUNT(DISTINCT owner_user_id)
            FROM projects
            WHERE owner_user_id IS NOT NULL
              AND (stage = 'dashboard_runtime' OR status = 'completed')
            """,
        )
        total_completed_dashboards = _scalar_int(
            conn,
            "SELECT COUNT(*) FROM projects WHERE stage = 'dashboard_runtime' OR status = 'completed'",
        )
        total_in_progress_drafts = _scalar_int(
            conn,
            "SELECT COUNT(*) FROM projects WHERE status = 'draft' AND stage != 'dashboard_runtime'",
        )
        total_dashboard_configs = _scalar_int(
            conn, "SELECT COUNT(*) FROM dashboard_configurations"
        )

        # 5. Feedback
        total_feedback_submissions = _scalar_int(
            conn, "SELECT COUNT(*) FROM feedback_submissions"
        )

        # 6. 14-day daily aggregate trend (dates only, zero PII)
        signup_rows = conn.execute(
            """
            SELECT SUBSTR(created_at, 1, 10) AS day, COUNT(*) AS cnt
            FROM users
            WHERE SUBSTR(created_at, 1, 10) >= ?
            GROUP BY SUBSTR(created_at, 1, 10)
            """,
            (cutoff_14d,),
        ).fetchall()
        upload_rows = conn.execute(
            """
            SELECT SUBSTR(created_at, 1, 10) AS day, COUNT(*) AS cnt
            FROM datasets
            WHERE SUBSTR(created_at, 1, 10) >= ?
            GROUP BY SUBSTR(created_at, 1, 10)
            """,
            (cutoff_14d,),
        ).fetchall()
        dashboard_rows = conn.execute(
            """
            SELECT SUBSTR(updated_at, 1, 10) AS day, COUNT(*) AS cnt
            FROM projects
            WHERE (stage = 'dashboard_runtime' OR status = 'completed')
              AND SUBSTR(updated_at, 1, 10) >= ?
            GROUP BY SUBSTR(updated_at, 1, 10)
            """,
            (cutoff_14d,),
        ).fetchall()

    signup_by_day = {str(r["day"]): int(r["cnt"] or 0) for r in signup_rows if r.get("day")}
    upload_by_day = {str(r["day"]): int(r["cnt"] or 0) for r in upload_rows if r.get("day")}
    dashboard_by_day = {str(r["day"]): int(r["cnt"] or 0) for r in dashboard_rows if r.get("day")}

    daily_trend: List[Dict[str, Any]] = []
    start_day = (now - timedelta(days=13)).date()
    for offset in range(14):
        day_str = (start_day + timedelta(days=offset)).isoformat()
        daily_trend.append(
            {
                "date": day_str,
                "signups": signup_by_day.get(day_str, 0),
                "uploads": upload_by_day.get(day_str, 0),
                "dashboards": dashboard_by_day.get(day_str, 0),
            }
        )

    return {
        "generated_at": now.isoformat(),
        "summary": {
            "total_accounts": total_accounts,
            "active_accounts": active_accounts,
            "logged_in_users": logged_in_users,
            "total_logins": total_logins,
            "signups_last_24h": signups_last_24h,
            "signups_last_7d": signups_last_7d,
            "active_users_last_24h": active_users_last_24h,
            "active_users_last_7d": active_users_last_7d,
            "users_who_uploaded": users_who_uploaded,
            "total_datasets_uploaded": total_datasets_uploaded,
            "csv_uploads": csv_uploads,
            "xlsx_uploads": xlsx_uploads,
            "uploads_last_7d": uploads_last_7d,
            "users_who_cleaned": users_who_cleaned,
            "datasets_cleaned": datasets_cleaned,
            "total_cleaning_operations": total_cleaning_operations,
            "users_with_dashboards": users_with_dashboards,
            "total_completed_dashboards": total_completed_dashboards,
            "total_in_progress_drafts": total_in_progress_drafts,
            "total_dashboard_configs": total_dashboard_configs,
            "total_feedback_submissions": total_feedback_submissions,
        },
        "daily_trend": daily_trend,
    }
