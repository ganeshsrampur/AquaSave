# AquaSave – Smart Hostel Water Consumption Monitoring and Anomaly Detection Dashboard

AquaSave is a beginner-friendly, full-stack college prototype built with **Python Flask**, **SQLite**, **HTML5/CSS3/JavaScript**, and **Chart.js** to monitor daily water usage across a four-floor hostel, detect unusual consumption spikes, manage investigation alerts, and export reports.

> **Prototype Note:** Initial readings are simulated demo data (21 days across Floors 1–4) stored locally in `aquasave.db`. The prototype is not connected to physical water meters or IoT hardware.

---

## Project Structure

```text
aquasave_dashboard/
├── app.py                  # Flask routes, JSON APIs, CSV download handlers
├── database.py             # SQLite schema, demo seeding, validation, anomaly detection
├── requirements.txt        # Python package dependencies (Flask)
├── run_windows.bat         # One-click Windows installer & launcher
├── sample_readings.csv     # Sample CSV file for testing bulk imports
├── aquasave.db             # SQLite database (auto-created on first run)
├── templates/
│   ├── base.html           # Shared sidebar navigation, header, modal
│   ├── dashboard.html      # Overview KPIs, 4-floor monitoring, charts, recent tables
│   ├── readings.html       # Manual meter reading entry, edit, and deletion
│   ├── analytics.html      # Deep trends, weekly summaries, period comparisons
│   ├── alerts.html         # Anomaly alerts list and status persistence
│   ├── upload.html         # Transactional CSV import with error reporting
│   ├── reports.html        # Report tables and CSV download buttons
│   └── about.html          # Project title, objective, scope, and limitations
└── static/
    ├── css/style.css       # Responsive light-theme styles
    ├── js/dashboard.js     # Chart.js rendering, live filters, AJAX alert updates
    └── img/logo.svg        # AquaSave water-drop logo
```

---

## Step-by-Step Windows Setup (Beginner Friendly)

### Option A: One-Click Batch File (Recommended)
1. Extract or open the `aquasave_dashboard` folder.
2. Make sure **Python 3.10+** is installed from [python.org](https://www.python.org/downloads/) with **"Add Python to PATH"** checked.
3. Double-click **`run_windows.bat`**.
4. The script automatically creates a `.venv` virtual environment, installs Flask, launches the server, and opens `http://127.0.0.1:5000` in your browser.

### Option B: Manual PowerShell / Command Prompt Setup
1. Open PowerShell or Command Prompt inside the `aquasave_dashboard` folder.
2. Create and activate a virtual environment:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
3. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
4. Start the Flask application:
   ```powershell
   python app.py
   ```
5. Open a web browser and go to:
   **`http://127.0.0.1:5000`**

---

## How to Use Every Feature

1. **Overview Dashboard (`/`):**
   - View Today's Total Consumption (litres), Weekly Average Consumption (litres/day), Active Alerts, and Total Floors.
   - Use the **Floor Selection** and **Start/End Date** filters to dynamically update cards, charts, and tables.
   - Inspect individual floor cards in the **Four-Floor Monitoring** section or click **Select Floor X** to focus on one floor.
2. **Enter or Edit Meter Readings (`/readings`):**
   - Choose a floor (`Floor 1`–`Floor 4`), pick a reading date, enter the cumulative meter value in litres, and click **Save Reading**.
   - To correct an existing entry, click **Edit** on its row (or check *Allow correction/update*), modify the value, and click **Update Reading**.
   - Daily consumption is automatically computed as `Current Reading - Preceding Reading`. The first reading for a floor displays `Unavailable (First reading)`.
3. **Upload CSV Files (`/upload`):**
   - Click **Download Sample CSV** on the Import CSV page (or use `sample_readings.csv`) to test bulk importing.
   - Required columns: `floor,reading_date,meter_reading`.
   - Choose whether duplicate `(floor, reading_date)` entries should be rejected or updated.
   - The entire CSV is validated before any rows are written to SQLite.
4. **Manage Alerts (`/alerts`):**
   - Review rule-based anomalies where daily usage exceeds **150% of the preceding 7-day baseline**.
   - Change any alert's status (`Open`, `Under Investigation`, `Resolved`, `False Alarm`) using the dropdown; changes save to SQLite immediately.
5. **Download Reports (`/reports`):**
   - Filter by date range and click any of the 4 CSV download buttons (*All Meter Readings*, *Calculated Consumption*, *Floor-Wise Summary*, *Alert History*).
6. **Restore Demo Data:**
   - Click **Restore Demo Data** in the bottom-left sidebar and confirm the warning prompt to reset `aquasave.db` back to the original 21-day simulated dataset.

---

## Security & Deployment Notes

- All SQLite queries use parameterized placeholders (`?`) to prevent SQL injection.
- Uploaded CSV files are parsed safely as text and never executed as code.
- **Important:** Flask debug mode is disabled by default (`debug=False` in `app.py`). Never enable `debug=True` if deploying on a public network.

---

## Troubleshooting

| Issue | Likely Cause & Solution |
| --- | --- |
| `'python' is not recognized` | Reinstall Python and check **"Add Python to PATH"** on the first installer screen, then reopen Command Prompt. |
| `Activate.ps1 cannot be loaded because running scripts is disabled` | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` in PowerShell, or simply double-click `run_windows.bat`. |
| `Address already in use (Port 5000)` | Another program or previous AquaSave window is using port 5000. Close the older terminal window and restart `app.py`. |
| Charts do not appear | Ensure your computer has internet access to load Chart.js from jsDelivr CDN, and refresh the page with `Ctrl + F5`. |
| CSV upload rejected | Verify headers are `floor,reading_date,meter_reading`, dates are `YYYY-MM-DD`, readings are non-negative, and values do not decrease below earlier dates. |

---

## Testing Checklist

- [ ] Overview page loads with 4 KPI cards, line chart, bar chart, 4 floor monitoring cards, recent alerts, and recent readings.
- [ ] Floor and date-range filters dynamically update Overview and Consumption Analytics charts and metrics.
- [ ] Manual reading rejects negative values, missing fields, duplicate entries (unless correction mode enabled), and readings lower than earlier entries.
- [ ] Editing an existing reading validates against both preceding and subsequent readings and updates calculated consumption.
- [ ] First reading for a floor displays `Unavailable (First reading)` instead of treating the cumulative value as daily usage.
- [ ] Anomaly alert triggers only after 7 preceding valid daily consumptions and only when usage > 150% of baseline.
- [ ] Changing an alert status to `Resolved` or `False Alarm` persists across page refreshes and server restarts, and reduces the Active Alerts count.
- [ ] CSV upload rejects malformed files atomically (leaving zero partial records) and imports valid CSV files cleanly.
- [ ] All 4 CSV report downloads produce valid CSV files with headers and numeric values.
- [ ] Restarting Flask preserves all saved readings and alert statuses.
