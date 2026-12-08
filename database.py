"""
AquaSave Database & Analytics Engine
------------------------------------
Handles SQLite schema creation, deterministic demo data initialization,
meter reading validation, consumption calculation, rule-based anomaly
detection, CSV import/export, and analytics queries.
"""

import csv
import io
import math
import os
import sqlite3
from datetime import date, datetime, timedelta

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("AQUASAVE_DB_PATH") or os.path.join(BASE_DIR, "aquasave.db")

FLOORS = ["Floor 1", "Floor 2", "Floor 3", "Floor 4"]
ALERT_STATUSES = ["Open", "Under Investigation", "Resolved", "False Alarm"]
ACTIVE_ALERT_STATUSES = ("Open", "Under Investigation")
BASELINE_WINDOW = 7
ANOMALY_MULTIPLIER = 1.5  # 150% of 7-day baseline


def get_connection():
    """Return a SQLite connection configured with Row factory."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create SQLite tables if needed. Starts completely empty so users enter readings."""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS meter_readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                floor TEXT NOT NULL CHECK(floor IN ('Floor 1', 'Floor 2', 'Floor 3', 'Floor 4')),
                reading_date TEXT NOT NULL,
                meter_reading REAL NOT NULL CHECK(meter_reading >= 0),
                created_at TEXT NOT NULL,
                UNIQUE(floor, reading_date)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                floor TEXT NOT NULL CHECK(floor IN ('Floor 1', 'Floor 2', 'Floor 3', 'Floor 4')),
                alert_date TEXT NOT NULL,
                consumption REAL NOT NULL,
                baseline REAL NOT NULL,
                message TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Open'
                    CHECK(status IN ('Open', 'Under Investigation', 'Resolved', 'False Alarm')),
                created_at TEXT NOT NULL,
                UNIQUE(floor, alert_date)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS app_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "INSERT OR IGNORE INTO app_meta (key, value) VALUES ('is_demo_dataset', '0')"
        )


def _seed_demo_data_internal(conn):
    """
    Populate 21 days of realistic deterministic sample readings across 4 floors.
    Includes one deliberate unusual consumption spike on Floor 3 to demonstrate
    the rule-based anomaly detection system.
    """
    end_date = date.today()
    start_date = end_date - timedelta(days=20)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    initial_readings = {
        "Floor 1": 10000.0,
        "Floor 2": 8500.0,
        "Floor 3": 12000.0,
        "Floor 4": 7200.0,
    }

    # 20 daily consumption increments (Day 1..Day 20 after Day 0 baseline)
    daily_patterns = {
        "Floor 1": [
            820, 845, 790, 860, 880, 910, 835, 810, 850, 870,
            840, 825, 895, 860, 830, 845, 875, 850, 865, 840,
        ],
        "Floor 2": [
            710, 695, 730, 740, 705, 760, 720, 690, 715, 735,
            725, 700, 750, 730, 710, 720, 745, 715, 730, 725,
        ],
        "Floor 3": [
            1080, 1120, 1050, 1140, 1100, 1160, 1090, 1110, 1070, 1130,
            1105, 1095, 1150, 1120, 1085, 1115, 1135, 1980, 1140, 1110,
        ],  # Index 17 (2 days ago): 1,980 L vs ~1,115 L 7-day baseline (>150%)
        "Floor 4": [
            610, 595, 625, 640, 605, 650, 620, 600, 615, 635,
            625, 610, 645, 630, 605, 620, 640, 615, 625, 630,
        ],
    }

    for floor in FLOORS:
        cumulative = initial_readings[floor]
        conn.execute(
            """
            INSERT INTO meter_readings (floor, reading_date, meter_reading, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (floor, start_date.isoformat(), cumulative, now_str),
        )
        for day_offset, increment in enumerate(daily_patterns[floor], start=1):
            cumulative += increment
            r_date = (start_date + timedelta(days=day_offset)).isoformat()
            conn.execute(
                """
                INSERT INTO meter_readings (floor, reading_date, meter_reading, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (floor, r_date, cumulative, now_str),
            )

    for floor in FLOORS:
        recalculate_and_detect_for_floor(conn, floor)

    conn.execute(
        "INSERT OR REPLACE INTO app_meta (key, value) VALUES ('is_demo_dataset', '1')"
    )
    conn.execute(
        "INSERT OR REPLACE INTO app_meta (key, value) VALUES ('demo_initialized', '1')"
    )


def restore_demo_data():
    """Destructively clear existing readings/alerts and load optional sample demo data."""
    with get_connection() as conn:
        conn.execute("DELETE FROM alerts")
        conn.execute("DELETE FROM meter_readings")
        _seed_demo_data_internal(conn)


def clear_all_data():
    """Clear all stored readings and alerts back to a clean empty initial state."""
    with get_connection() as conn:
        conn.execute("DELETE FROM alerts")
        conn.execute("DELETE FROM meter_readings")
        conn.execute(
            "INSERT OR REPLACE INTO app_meta (key, value) VALUES ('is_demo_dataset', '0')"
        )


def is_demo_dataset():
    """Return True if the current database still reflects the simulated demo flag."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT value FROM app_meta WHERE key = 'is_demo_dataset'"
        ).fetchone()
        return row is not None and row["value"] == "1"


def parse_valid_date(date_str):
    """Validate YYYY-MM-DD format and return normalized string, or None if invalid."""
    if not isinstance(date_str, str):
        return None
    cleaned = date_str.strip()
    if not cleaned:
        return None
    try:
        parsed = datetime.strptime(cleaned, "%Y-%m-%d").date()
        return parsed.isoformat()
    except ValueError:
        return None


def parse_non_negative_float(value):
    """Parse finite non-negative float, returning None on invalid or negative values."""
    try:
        num = float(str(value).strip())
    except (ValueError, TypeError):
        return None
    if not math.isfinite(num) or num < 0:
        return None
    return round(num, 2)


def get_floor_readings_with_consumption(conn, floor):
    """
    Return all readings for a single floor ordered by date ASC,
    each enriched with calculated `consumption` (None for first reading)
    and `previous_reading`.
    """
    rows = conn.execute(
        """
        SELECT id, floor, reading_date, meter_reading, created_at
        FROM meter_readings
        WHERE floor = ?
        ORDER BY reading_date ASC
        """,
        (floor,),
    ).fetchall()

    enriched = []
    prev_val = None
    prev_date = None
    for idx, r in enumerate(rows):
        curr_val = float(r["meter_reading"])
        consumption = None if idx == 0 else round(curr_val - prev_val, 2)
        gap_days = None
        if prev_date is not None:
            d1 = datetime.strptime(prev_date, "%Y-%m-%d").date()
            d2 = datetime.strptime(r["reading_date"], "%Y-%m-%d").date()
            gap_days = (d2 - d1).days

        enriched.append(
            {
                "id": r["id"],
                "floor": r["floor"],
                "reading_date": r["reading_date"],
                "meter_reading": curr_val,
                "previous_reading": prev_val,
                "consumption": consumption,
                "gap_days": gap_days,
                "created_at": r["created_at"],
            }
        )
        prev_val = curr_val
        prev_date = r["reading_date"]
    return enriched


def get_all_readings_with_consumption(floor=None, start_date=None, end_date=None):
    """
    Compute consumption per floor chronologically, then apply optional
    floor and date-range filters. Returned sorted newest-first by default.
    """
    with get_connection() as conn:
        target_floors = [floor] if floor in FLOORS else FLOORS
        all_rows = []
        for f in target_floors:
            all_rows.extend(get_floor_readings_with_consumption(conn, f))

    filtered = []
    for item in all_rows:
        if start_date and item["reading_date"] < start_date:
            continue
        if end_date and item["reading_date"] > end_date:
            continue
        filtered.append(item)

    filtered.sort(key=lambda x: (x["reading_date"], x["floor"]), reverse=True)
    return filtered


def recalculate_and_detect_for_floor(conn, floor):
    """
    Evaluate rule-based anomaly detection across all readings for `floor`.
    - Baseline = mean of the preceding 7 valid daily consumption observations.
    - First cumulative reading has consumption=None and is excluded.
    - Requires >= 7 preceding valid daily observations before evaluating.
    - Flags consumption > 150% of baseline (when baseline > 0).
    - Prevents duplicate alerts for the same (floor, alert_date).
    """
    enriched = get_floor_readings_with_consumption(conn, floor)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    valid_consumptions = []
    valid_dates_in_floor = {item["reading_date"] for item in enriched}

    # Remove alerts whose reading date no longer exists for this floor
    existing_alerts = conn.execute(
        "SELECT id, alert_date, status FROM alerts WHERE floor = ?", (floor,)
    ).fetchall()
    for al in existing_alerts:
        if al["alert_date"] not in valid_dates_in_floor:
            conn.execute("DELETE FROM alerts WHERE id = ?", (al["id"],))

    for item in enriched:
        c = item["consumption"]
        r_date = item["reading_date"]
        if c is None:
            continue

        is_anomalous = False
        baseline = None
        if len(valid_consumptions) >= BASELINE_WINDOW:
            window = valid_consumptions[-BASELINE_WINDOW:]
            baseline = round(sum(window) / float(BASELINE_WINDOW), 2)
            if baseline > 0 and c > ANOMALY_MULTIPLIER * baseline:
                is_anomalous = True

        if is_anomalous:
            threshold = round(baseline * ANOMALY_MULTIPLIER, 2)
            pct = round((c / baseline) * 100.0, 1)
            msg = (
                f"Unusual increase: {c:,.0f} L is {pct}% of the 7-day baseline "
                f"({baseline:,.0f} L/day), exceeding the 150% threshold ({threshold:,.0f} L/day). "
                f"Rule-based anomaly indicator — not proof of a leak; please investigate."
            )
            existing = conn.execute(
                "SELECT id FROM alerts WHERE floor = ? AND alert_date = ?",
                (floor, r_date),
            ).fetchone()
            if existing:
                conn.execute(
                    """
                    UPDATE alerts
                    SET consumption = ?, baseline = ?, message = ?
                    WHERE id = ?
                    """,
                    (c, baseline, msg, existing["id"]),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO alerts
                        (floor, alert_date, consumption, baseline, message, status, created_at)
                    VALUES (?, ?, ?, ?, ?, 'Open', ?)
                    """,
                    (floor, r_date, c, baseline, msg, now_str),
                )
        else:
            # If reading was corrected and no longer triggers an anomaly, remove open alerts
            conn.execute(
                """
                DELETE FROM alerts
                WHERE floor = ? AND alert_date = ? AND status = 'Open'
                """,
                (floor, r_date),
            )

        valid_consumptions.append(c)


def save_meter_reading(floor, reading_date, meter_reading_raw, allow_update=False):
    """
    Validate and save (insert or update) a manual meter reading.
    Returns (success: bool, message: str, alert_triggered: bool).
    """
    if floor not in FLOORS:
        return False, "Please select a valid floor (Floor 1 to Floor 4).", False

    clean_date = parse_valid_date(reading_date)
    if not clean_date:
        return False, "Please enter a valid reading date (YYYY-MM-DD).", False

    clean_reading = parse_non_negative_float(meter_reading_raw)
    if clean_reading is None:
        return False, "Meter reading must be a non-negative number in litres.", False

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with get_connection() as conn:
        existing = conn.execute(
            "SELECT id, meter_reading FROM meter_readings WHERE floor = ? AND reading_date = ?",
            (floor, clean_date),
        ).fetchone()

        if existing and not allow_update:
            return (
                False,
                f"A reading already exists for {floor} on {clean_date} "
                f"({existing['meter_reading']:,.0f} L). Check 'Update existing entry' "
                f"or click Edit in the table to correct it.",
                False,
            )

        # Validate against immediately preceding reading
        prev_row = conn.execute(
            """
            SELECT reading_date, meter_reading FROM meter_readings
            WHERE floor = ? AND reading_date < ?
            ORDER BY reading_date DESC LIMIT 1
            """,
            (floor, clean_date),
        ).fetchone()
        if prev_row and clean_reading < float(prev_row["meter_reading"]):
            return (
                False,
                f"Invalid reading: {clean_reading:,.0f} L on {clean_date} cannot be lower "
                f"than the preceding reading of {prev_row['meter_reading']:,.0f} L "
                f"on {prev_row['reading_date']}.",
                False,
            )

        # Validate against immediately following reading (protects edits & backfills)
        next_row = conn.execute(
            """
            SELECT reading_date, meter_reading FROM meter_readings
            WHERE floor = ? AND reading_date > ?
            ORDER BY reading_date ASC LIMIT 1
            """,
            (floor, clean_date),
        ).fetchone()
        if next_row and clean_reading > float(next_row["meter_reading"]):
            return (
                False,
                f"Invalid reading: {clean_reading:,.0f} L on {clean_date} cannot exceed "
                f"the subsequent reading of {next_row['meter_reading']:,.0f} L "
                f"on {next_row['reading_date']}.",
                False,
            )

        if existing:
            conn.execute(
                "UPDATE meter_readings SET meter_reading = ? WHERE id = ?",
                (clean_reading, existing["id"]),
            )
            action_word = "updated"
        else:
            conn.execute(
                """
                INSERT INTO meter_readings (floor, reading_date, meter_reading, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (floor, clean_date, clean_reading, now_str),
            )
            action_word = "saved"

        recalculate_and_detect_for_floor(conn, floor)
        conn.execute(
            "INSERT OR REPLACE INTO app_meta (key, value) VALUES ('is_demo_dataset', '0')"
        )

        triggered = conn.execute(
            """
            SELECT id FROM alerts
            WHERE floor = ? AND alert_date = ? AND status IN ('Open', 'Under Investigation')
            """,
            (floor, clean_date),
        ).fetchone()

    return (
        True,
        f"Meter reading for {floor} on {clean_date} ({clean_reading:,.0f} L) {action_word} successfully.",
        triggered is not None,
    )


def save_batch_meter_readings(reading_date, floor_readings, allow_update=False):
    """
    Save meter readings for multiple floors on a single date.
    floor_readings: dict mapping floor name -> raw string value (blank entries skipped).
    Returns (saved_msgs: list[str], error_msgs: list[str], alert_msgs: list[str]).
    """
    clean_date = parse_valid_date(reading_date)
    if not clean_date:
        return [], ["Please enter a valid reading date (YYYY-MM-DD)."], []

    entries = [
        (f, str(floor_readings.get(f, "")).strip())
        for f in FLOORS
        if str(floor_readings.get(f, "")).strip() != ""
    ]
    if not entries:
        return [], ["Please enter a cumulative reading for at least one floor."], []

    saved_msgs = []
    error_msgs = []
    alert_msgs = []
    for floor, raw_val in entries:
        ok, msg, triggered = save_meter_reading(
            floor=floor,
            reading_date=clean_date,
            meter_reading_raw=raw_val,
            allow_update=allow_update,
        )
        if ok:
            saved_msgs.append(msg)
            if triggered:
                alert_msgs.append(
                    f"Anomaly indicator triggered for {floor} on {clean_date}: "
                    "consumption exceeded 150% of its 7-day baseline."
                )
        else:
            error_msgs.append(msg)

    return saved_msgs, error_msgs, alert_msgs


def get_baseline_status_by_floor():
    """Return baseline readiness and 7-day average info for each floor."""
    with get_connection() as conn:
        statuses = []
        for f in FLOORS:
            enriched = get_floor_readings_with_consumption(conn, f)
            valid = [r["consumption"] for r in enriched if r["consumption"] is not None]
            valid_count = len(valid)
            ready = valid_count >= BASELINE_WINDOW
            baseline_val = (
                round(sum(valid[-BASELINE_WINDOW:]) / float(BASELINE_WINDOW), 2)
                if ready
                else None
            )
            statuses.append(
                {
                    "floor": f,
                    "readings_count": len(enriched),
                    "valid_days": valid_count,
                    "days_remaining": max(0, BASELINE_WINDOW - valid_count),
                    "baseline_ready": ready,
                    "baseline": baseline_val,
                    "threshold": round(baseline_val * ANOMALY_MULTIPLIER, 2)
                    if baseline_val is not None and baseline_val > 0
                    else None,
                    "latest_reading": enriched[-1]["meter_reading"] if enriched else None,
                    "latest_date": enriched[-1]["reading_date"] if enriched else None,
                }
            )
    return statuses


def delete_meter_reading(reading_id):
    """Delete a meter reading by ID and recalculate floor consumption & alerts."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, floor, reading_date FROM meter_readings WHERE id = ?",
            (reading_id,),
        ).fetchone()
        if not row:
            return False, "Meter reading record not found."

        conn.execute("DELETE FROM meter_readings WHERE id = ?", (reading_id,))
        recalculate_and_detect_for_floor(conn, row["floor"])
        conn.execute(
            "INSERT OR REPLACE INTO app_meta (key, value) VALUES ('is_demo_dataset', '0')"
        )
        return (
            True,
            f"Deleted reading for {row['floor']} on {row['reading_date']} and recalculated floor consumption.",
        )


def import_readings_csv(file_stream, duplicate_policy="reject"):
    """
    Validate an entire CSV upload before committing any rows to SQLite.
    Required columns: floor, reading_date, meter_reading.
    duplicate_policy: 'reject' or 'update'.
    Returns (success: bool, imported_count: int, updated_count: int, errors: list[str]).
    """
    if duplicate_policy not in ("reject", "update"):
        return False, 0, 0, ["Invalid duplicate handling policy."]

    try:
        raw_bytes = file_stream.read()
        if not raw_bytes:
            return False, 0, 0, ["The uploaded CSV file is empty."]
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        return False, 0, 0, ["Unable to decode file as UTF-8 CSV text."]

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return False, 0, 0, ["CSV header row is missing."]

    normalized_headers = [h.strip().lower() if h else "" for h in reader.fieldnames]
    required = {"floor", "reading_date", "meter_reading"}
    if not required.issubset(set(normalized_headers)):
        missing = sorted(required - set(normalized_headers))
        return (
            False,
            0,
            0,
            [f"Missing required CSV column(s): {', '.join(missing)}. Expected: floor, reading_date, meter_reading."],
        )

    # Map original header names to lowercase normalized keys
    header_map = {h: h.strip().lower() for h in reader.fieldnames if h}
    parsed_rows = []
    errors = []
    seen_in_file = set()

    for line_num, raw_row in enumerate(reader, start=2):
        # Skip completely blank lines
        if all((v is None or str(v).strip() == "") for v in raw_row.values()):
            continue

        row = {header_map[k]: (v.strip() if v is not None else "") for k, v in raw_row.items() if k in header_map}
        if None in raw_row and raw_row[None]:
            errors.append(f"Row {line_num}: Unexpected extra columns found.")
            continue

        floor = row.get("floor", "")
        r_date = parse_valid_date(row.get("reading_date", ""))
        reading = parse_non_negative_float(row.get("meter_reading", ""))

        row_has_err = False
        if floor not in FLOORS:
            errors.append(f"Row {line_num}: Invalid floor '{floor}'. Must be one of {', '.join(FLOORS)}.")
            row_has_err = True
        if not r_date:
            errors.append(f"Row {line_num}: Invalid date '{row.get('reading_date', '')}'. Expected YYYY-MM-DD.")
            row_has_err = True
        if reading is None:
            errors.append(
                f"Row {line_num}: Invalid meter reading '{row.get('meter_reading', '')}'. Must be a non-negative number."
            )
            row_has_err = True

        if not row_has_err:
            key = (floor, r_date)
            if key in seen_in_file:
                errors.append(f"Row {line_num}: Duplicate entry for {floor} on {r_date} within the CSV file.")
            else:
                seen_in_file.add(key)
                parsed_rows.append({"line": line_num, "floor": floor, "reading_date": r_date, "meter_reading": reading})

    if not parsed_rows and not errors:
        return False, 0, 0, ["CSV file contains no data rows."]
    if errors:
        return False, 0, 0, errors

    with get_connection() as conn:
        existing_rows = conn.execute(
            "SELECT id, floor, reading_date, meter_reading FROM meter_readings"
        ).fetchall()
        existing_map = {
            (r["floor"], r["reading_date"]): {"id": r["id"], "meter_reading": float(r["meter_reading"])}
            for r in existing_rows
        }

        insert_items = []
        update_items = []
        for item in parsed_rows:
            key = (item["floor"], item["reading_date"])
            if key in existing_map:
                if duplicate_policy == "reject":
                    errors.append(
                        f"Row {item['line']}: Duplicate entry — {item['floor']} already has a reading on {item['reading_date']}."
                    )
                else:
                    update_items.append((item, existing_map[key]["id"]))
            else:
                insert_items.append(item)

        if errors:
            return False, 0, 0, errors

        # Simulate combined timeline per floor to verify chronological monotonicity
        simulated_by_floor = {f: {} for f in FLOORS}
        for (f, d), info in existing_map.items():
            simulated_by_floor[f][d] = info["meter_reading"]
        for item in parsed_rows:
            simulated_by_floor[item["floor"]][item["reading_date"]] = item["meter_reading"]

        for f in FLOORS:
            sorted_dates = sorted(simulated_by_floor[f].keys())
            for i in range(1, len(sorted_dates)):
                prev_d = sorted_dates[i - 1]
                curr_d = sorted_dates[i]
                prev_v = simulated_by_floor[f][prev_d]
                curr_v = simulated_by_floor[f][curr_d]
                if curr_v < prev_v:
                    errors.append(
                        f"Chronological sequence error on {f}: reading on {curr_d} ({curr_v:,.0f} L) "
                        f"cannot be lower than reading on {prev_d} ({prev_v:,.0f} L)."
                    )

        if errors:
            return False, 0, 0, errors

        # Commit all changes atomically
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for item in insert_items:
            conn.execute(
                """
                INSERT INTO meter_readings (floor, reading_date, meter_reading, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (item["floor"], item["reading_date"], item["meter_reading"], now_str),
            )
        for item, row_id in update_items:
            conn.execute(
                "UPDATE meter_readings SET meter_reading = ? WHERE id = ?",
                (item["meter_reading"], row_id),
            )

        affected_floors = {item["floor"] for item in parsed_rows}
        for f in affected_floors:
            recalculate_and_detect_for_floor(conn, f)

        conn.execute(
            "INSERT OR REPLACE INTO app_meta (key, value) VALUES ('is_demo_dataset', '0')"
        )

    return True, len(insert_items), len(update_items), []


def get_alerts(floor=None, status=None, start_date=None, end_date=None):
    """Query alerts with optional floor, status, and date-range filters."""
    query = "SELECT id, floor, alert_date, consumption, baseline, message, status, created_at FROM alerts WHERE 1=1"
    params = []
    if floor in FLOORS:
        query += " AND floor = ?"
        params.append(floor)
    if status in ALERT_STATUSES:
        query += " AND status = ?"
        params.append(status)
    if start_date:
        query += " AND alert_date >= ?"
        params.append(start_date)
    if end_date:
        query += " AND alert_date <= ?"
        params.append(end_date)
    query += " ORDER BY alert_date DESC, id DESC"

    with get_connection() as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def update_alert_status(alert_id, new_status):
    """Update an alert's status in SQLite. Returns (success, message)."""
    if new_status not in ALERT_STATUSES:
        return False, "Invalid alert status selected."
    with get_connection() as conn:
        existing = conn.execute("SELECT id FROM alerts WHERE id = ?", (alert_id,)).fetchone()
        if not existing:
            return False, "Alert not found."
        conn.execute("UPDATE alerts SET status = ? WHERE id = ?", (new_status, alert_id))
    return True, f"Alert #{alert_id} status updated to '{new_status}'."


def get_date_bounds():
    """Return (min_date, max_date) across all stored meter readings, or (None, None)."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT MIN(reading_date) AS min_d, MAX(reading_date) AS max_d FROM meter_readings"
        ).fetchone()
    if not row or not row["min_d"]:
        return None, None
    return row["min_d"], row["max_d"]


def get_dashboard_data(floor_filter="ALL", start_date=None, end_date=None):
    """
    Build all metrics, charts, floor cards, recent alerts, and recent readings
    for the Overview dashboard, honoring floor and date-range filters.
    """
    selected_floors = [floor_filter] if floor_filter in FLOORS else FLOORS
    all_enriched = get_all_readings_with_consumption()
    alerts_all = get_alerts()

    # Global bounds for filter defaults
    min_d, max_d = get_date_bounds()
    eff_start = parse_valid_date(start_date) if start_date else min_d
    eff_end = parse_valid_date(end_date) if end_date else max_d

    # Filter readings by floor and date range
    filtered_readings = [
        r for r in all_enriched
        if r["floor"] in selected_floors
        and (not eff_start or r["reading_date"] >= eff_start)
        and (not eff_end or r["reading_date"] <= eff_end)
    ]

    # Build date axis (sorted ASC) from readings that fall inside the filtered window
    dates_asc = sorted({r["reading_date"] for r in filtered_readings})
    today_iso = date.today().isoformat()

    # Daily consumption lookup: (floor, date) -> consumption (or None)
    daily_map = {(r["floor"], r["reading_date"]): r["consumption"] for r in filtered_readings}

    # Card 1: Today's Total Consumption (or latest available date in filter if today absent)
    valid_consumption_dates = sorted(
        {r["reading_date"] for r in filtered_readings if r["consumption"] is not None}
    )
    if today_iso in valid_consumption_dates:
        today_target_date = today_iso
        today_is_exact = True
    elif valid_consumption_dates:
        today_target_date = valid_consumption_dates[-1]
        today_is_exact = False
    else:
        today_target_date = today_iso
        today_is_exact = True

    today_total = 0.0
    if valid_consumption_dates:
        today_total = round(
            sum(
                daily_map.get((f, today_target_date)) or 0.0
                for f in selected_floors
            ),
            2,
        )

    # Card 2: Weekly Average Consumption (latest 7 available valid dates in selection)
    latest_7_dates = valid_consumption_dates[-7:]
    if latest_7_dates:
        daily_totals_7 = [
            sum((daily_map.get((f, d)) or 0.0) for f in selected_floors)
            for d in latest_7_dates
        ]
        weekly_avg = round(sum(daily_totals_7) / float(len(latest_7_dates)), 2)
    else:
        weekly_avg = 0.0

    # Card 3: Active Alerts (Open or Under Investigation)
    filtered_alerts = [
        a for a in alerts_all
        if a["floor"] in selected_floors
        and (not eff_start or a["alert_date"] >= eff_start)
        and (not eff_end or a["alert_date"] <= eff_end)
    ]
    active_alerts = [a for a in filtered_alerts if a["status"] in ACTIVE_ALERT_STATUSES]

    # Line chart dataset: daily consumption trends per floor
    line_datasets = {}
    for f in FLOORS:
        if f in selected_floors:
            line_datasets[f] = [daily_map.get((f, d)) for d in dates_asc]

    # Bar chart dataset & Floor-wise consumption summary (for selected range)
    floor_summary = []
    for f in FLOORS:
        f_rows = [r for r in filtered_readings if r["floor"] == f]
        f_valid = [r["consumption"] for r in f_rows if r["consumption"] is not None]
        total_c = round(sum(f_valid), 2)
        avg_c = round(total_c / len(f_valid), 2) if f_valid else 0.0
        max_c = round(max(f_valid), 2) if f_valid else 0.0
        floor_summary.append(
            {
                "floor": f,
                "total_consumption": total_c,
                "avg_daily": avg_c,
                "peak_daily": max_c,
                "valid_days": len(f_valid),
                "included": f in selected_floors,
            }
        )

    # Four-Floor Monitoring Cards (always reflect stored data for each floor, plus active alerts)
    floor_cards = []
    for f in FLOORS:
        f_all = [r for r in all_enriched if r["floor"] == f]
        # f_all is newest-first; reverse for chronological
        f_chrono = list(reversed(f_all))
        latest_row = f_chrono[-1] if f_chrono else None
        f_valid_rows = [r for r in f_chrono if r["consumption"] is not None]
        latest_valid = f_valid_rows[-1] if f_valid_rows else None
        last_7_valid = f_valid_rows[-BASELINE_WINDOW:]
        weekly_sum = round(sum(r["consumption"] for r in last_7_valid), 2)
        valid_days_count = len(f_valid_rows)
        baseline_ready = valid_days_count >= BASELINE_WINDOW
        current_baseline = (
            round(sum(r["consumption"] for r in last_7_valid) / float(BASELINE_WINDOW), 2)
            if baseline_ready
            else None
        )
        alert_threshold = (
            round(current_baseline * ANOMALY_MULTIPLIER, 2)
            if current_baseline is not None and current_baseline > 0
            else None
        )
        f_active_alerts = sum(
            1 for a in alerts_all if a["floor"] == f and a["status"] in ACTIVE_ALERT_STATUSES
        )
        # Mini chart history (up to filtered dates)
        hist_points = [r for r in f_chrono if (not eff_start or r["reading_date"] >= eff_start) and (not eff_end or r["reading_date"] <= eff_end)]
        floor_cards.append(
            {
                "floor": f,
                "latest_reading": latest_row["meter_reading"] if latest_row else None,
                "latest_date": latest_row["reading_date"] if latest_row else None,
                "recent_consumption": latest_valid["consumption"] if latest_valid else None,
                "recent_consumption_date": latest_valid["reading_date"] if latest_valid else None,
                "weekly_consumption": weekly_sum,
                "active_alerts": f_active_alerts,
                "readings_count": len(f_chrono),
                "valid_consumption_days": valid_days_count,
                "baseline_window": BASELINE_WINDOW,
                "days_remaining": max(0, BASELINE_WINDOW - valid_days_count),
                "baseline_ready": baseline_ready,
                "current_baseline": current_baseline,
                "alert_threshold": alert_threshold,
                "chart_labels": [p["reading_date"] for p in hist_points],
                "chart_values": [p["consumption"] for p in hist_points],
                "selected": f in selected_floors,
            }
        )

    return {
        "cards": {
            "today_total": today_total,
            "today_target_date": today_target_date,
            "today_is_exact": today_is_exact,
            "weekly_avg": weekly_avg,
            "weekly_days_count": len(latest_7_dates),
            "active_alerts_count": len(active_alerts),
            "total_floors": len(FLOORS),
            "selected_floors_count": len(selected_floors),
        },
        "filters": {
            "floor": floor_filter,
            "start_date": eff_start or "",
            "end_date": eff_end or "",
            "min_date": min_d or "",
            "max_date": max_d or "",
        },
        "charts": {
            "dates": dates_asc,
            "line_datasets": line_datasets,
            "bar_labels": [s["floor"] for s in floor_summary if s["included"]],
            "bar_values": [s["total_consumption"] for s in floor_summary if s["included"]],
        },
        "floor_summary": floor_summary,
        "floor_cards": floor_cards,
        "recent_alerts": filtered_alerts[:6],
        "recent_readings": filtered_readings[:10],
        "has_data": len(all_enriched) > 0,
        "any_baseline_ready": any(fc["baseline_ready"] for fc in floor_cards),
        "all_baselines_ready": all(fc["baseline_ready"] for fc in floor_cards),
    }


def get_analytics_data(floor_filter="ALL", start_date=None, end_date=None):
    """
    Compute deep consumption analytics: daily trends, weekly summaries,
    floor comparisons, highest-consuming floor, average daily consumption,
    and period-over-period change vs. previous comparable period.
    """
    selected_floors = [floor_filter] if floor_filter in FLOORS else FLOORS
    all_enriched = get_all_readings_with_consumption()
    min_d, max_d = get_date_bounds()

    eff_start = parse_valid_date(start_date) if start_date else min_d
    eff_end = parse_valid_date(end_date) if end_date else max_d

    filtered = [
        r for r in all_enriched
        if r["floor"] in selected_floors
        and r["consumption"] is not None
        and (not eff_start or r["reading_date"] >= eff_start)
        and (not eff_end or r["reading_date"] <= eff_end)
    ]

    dates_asc = sorted({r["reading_date"] for r in filtered})
    daily_map = {(r["floor"], r["reading_date"]): r["consumption"] for r in filtered}

    # Daily totals across selected floors
    daily_totals = [
        round(sum(daily_map.get((f, d), 0.0) for f in selected_floors), 2)
        for d in dates_asc
    ]
    period_total = round(sum(daily_totals), 2)
    avg_daily_hostel = round(period_total / len(dates_asc), 2) if dates_asc else 0.0

    # Floor totals in selected period
    floor_totals = []
    for f in selected_floors:
        vals = [r["consumption"] for r in filtered if r["floor"] == f]
        f_tot = round(sum(vals), 2)
        f_avg = round(f_tot / len(vals), 2) if vals else 0.0
        floor_totals.append(
            {
                "floor": f,
                "total": f_tot,
                "avg_daily": f_avg,
                "days": len(vals),
                "share_pct": round((f_tot / period_total) * 100, 1) if period_total > 0 else 0.0,
            }
        )

    highest_floor = max(floor_totals, key=lambda x: x["total"]) if floor_totals and period_total > 0 else None

    # Period-over-period comparison with previous comparable date window
    prev_period_total = None
    change_pct = None
    change_abs = None
    prev_range_label = None
    if eff_start and eff_end:
        d_start = datetime.strptime(eff_start, "%Y-%m-%d").date()
        d_end = datetime.strptime(eff_end, "%Y-%m-%d").date()
        span_days = (d_end - d_start).days + 1
        if span_days > 0:
            prev_end = d_start - timedelta(days=1)
            prev_start = prev_end - timedelta(days=span_days - 1)
            prev_s_iso = prev_start.isoformat()
            prev_e_iso = prev_end.isoformat()
            prev_rows = [
                r for r in all_enriched
                if r["floor"] in selected_floors
                and r["consumption"] is not None
                and prev_s_iso <= r["reading_date"] <= prev_e_iso
            ]
            if prev_rows:
                prev_period_total = round(sum(r["consumption"] for r in prev_rows), 2)
                change_abs = round(period_total - prev_period_total, 2)
                if prev_period_total > 0:
                    change_pct = round((change_abs / prev_period_total) * 100, 1)
                prev_range_label = f"{prev_s_iso} to {prev_e_iso}"

    # Weekly summaries (ISO week buckets Monday..Sunday)
    weekly_buckets = {}
    for d_str in dates_asc:
        dt = datetime.strptime(d_str, "%Y-%m-%d").date()
        iso_year, iso_week, _ = dt.isocalendar()
        week_key = f"{iso_year}-W{iso_week:02d}"
        if week_key not in weekly_buckets:
            week_start = dt - timedelta(days=dt.weekday())
            week_end = week_start + timedelta(days=6)
            weekly_buckets[week_key] = {
                "week": week_key,
                "range": f"{week_start.isoformat()} to {week_end.isoformat()}",
                "total": 0.0,
                "days": 0,
                "by_floor": {f: 0.0 for f in FLOORS},
            }
        day_sum = 0.0
        for f in selected_floors:
            val = daily_map.get((f, d_str), 0.0)
            weekly_buckets[week_key]["by_floor"][f] += val
            day_sum += val
        weekly_buckets[week_key]["total"] = round(weekly_buckets[week_key]["total"] + day_sum, 2)
        weekly_buckets[week_key]["days"] += 1

    weekly_summaries = []
    for wk in sorted(weekly_buckets.keys()):
        b = weekly_buckets[wk]
        b["avg_daily"] = round(b["total"] / b["days"], 2) if b["days"] else 0.0
        for f in FLOORS:
            b["by_floor"][f] = round(b["by_floor"][f], 2)
        weekly_summaries.append(b)

    line_datasets = {
        f: [daily_map.get((f, d)) for d in dates_asc]
        for f in selected_floors
    }

    return {
        "filters": {
            "floor": floor_filter,
            "start_date": eff_start or "",
            "end_date": eff_end or "",
            "min_date": min_d or "",
            "max_date": max_d or "",
        },
        "summary": {
            "period_total": period_total,
            "avg_daily_hostel": avg_daily_hostel,
            "highest_floor": highest_floor,
            "days_count": len(dates_asc),
            "prev_period_total": prev_period_total,
            "change_pct": change_pct,
            "change_abs": change_abs,
            "prev_range_label": prev_range_label,
        },
        "dates": dates_asc,
        "daily_totals": daily_totals,
        "line_datasets": line_datasets,
        "floor_totals": floor_totals,
        "weekly_summaries": weekly_summaries,
        "has_data": len(all_enriched) > 0,
    }


def get_reports_data(start_date=None, end_date=None):
    """Build floor-wise summary, daily consumption report, alert history, and alert status summary."""
    min_d, max_d = get_date_bounds()
    eff_start = parse_valid_date(start_date) if start_date else min_d
    eff_end = parse_valid_date(end_date) if end_date else max_d

    readings = get_all_readings_with_consumption(start_date=eff_start, end_date=eff_end)
    alerts = get_alerts(start_date=eff_start, end_date=eff_end)

    # Floor-wise summary
    floor_summaries = []
    for f in FLOORS:
        f_rows = [r for r in readings if r["floor"] == f]
        f_valid = [r["consumption"] for r in f_rows if r["consumption"] is not None]
        f_chrono = sorted(f_rows, key=lambda x: x["reading_date"])
        floor_summaries.append(
            {
                "floor": f,
                "readings_count": len(f_rows),
                "valid_days": len(f_valid),
                "first_reading": f_chrono[0]["meter_reading"] if f_chrono else None,
                "latest_reading": f_chrono[-1]["meter_reading"] if f_chrono else None,
                "total_consumption": round(sum(f_valid), 2),
                "avg_daily": round(sum(f_valid) / len(f_valid), 2) if f_valid else 0.0,
                "max_daily": round(max(f_valid), 2) if f_valid else 0.0,
            }
        )

    # Daily consumption report (pivot by date newest-first)
    all_dates_desc = sorted({r["reading_date"] for r in readings}, reverse=True)
    lookup = {(r["floor"], r["reading_date"]): r["consumption"] for r in readings}
    daily_report = []
    for d in all_dates_desc:
        row_vals = {f: lookup.get((f, d)) for f in FLOORS}
        numeric_vals = [v for v in row_vals.values() if v is not None]
        daily_report.append(
            {
                "date": d,
                "floors": row_vals,
                "total": round(sum(numeric_vals), 2) if numeric_vals else None,
            }
        )

    # Alert status summary
    status_counts = {st: 0 for st in ALERT_STATUSES}
    for a in alerts:
        status_counts[a["status"]] = status_counts.get(a["status"], 0) + 1

    return {
        "filters": {
            "start_date": eff_start or "",
            "end_date": eff_end or "",
            "min_date": min_d or "",
            "max_date": max_d or "",
        },
        "floor_summaries": floor_summaries,
        "daily_report": daily_report,
        "alerts": alerts,
        "status_counts": status_counts,
        "total_alerts": len(alerts),
        "total_readings": len(readings),
        "grand_total_consumption": round(sum(s["total_consumption"] for s in floor_summaries), 2),
    }


def generate_csv_export(report_type, start_date=None, end_date=None):
    """
    Generate CSV string and filename for one of:
    'readings', 'consumption', 'floor_summary', 'alerts'.
    """
    eff_start = parse_valid_date(start_date) if start_date else None
    eff_end = parse_valid_date(end_date) if end_date else None

    output = io.StringIO()
    writer = csv.writer(output)

    if report_type == "readings":
        rows = get_all_readings_with_consumption(start_date=eff_start, end_date=eff_end)
        rows.sort(key=lambda x: (x["reading_date"], x["floor"]))
        writer.writerow(["id", "floor", "reading_date", "meter_reading_litres", "created_at"])
        for r in rows:
            writer.writerow([r["id"], r["floor"], r["reading_date"], r["meter_reading"], r["created_at"]])
        filename = "aquasave_meter_readings.csv"

    elif report_type == "consumption":
        rows = get_all_readings_with_consumption(start_date=eff_start, end_date=eff_end)
        rows.sort(key=lambda x: (x["reading_date"], x["floor"]))
        writer.writerow([
            "floor",
            "reading_date",
            "previous_reading_litres",
            "current_reading_litres",
            "calculated_consumption_litres",
        ])
        for r in rows:
            writer.writerow([
                r["floor"],
                r["reading_date"],
                r["previous_reading"] if r["previous_reading"] is not None else "",
                r["meter_reading"],
                r["consumption"] if r["consumption"] is not None else "",
            ])
        filename = "aquasave_calculated_consumption.csv"

    elif report_type == "floor_summary":
        report = get_reports_data(start_date=eff_start, end_date=eff_end)
        writer.writerow([
            "floor",
            "readings_count",
            "valid_consumption_days",
            "first_reading_litres",
            "latest_reading_litres",
            "total_consumption_litres",
            "average_daily_litres",
            "peak_daily_litres",
        ])
        for s in report["floor_summaries"]:
            writer.writerow([
                s["floor"],
                s["readings_count"],
                s["valid_days"],
                s["first_reading"] if s["first_reading"] is not None else "",
                s["latest_reading"] if s["latest_reading"] is not None else "",
                s["total_consumption"],
                s["avg_daily"],
                s["max_daily"],
            ])
        filename = "aquasave_floor_summary.csv"

    elif report_type == "alerts":
        alerts = get_alerts(start_date=eff_start, end_date=eff_end)
        writer.writerow([
            "alert_id",
            "floor",
            "alert_date",
            "actual_consumption_litres",
            "historical_baseline_litres_per_day",
            "status",
            "reason",
            "created_at",
        ])
        for a in alerts:
            writer.writerow([
                a["id"],
                a["floor"],
                a["alert_date"],
                a["consumption"],
                a["baseline"],
                a["status"],
                a["message"],
                a["created_at"],
            ])
        filename = "aquasave_alert_history.csv"

    else:
        return None, None

    return output.getvalue(), filename


def generate_dynamic_sample_csv():
    """
    Generate a ready-to-test sample CSV using dates immediately following
    the latest reading currently stored in SQLite (or default dates if empty).
    """
    _, max_d = get_date_bounds()
    if max_d:
        base_date = datetime.strptime(max_d, "%Y-%m-%d").date()
    else:
        base_date = date.today() - timedelta(days=2)

    with get_connection() as conn:
        latest_by_floor = {}
        for f in FLOORS:
            row = conn.execute(
                "SELECT meter_reading FROM meter_readings WHERE floor = ? ORDER BY reading_date DESC LIMIT 1",
                (f,),
            ).fetchone()
            latest_by_floor[f] = float(row["meter_reading"]) if row else 10000.0

    increments_day1 = {"Floor 1": 855, "Floor 2": 720, "Floor 3": 1125, "Floor 4": 625}
    increments_day2 = {"Floor 1": 840, "Floor 2": 735, "Floor 3": 1100, "Floor 4": 615}

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["floor", "reading_date", "meter_reading"])

    d1 = (base_date + timedelta(days=1)).isoformat()
    d2 = (base_date + timedelta(days=2)).isoformat()

    for f in FLOORS:
        v1 = round(latest_by_floor[f] + increments_day1[f], 2)
        writer.writerow([f, d1, int(v1) if v1.is_integer() else v1])
    for f in FLOORS:
        v2 = round(latest_by_floor[f] + increments_day1[f] + increments_day2[f], 2)
        writer.writerow([f, d2, int(v2) if v2.is_integer() else v2])

    return output.getvalue()
