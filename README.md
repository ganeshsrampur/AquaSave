# AquaSave – Smart Hostel Water Consumption Monitoring and Anomaly Detection Dashboard

AquaSave is a beginner-friendly, full-stack college prototype built with **Python Flask**, **SQLite**, **HTML5/CSS3/JavaScript**, and **Chart.js** to monitor daily water usage across a four-floor hostel, detect unusual consumption spikes, manage investigation alerts, and export reports.

> **Prototype Note:** AquaSave starts with a completely empty SQLite database (`aquasave.db`) so you can enter your own floor-wise meter readings from Day 1, build each floor's 7-day baseline, and continue manually or via CSV uploads. The prototype is not connected to physical water meters or IoT hardware.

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

1. **Initial Setup & Overview Dashboard (`/`):**
   - On first launch, the dashboard starts **empty** and displays an **Initial Floor-Wise Meter Reading Entry** form right on the Overview screen.
   - Enter cumulative readings for Floors 1–4 for a date (or upload a CSV file), and track each floor's **7-Day Baseline** progress bar directly on its monitoring card.
   - Once a floor has 7 valid daily consumption readings (initial reading + 7 subsequent daily readings), its 7-day baseline is established and all subsequent manual readings or CSV uploads are automatically analyzed for anomalies.
2. **Enter or Edit Meter Readings (`/readings`):**
   - Use **Quick Floor-Wise Entry** to log all 4 floors for a single date, or **Log Meter Reading** to add a single floor entry.
   - To correct an existing entry, click **Edit** on its row (or check *Allow correction/update*), modify the value, and click **Update Reading**.
   - Daily consumption is automatically computed as `Current Reading - Preceding Reading`. The first reading for a floor displays `Unavailable (First reading)`.
3. **Upload CSV Files (`/upload`):**
   - Available at any time — both before and after your 7-day baseline is established.
   - Click **Download Sample CSV** on the Import CSV page to get a CSV pre-aligned with your latest stored readings (or use `sample_readings.csv`).
   - Required columns: `floor,reading_date,meter_reading`.
   - Choose whether duplicate `(floor, reading_date)` entries should be rejected or updated. The entire CSV is validated before any rows are written to SQLite.
4. **Manage Alerts (`/alerts`):**
   - Review rule-based anomalies where daily usage exceeds **150% of the preceding 7-day baseline**.
   - Change any alert's status (`Open`, `Under Investigation`, `Resolved`, `False Alarm`) using the dropdown; changes save to SQLite immediately.
5. **Download Reports (`/reports`):**
   - Filter by date range and click any of the 4 CSV download buttons (*All Meter Readings*, *Calculated Consumption*, *Floor-Wise Summary*, *Alert History*).
6. **Optional Demo Data & Reset:**
   - Use **Load Optional Demo Data** in the sidebar if you ever want to test with sample data, or **Clear All Data** to return to a clean empty database.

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
