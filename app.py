"""
AquaSave – Hostel Water Consumption Monitoring Dashboard
--------------------------------------------------------
Flask web application serving dashboard views, JSON APIs for dynamic
charts/alerts, manual reading entry, CSV import, and CSV report downloads.

Security note:
    Local development runs with debug=False by default (or via run_windows.bat).
    Never enable Flask debug mode (debug=True) in a public or production deployment.
"""

import os
from datetime import date

from flask import (
    Flask,
    Response,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)

import database as db

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get(
    "AQUASAVE_SECRET_KEY", "aquasave-local-dev-key-change-for-prod"
)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB CSV upload limit

# Initialize SQLite schema and first-launch demo dataset
db.init_db()


@app.context_processor
def inject_globals():
    """Provide shared navigation context (floors, active alert count, baseline state)."""
    active_alerts = db.get_alerts()
    active_count = sum(
        1 for a in active_alerts if a["status"] in db.ACTIVE_ALERT_STATUSES
    )
    baseline_statuses = db.get_baseline_status_by_floor()
    any_baseline_ready = any(b["baseline_ready"] for b in baseline_statuses)
    has_any_readings = any(b["readings_count"] > 0 for b in baseline_statuses)
    return {
        "floors": db.FLOORS,
        "alert_statuses": db.ALERT_STATUSES,
        "active_alert_badge": active_count,
        "is_demo_dataset": db.is_demo_dataset(),
        "baseline_statuses": baseline_statuses,
        "any_baseline_ready": any_baseline_ready,
        "has_any_readings": has_any_readings,
    }


@app.route("/")
def dashboard():
    """Overview Dashboard with summary cards, 4-floor monitoring, charts, and tables."""
    floor_filter = request.args.get("floor", "ALL")
    start_date = request.args.get("start_date", "")
    end_date = request.args.get("end_date", "")
    data = db.get_dashboard_data(
        floor_filter=floor_filter,
        start_date=start_date or None,
        end_date=end_date or None,
    )
    return render_template(
        "dashboard.html",
        active_page="overview",
        data=data,
        today_iso=date.today().isoformat(),
    )


@app.route("/api/dashboard")
def api_dashboard():
    """JSON API used by Overview filters to update cards, charts, and tables dynamically."""
    floor_filter = request.args.get("floor", "ALL")
    start_date = request.args.get("start_date", "")
    end_date = request.args.get("end_date", "")
    data = db.get_dashboard_data(
        floor_filter=floor_filter,
        start_date=start_date or None,
        end_date=end_date or None,
    )
    return jsonify(data)


@app.route("/readings", methods=["GET", "POST"])
def readings():
    """Manual meter reading entry, edit/correction, deletion, and readings table."""
    if request.method == "POST":
        floor = request.form.get("floor", "").strip()
        reading_date = request.form.get("reading_date", "").strip()
        meter_reading = request.form.get("meter_reading", "").strip()
        allow_update = request.form.get("allow_update") == "on"

        success, msg, alert_triggered = db.save_meter_reading(
            floor=floor,
            reading_date=reading_date,
            meter_reading_raw=meter_reading,
            allow_update=allow_update,
        )
        if success:
            flash(msg, "success")
            if alert_triggered:
                flash(
                    f"Anomaly indicator triggered for {floor} on {reading_date}: "
                    "consumption exceeded 150% of its 7-day baseline. Review on the Alerts page.",
                    "warning",
                )
            return redirect(url_for("readings"))
        else:
            flash(msg, "error")

    floor_filter = request.args.get("floor", "ALL")
    start_date = request.args.get("start_date", "")
    end_date = request.args.get("end_date", "")

    clean_start = db.parse_valid_date(start_date) if start_date else None
    clean_end = db.parse_valid_date(end_date) if end_date else None
    all_readings = db.get_all_readings_with_consumption(
        floor=floor_filter if floor_filter in db.FLOORS else None,
        start_date=clean_start,
        end_date=clean_end,
    )

    return render_template(
        "readings.html",
        active_page="readings",
        readings=all_readings,
        floor_filter=floor_filter,
        start_date=clean_start or "",
        end_date=clean_end or "",
        today_iso=date.today().isoformat(),
    )


@app.route("/readings/batch", methods=["POST"])
def batch_readings():
    """Save meter readings for multiple floors for a single date."""
    reading_date = request.form.get("reading_date", "").strip()
    allow_update = request.form.get("allow_update") == "on"
    next_page = request.form.get("next_page", "readings")

    floor_readings = {
        "Floor 1": request.form.get("reading_floor_1", ""),
        "Floor 2": request.form.get("reading_floor_2", ""),
        "Floor 3": request.form.get("reading_floor_3", ""),
        "Floor 4": request.form.get("reading_floor_4", ""),
    }

    saved_msgs, error_msgs, alert_msgs = db.save_batch_meter_readings(
        reading_date=reading_date,
        floor_readings=floor_readings,
        allow_update=allow_update,
    )
    for m in saved_msgs:
        flash(m, "success")
    for m in alert_msgs:
        flash(m, "warning")
    for m in error_msgs:
        flash(m, "error")

    if next_page == "dashboard":
        return redirect(url_for("dashboard"))
    return redirect(url_for("readings"))


@app.route("/readings/delete/<int:reading_id>", methods=["POST"])
def delete_reading(reading_id):
    """Delete a meter reading and recalculate affected floor consumption."""
    success, msg = db.delete_meter_reading(reading_id)
    flash(msg, "success" if success else "error")
    return redirect(url_for("readings"))


@app.route("/analytics")
def analytics():
    """Consumption Analytics page with trends, weekly summaries, and period comparison."""
    floor_filter = request.args.get("floor", "ALL")
    start_date = request.args.get("start_date", "")
    end_date = request.args.get("end_date", "")
    data = db.get_analytics_data(
        floor_filter=floor_filter,
        start_date=start_date or None,
        end_date=end_date or None,
    )
    return render_template("analytics.html", active_page="analytics", data=data)


@app.route("/api/analytics")
def api_analytics():
    """JSON API for dynamic Consumption Analytics filtering."""
    floor_filter = request.args.get("floor", "ALL")
    start_date = request.args.get("start_date", "")
    end_date = request.args.get("end_date", "")
    data = db.get_analytics_data(
        floor_filter=floor_filter,
        start_date=start_date or None,
        end_date=end_date or None,
    )
    return jsonify(data)


@app.route("/alerts")
def alerts():
    """Alert Management page with floor, status, and date-range filters."""
    floor_filter = request.args.get("floor", "ALL")
    status_filter = request.args.get("status", "ALL")
    start_date = db.parse_valid_date(request.args.get("start_date", "")) or ""
    end_date = db.parse_valid_date(request.args.get("end_date", "")) or ""

    alerts_list = db.get_alerts(
        floor=floor_filter if floor_filter in db.FLOORS else None,
        status=status_filter if status_filter in db.ALERT_STATUSES else None,
        start_date=start_date or None,
        end_date=end_date or None,
    )
    all_alerts = db.get_alerts()
    counts = {st: 0 for st in db.ALERT_STATUSES}
    for a in all_alerts:
        counts[a["status"]] = counts.get(a["status"], 0) + 1

    return render_template(
        "alerts.html",
        active_page="alerts",
        alerts=alerts_list,
        counts=counts,
        active_count=counts["Open"] + counts["Under Investigation"],
        floor_filter=floor_filter,
        status_filter=status_filter,
        start_date=start_date,
        end_date=end_date,
    )


@app.route("/api/alerts/<int:alert_id>/status", methods=["POST"])
def api_update_alert_status(alert_id):
    """Persist alert status changes immediately to SQLite."""
    payload = request.get_json(silent=True) or {}
    new_status = payload.get("status", "")
    success, msg = db.update_alert_status(alert_id, new_status)
    if not success:
        return jsonify({"ok": False, "message": msg}), 400

    all_alerts = db.get_alerts()
    active_count = sum(
        1 for a in all_alerts if a["status"] in db.ACTIVE_ALERT_STATUSES
    )
    return jsonify(
        {
            "ok": True,
            "message": msg,
            "status": new_status,
            "active_count": active_count,
        }
    )


@app.route("/upload", methods=["GET", "POST"])
def upload():
    """CSV Import page with full pre-commit validation and clear error reporting."""
    upload_result = None
    if request.method == "POST":
        uploaded_file = request.files.get("csv_file")
        duplicate_policy = request.form.get("duplicate_policy", "reject")

        if not uploaded_file or not uploaded_file.filename:
            flash("Please choose a CSV file to upload.", "error")
        elif not uploaded_file.filename.lower().endswith(".csv"):
            flash("Invalid file type. Only .csv files are accepted.", "error")
        else:
            success, inserted, updated, errors = db.import_readings_csv(
                uploaded_file.stream, duplicate_policy=duplicate_policy
            )
            if success:
                parts = []
                if inserted:
                    parts.append(f"{inserted} new record(s) imported")
                if updated:
                    parts.append(f"{updated} existing record(s) updated")
                summary_msg = "CSV import completed: " + (", ".join(parts) or "no changes") + "."
                flash(summary_msg, "success")
                upload_result = {
                    "success": True,
                    "inserted": inserted,
                    "updated": updated,
                    "total": inserted + updated,
                }
            else:
                flash(
                    f"CSV import failed with {len(errors)} validation error(s). No records were changed.",
                    "error",
                )
                upload_result = {"success": False, "errors": errors}

    return render_template(
        "upload.html", active_page="upload", upload_result=upload_result
    )


@app.route("/download-sample-csv")
def download_sample_csv():
    """Provide a downloadable sample CSV aligned with current stored readings."""
    csv_text = db.generate_dynamic_sample_csv()
    return Response(
        csv_text,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=sample_readings.csv"},
    )


@app.route("/reports")
def reports():
    """Reports and Downloads page generated dynamically from SQLite."""
    start_date = request.args.get("start_date", "")
    end_date = request.args.get("end_date", "")
    data = db.get_reports_data(
        start_date=start_date or None,
        end_date=end_date or None,
    )
    return render_template("reports.html", active_page="reports", data=data)


@app.route("/download/<report_type>")
def download_report(report_type):
    """Download CSV exports for readings, consumption, floor summaries, or alerts."""
    start_date = request.args.get("start_date", "")
    end_date = request.args.get("end_date", "")
    csv_text, filename = db.generate_csv_export(
        report_type,
        start_date=start_date or None,
        end_date=end_date or None,
    )
    if csv_text is None:
        flash("Unknown report export type requested.", "error")
        return redirect(url_for("reports"))

    return Response(
        csv_text,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@app.route("/restore-demo", methods=["POST"])
def restore_demo():
    """Load the optional 21-day simulated demo dataset after user confirmation."""
    db.restore_demo_data()
    flash(
        "Optional 21-day simulated demo dataset has been loaded.",
        "success",
    )
    return redirect(url_for("dashboard"))


@app.route("/clear-data", methods=["POST"])
def clear_data():
    """Clear all readings and alerts back to the clean empty initial state."""
    db.clear_all_data()
    flash(
        "All meter readings and alerts have been cleared. You can now enter readings from scratch.",
        "success",
    )
    return redirect(url_for("dashboard"))


@app.route("/about")
def about():
    """About Project page with title, objective, scope, and prototype limitations."""
    return render_template("about.html", active_page="about")


@app.errorhandler(413)
def file_too_large(_err):
    flash("Uploaded file is too large. Maximum allowed CSV size is 5 MB.", "error")
    return redirect(url_for("upload"))


@app.errorhandler(404)
def not_found(_err):
    return render_template("about.html", active_page="", not_found_mode=True), 404


@app.errorhandler(500)
def server_error(_err):
    return (
        "An unexpected application error occurred. Please check your input or restart AquaSave.",
        500,
    )


if __name__ == "__main__":
    # Debug mode is intentionally disabled for safety.
    # For local troubleshooting only, set AQUASAVE_DEBUG=1 in your environment.
    debug_flag = os.environ.get("AQUASAVE_DEBUG", "0") == "1"
    port = int(os.environ.get("PORT", "5000"))
    host = "0.0.0.0" if "PORT" in os.environ else "127.0.0.1"
    app.run(host=host, port=port, debug=debug_flag)
