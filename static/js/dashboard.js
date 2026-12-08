/**
 * AquaSave Dashboard Interactive Client Script
 * Handles Chart.js visualizations, dynamic filtering, manual reading edits,
 * immediate alert status persistence, and responsive sidebar controls.
 */

const FLOOR_COLORS = {
    "Floor 1": { border: "#0284c7", bg: "rgba(2, 132, 199, 0.14)" },
    "Floor 2": { border: "#0d9488", bg: "rgba(13, 148, 136, 0.14)" },
    "Floor 3": { border: "#16a34a", bg: "rgba(22, 163, 74, 0.14)" },
    "Floor 4": { border: "#6366f1", bg: "rgba(99, 102, 241, 0.14)" }
};

let overviewLineChart = null;
let overviewBarChart = null;
const miniCharts = {};
let analyticsLineChart = null;
let analyticsFloorBarChart = null;
let analyticsWeeklyChart = null;

function formatNum(val, decimals = 0) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return "—";
    return Number(val).toLocaleString("en-US", {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals
    });
}

function escapeHtml(str) {
    return String(str ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
}

function getStatusBadgeClass(status) {
    if (status === "Open") return "badge-open";
    if (status === "Under Investigation") return "badge-investigating";
    if (status === "Resolved") return "badge-resolved";
    return "badge-false";
}

function showToast(message) {
    const el = document.getElementById("toastNotice");
    if (!el) return;
    el.textContent = message;
    el.classList.add("show");
    clearTimeout(window._toastTimer);
    window._toastTimer = setTimeout(() => {
        el.classList.remove("show");
    }, 3200);
}

/* ---------- Sidebar & Modal Controls ---------- */
function toggleSidebar(open) {
    const sidebar = document.getElementById("appSidebar");
    const overlay = document.getElementById("sidebarOverlay");
    if (!sidebar || !overlay) return;
    sidebar.classList.toggle("open", open);
    overlay.classList.toggle("open", open);
}

function openRestoreModal() {
    const modal = document.getElementById("restoreModal");
    if (modal) modal.classList.add("open");
}

function closeRestoreModal() {
    const modal = document.getElementById("restoreModal");
    if (modal) modal.classList.remove("open");
}

/* ---------- Overview Dashboard Charts & Dynamic Filtering ---------- */
function renderOverviewCharts(data) {
    if (typeof Chart === "undefined") return;

    const lineCanvas = document.getElementById("overviewLineChart");
    const barCanvas = document.getElementById("overviewBarChart");

    if (lineCanvas) {
        const datasets = Object.entries(data.charts.line_datasets || {}).map(([floor, values]) => ({
            label: floor,
            data: values,
            borderColor: (FLOOR_COLORS[floor] || {}).border || "#0284c7",
            backgroundColor: (FLOOR_COLORS[floor] || {}).bg || "rgba(2,132,199,0.12)",
            borderWidth: 2.2,
            pointRadius: 3,
            pointHoverRadius: 5,
            tension: 0.25,
            spanGaps: true
        }));

        if (overviewLineChart) overviewLineChart.destroy();
        overviewLineChart = new Chart(lineCanvas, {
            type: "line",
            data: { labels: data.charts.dates || [], datasets },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                interaction: { mode: "index", intersect: false },
                plugins: {
                    legend: { position: "top", labels: { usePointStyle: true, boxWidth: 8 } },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => `${ctx.dataset.label}: ${ctx.parsed.y !== null ? formatNum(ctx.parsed.y) + " L" : "Unavailable"}`
                        }
                    }
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        title: { display: true, text: "Consumption (litres)" },
                        grid: { color: "#f1f5f9" }
                    },
                    x: { grid: { display: false } }
                }
            }
        });
    }

    if (barCanvas) {
        const labels = data.charts.bar_labels || [];
        const values = data.charts.bar_values || [];
        const colors = labels.map((f) => (FLOOR_COLORS[f] || {}).border || "#0284c7");

        if (overviewBarChart) overviewBarChart.destroy();
        overviewBarChart = new Chart(barCanvas, {
            type: "bar",
            data: {
                labels,
                datasets: [{
                    label: "Total Consumption (litres)",
                    data: values,
                    backgroundColor: colors,
                    borderRadius: 6,
                    maxBarThickness: 54
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => `${formatNum(ctx.parsed.y)} litres`
                        }
                    }
                },
                scales: {
                    y: {
                        beginAtZero: true,
                        title: { display: true, text: "Total Litres" },
                        grid: { color: "#f1f5f9" }
                    },
                    x: { grid: { display: false } }
                }
            }
        });
    }

    // Mini floor charts
    (data.floor_cards || []).forEach((fc, idx) => {
        const canvasId = `miniChart_${idx + 1}`;
        const el = document.getElementById(canvasId);
        if (!el) return;
        const color = (FLOOR_COLORS[fc.floor] || {}).border || "#0284c7";
        const bg = (FLOOR_COLORS[fc.floor] || {}).bg || "rgba(2,132,199,0.12)";
        if (miniCharts[canvasId]) miniCharts[canvasId].destroy();
        miniCharts[canvasId] = new Chart(el, {
            type: "line",
            data: {
                labels: fc.chart_labels || [],
                datasets: [{
                    data: fc.chart_values || [],
                    borderColor: color,
                    backgroundColor: bg,
                    borderWidth: 2,
                    pointRadius: 0,
                    fill: true,
                    tension: 0.3,
                    spanGaps: true
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => `${ctx.parsed.y !== null ? formatNum(ctx.parsed.y) + " L" : "Baseline"}`
                        }
                    }
                },
                scales: {
                    x: { display: false },
                    y: { display: false, beginAtZero: true }
                }
            }
        });
    });
}

function updateOverviewDom(data) {
    const c = data.cards;
    const todayEl = document.getElementById("kpiTodayTotal");
    const todayFoot = document.getElementById("kpiTodayFoot");
    const weeklyEl = document.getElementById("kpiWeeklyAvg");
    const weeklyFoot = document.getElementById("kpiWeeklyFoot");
    const alertsEl = document.getElementById("kpiActiveAlerts");
    const alertsIcon = document.getElementById("kpiAlertsIcon");
    const floorScope = document.getElementById("kpiFloorScope");

    if (todayEl) todayEl.textContent = formatNum(c.today_total);
    if (todayFoot) {
        todayFoot.textContent = c.today_is_exact
            ? `Recorded for ${c.today_target_date}`
            : `Latest available date: ${c.today_target_date}`;
    }
    if (weeklyEl) weeklyEl.textContent = formatNum(c.weekly_avg, 1);
    if (weeklyFoot) weeklyFoot.textContent = `Across latest ${c.weekly_days_count} available day(s)`;
    if (alertsEl) alertsEl.textContent = c.active_alerts_count;
    if (alertsIcon) {
        alertsIcon.className = `kpi-icon ${c.active_alerts_count > 0 ? "red" : "green"}`;
    }
    if (floorScope) floorScope.textContent = `Showing ${c.selected_floors_count} of ${c.total_floors} floors`;

    // Highlight floor cards
    const activeFloor = data.filters.floor;
    document.querySelectorAll("#floorCardsContainer .floor-card").forEach((card) => {
        const f = card.getAttribute("data-floor");
        card.classList.toggle("selected", activeFloor === f);
        card.classList.toggle("dimmed", activeFloor !== "ALL" && activeFloor !== f);
    });

    // Floor summary table
    const summaryBody = document.getElementById("floorSummaryBody");
    if (summaryBody) {
        const included = (data.floor_summary || []).filter((r) => r.included);
        summaryBody.innerHTML = included.map((row) => `
            <tr>
                <td><strong>${escapeHtml(row.floor)}</strong></td>
                <td class="num">${formatNum(row.total_consumption)}</td>
                <td class="num">${formatNum(row.avg_daily, 1)}</td>
                <td class="num">${formatNum(row.peak_daily)}</td>
            </tr>
        `).join("");
    }

    // Recent alerts table
    const alertsBody = document.getElementById("recentAlertsBody");
    if (alertsBody) {
        if (!data.recent_alerts || data.recent_alerts.length === 0) {
            alertsBody.innerHTML = `<tr><td colspan="5" style="text-align:center; color:var(--text-muted); padding:20px;">No alerts recorded for the selected filters.</td></tr>`;
        } else {
            alertsBody.innerHTML = data.recent_alerts.map((a) => `
                <tr>
                    <td class="num">#${a.id}</td>
                    <td><strong>${escapeHtml(a.floor)}</strong></td>
                    <td class="num">${escapeHtml(a.alert_date)}</td>
                    <td class="num">${formatNum(a.consumption)} L / ${formatNum(a.baseline)} L</td>
                    <td><span class="badge ${getStatusBadgeClass(a.status)}">${escapeHtml(a.status)}</span></td>
                </tr>
            `).join("");
        }
    }

    // Recent readings table
    const readingsBody = document.getElementById("recentReadingsBody");
    if (readingsBody) {
        if (!data.recent_readings || data.recent_readings.length === 0) {
            readingsBody.innerHTML = `<tr><td colspan="4" style="text-align:center; color:var(--text-muted); padding:20px;">No meter readings available.</td></tr>`;
        } else {
            readingsBody.innerHTML = data.recent_readings.map((r) => `
                <tr>
                    <td class="num">${escapeHtml(r.reading_date)}</td>
                    <td><strong>${escapeHtml(r.floor)}</strong></td>
                    <td class="num">${formatNum(r.meter_reading)}</td>
                    <td class="num">${r.consumption !== null ? `${formatNum(r.consumption)} L` : `<span class="badge badge-muted">Unavailable (First reading)</span>`}</td>
                </tr>
            `).join("");
        }
    }

    renderOverviewCharts(data);
}

async function fetchOverviewData(floor, startDate, endDate) {
    const params = new URLSearchParams();
    if (floor) params.set("floor", floor);
    if (startDate) params.set("start_date", startDate);
    if (endDate) params.set("end_date", endDate);

    const res = await fetch(`/api/dashboard?${params.toString()}`);
    if (!res.ok) return;
    const data = await res.json();
    updateOverviewDom(data);
}

function selectFloorFilter(floorName) {
    const select = document.getElementById("filterFloor");
    const startInput = document.getElementById("filterStartDate");
    const endInput = document.getElementById("filterEndDate");
    if (!select) return;
    select.value = floorName;
    fetchOverviewData(floorName, startInput ? startInput.value : "", endInput ? endInput.value : "");
}

/* ---------- Consumption Analytics Charts & Dynamic Filtering ---------- */
function renderAnalyticsCharts(data) {
    if (typeof Chart === "undefined") return;

    const lineEl = document.getElementById("analyticsLineChart");
    const barEl = document.getElementById("analyticsFloorBarChart");
    const weekEl = document.getElementById("analyticsWeeklyChart");

    if (lineEl) {
        const datasets = Object.entries(data.line_datasets || {}).map(([floor, vals]) => ({
            label: floor,
            data: vals,
            borderColor: (FLOOR_COLORS[floor] || {}).border || "#0284c7",
            backgroundColor: (FLOOR_COLORS[floor] || {}).bg || "rgba(2,132,199,0.14)",
            borderWidth: 2.2,
            pointRadius: 3,
            tension: 0.25,
            spanGaps: true
        }));
        if (analyticsLineChart) analyticsLineChart.destroy();
        analyticsLineChart = new Chart(lineEl, {
            type: "line",
            data: { labels: data.dates || [], datasets },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                interaction: { mode: "index", intersect: false },
                plugins: {
                    legend: { position: "top", labels: { usePointStyle: true, boxWidth: 8 } },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => `${ctx.dataset.label}: ${ctx.parsed.y !== null ? formatNum(ctx.parsed.y) + " L" : "N/A"}`
                        }
                    }
                },
                scales: {
                    y: { beginAtZero: true, title: { display: true, text: "Litres / Day" }, grid: { color: "#f1f5f9" } },
                    x: { grid: { display: false } }
                }
            }
        });
    }

    if (barEl) {
        const ft = data.floor_totals || [];
        if (analyticsFloorBarChart) analyticsFloorBarChart.destroy();
        analyticsFloorBarChart = new Chart(barEl, {
            type: "bar",
            data: {
                labels: ft.map((x) => x.floor),
                datasets: [{
                    label: "Total Usage (litres)",
                    data: ft.map((x) => x.total),
                    backgroundColor: ft.map((x) => (FLOOR_COLORS[x.floor] || {}).border || "#0284c7"),
                    borderRadius: 6,
                    maxBarThickness: 56
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => `${formatNum(ctx.parsed.y)} litres`
                        }
                    }
                },
                scales: {
                    y: { beginAtZero: true, title: { display: true, text: "Total Litres" }, grid: { color: "#f1f5f9" } },
                    x: { grid: { display: false } }
                }
            }
        });
    }

    if (weekEl) {
        const ws = data.weekly_summaries || [];
        if (analyticsWeeklyChart) analyticsWeeklyChart.destroy();
        analyticsWeeklyChart = new Chart(weekEl, {
            type: "bar",
            data: {
                labels: ws.map((w) => w.week),
                datasets: [{
                    label: "Weekly Total (litres)",
                    data: ws.map((w) => w.total),
                    backgroundColor: "#0d9488",
                    borderRadius: 6,
                    maxBarThickness: 48
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        callbacks: {
                            label: (ctx) => `${formatNum(ctx.parsed.y)} litres`
                        }
                    }
                },
                scales: {
                    y: { beginAtZero: true, title: { display: true, text: "Litres / Week" }, grid: { color: "#f1f5f9" } },
                    x: { grid: { display: false } }
                }
            }
        });
    }
}

function updateAnalyticsDom(data) {
    const s = data.summary;
    const hfEl = document.getElementById("anHighestFloor");
    const hfFoot = document.getElementById("anHighestFloorFoot");
    const avgEl = document.getElementById("anAvgDaily");
    const daysEl = document.getElementById("anDaysCount");
    const totEl = document.getElementById("anPeriodTotal");
    const chgEl = document.getElementById("anChangeVal");
    const chgFoot = document.getElementById("anChangeFoot");

    if (hfEl) hfEl.textContent = s.highest_floor ? s.highest_floor.floor : "—";
    if (hfFoot) {
        hfFoot.textContent = s.highest_floor
            ? `${formatNum(s.highest_floor.total)} L (${s.highest_floor.share_pct}% share)`
            : "Insufficient consumption data";
    }
    if (avgEl) avgEl.textContent = formatNum(s.avg_daily_hostel, 1);
    if (daysEl) daysEl.textContent = `Over ${s.days_count} calculated day(s)`;
    if (totEl) totEl.textContent = formatNum(s.period_total);
    if (chgEl) {
        chgEl.textContent = s.change_pct !== null ? `${s.change_pct > 0 ? "+" : ""}${s.change_pct}%` : "N/A";
    }
    if (chgFoot) {
        chgFoot.textContent = s.prev_period_total !== null
            ? `Prev (${s.prev_range_label}): ${formatNum(s.prev_period_total)} L`
            : "Select a shorter date range with prior history to compare";
    }

    const weekBody = document.getElementById("weeklyTableBody");
    if (weekBody) {
        if (!data.weekly_summaries || data.weekly_summaries.length === 0) {
            weekBody.innerHTML = `<tr><td colspan="5" style="text-align:center; color:var(--text-muted); padding:20px;">No weekly consumption data in this date range.</td></tr>`;
        } else {
            weekBody.innerHTML = data.weekly_summaries.map((w) => `
                <tr>
                    <td><strong>${escapeHtml(w.week)}</strong></td>
                    <td class="num">${escapeHtml(w.range)}</td>
                    <td class="num">${w.days}</td>
                    <td class="num">${formatNum(w.total)}</td>
                    <td class="num">${formatNum(w.avg_daily, 1)}</td>
                </tr>
            `).join("");
        }
    }

    const floorBody = document.getElementById("analyticsFloorTableBody");
    if (floorBody) {
        floorBody.innerHTML = (data.floor_totals || []).map((ft) => `
            <tr>
                <td><strong>${escapeHtml(ft.floor)}</strong></td>
                <td class="num">${ft.days}</td>
                <td class="num">${formatNum(ft.total)}</td>
                <td class="num">${formatNum(ft.avg_daily, 1)}</td>
                <td class="num">${ft.share_pct}%</td>
            </tr>
        `).join("");
    }

    renderAnalyticsCharts(data);
}

/* ---------- Manual Meter Reading Edit Helpers ---------- */
function editReadingRow(floor, readingDate, meterReading) {
    const floorEl = document.getElementById("inputFloor");
    const dateEl = document.getElementById("inputDate");
    const readingEl = document.getElementById("inputReading");
    const updateChk = document.getElementById("allowUpdateCheckbox");
    const titleEl = document.getElementById("readingFormTitle");
    const saveBtn = document.getElementById("saveReadingBtn");
    const cancelBtn = document.getElementById("clearReadingFormBtn");

    if (!floorEl || !dateEl || !readingEl) return;
    floorEl.value = floor;
    dateEl.value = readingDate;
    readingEl.value = meterReading;
    if (updateChk) updateChk.checked = true;
    if (titleEl) titleEl.textContent = `Correct Reading: ${floor} (${readingDate})`;
    if (saveBtn) saveBtn.textContent = "Update Reading";
    if (cancelBtn) cancelBtn.style.display = "inline-flex";

    window.scrollTo({ top: 0, behavior: "smooth" });
    readingEl.focus();
}

function resetReadingForm() {
    const form = document.getElementById("readingEntryForm");
    const titleEl = document.getElementById("readingFormTitle");
    const saveBtn = document.getElementById("saveReadingBtn");
    const cancelBtn = document.getElementById("clearReadingFormBtn");
    const updateChk = document.getElementById("allowUpdateCheckbox");

    if (form) form.reset();
    if (updateChk) updateChk.checked = false;
    if (titleEl) titleEl.textContent = "Log Meter Reading";
    if (saveBtn) saveBtn.textContent = "Save Reading";
    if (cancelBtn) cancelBtn.style.display = "none";
}

/* ---------- Alert Status Immediate SQLite Persistence ---------- */
function initAlertStatusHandlers() {
    const selects = document.querySelectorAll(".alert-status-select");
    selects.forEach((sel) => {
        sel.addEventListener("change", async (e) => {
            const alertId = e.target.getAttribute("data-alert-id");
            const newStatus = e.target.value;
            try {
                const res = await fetch(`/api/alerts/${alertId}/status`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ status: newStatus })
                });
                const result = await res.json();
                if (!res.ok || !result.ok) {
                    showToast(result.message || "Failed to update alert status.");
                    return;
                }

                // Update badge in row
                const badge = document.getElementById(`statusBadge_${alertId}`);
                if (badge) {
                    badge.textContent = newStatus;
                    badge.className = `badge status-badge ${getStatusBadgeClass(newStatus)}`;
                }

                // Update sidebar badge
                const sideBadge = document.getElementById("sidebarAlertBadge");
                if (sideBadge) {
                    sideBadge.textContent = result.active_count;
                    sideBadge.classList.toggle("zero", result.active_count === 0);
                }

                // Recalculate visible KPI counters on Alerts page
                recomputeAlertsPageSummary();
                showToast(result.message);
            } catch (_err) {
                showToast("Network error while updating alert status.");
            }
        });
    });
}

function recomputeAlertsPageSummary() {
    const allSelects = document.querySelectorAll(".alert-status-select");
    if (!allSelects.length) return;
    let open = 0;
    let investigating = 0;
    let closed = 0;
    allSelects.forEach((s) => {
        if (s.value === "Open") open++;
        else if (s.value === "Under Investigation") investigating++;
        else closed++;
    });

    const activeEl = document.getElementById("alertsPageActiveCount");
    const openEl = document.getElementById("countOpen");
    const invEl = document.getElementById("countInvestigating");
    const closedEl = document.getElementById("countClosed");

    // Only overwrite page-level totals if no filter is narrowing the table
    const params = new URLSearchParams(window.location.search);
    const filtered = (params.get("floor") && params.get("floor") !== "ALL")
        || (params.get("status") && params.get("status") !== "ALL")
        || params.get("start_date")
        || params.get("end_date");
    if (!filtered) {
        if (activeEl) activeEl.textContent = open + investigating;
        if (openEl) openEl.textContent = open;
        if (invEl) invEl.textContent = investigating;
        if (closedEl) closedEl.textContent = closed;
    }
}

/* ---------- Page Initialization ---------- */
document.addEventListener("DOMContentLoaded", () => {
    if (window.AQUASAVE_DASHBOARD_DATA) {
        renderOverviewCharts(window.AQUASAVE_DASHBOARD_DATA);

        const form = document.getElementById("overviewFilterForm");
        const floorEl = document.getElementById("filterFloor");
        const startEl = document.getElementById("filterStartDate");
        const endEl = document.getElementById("filterEndDate");
        const resetBtn = document.getElementById("resetOverviewFilters");

        if (form) {
            form.addEventListener("submit", (e) => {
                e.preventDefault();
                fetchOverviewData(floorEl.value, startEl.value, endEl.value);
            });
        }
        [floorEl, startEl, endEl].forEach((ctrl) => {
            if (ctrl) {
                ctrl.addEventListener("change", () => {
                    fetchOverviewData(floorEl.value, startEl.value, endEl.value);
                });
            }
        });
        if (resetBtn) {
            resetBtn.addEventListener("click", () => {
                floorEl.value = "ALL";
                startEl.value = window.AQUASAVE_DASHBOARD_DATA.filters.min_date || "";
                endEl.value = window.AQUASAVE_DASHBOARD_DATA.filters.max_date || "";
                fetchOverviewData("ALL", startEl.value, endEl.value);
            });
        }
    }

    if (window.AQUASAVE_ANALYTICS_DATA) {
        renderAnalyticsCharts(window.AQUASAVE_ANALYTICS_DATA);

        const form = document.getElementById("analyticsFilterForm");
        const floorEl = document.getElementById("analyticsFloor");
        const startEl = document.getElementById("analyticsStartDate");
        const endEl = document.getElementById("analyticsEndDate");
        const resetBtn = document.getElementById("resetAnalyticsFilters");

        const runAnalyticsFetch = async () => {
            const params = new URLSearchParams({
                floor: floorEl.value,
                start_date: startEl.value,
                end_date: endEl.value
            });
            const res = await fetch(`/api/analytics?${params.toString()}`);
            if (!res.ok) return;
            const data = await res.json();
            updateAnalyticsDom(data);
        };

        if (form) {
            form.addEventListener("submit", (e) => {
                e.preventDefault();
                runAnalyticsFetch();
            });
        }
        [floorEl, startEl, endEl].forEach((ctrl) => {
            if (ctrl) ctrl.addEventListener("change", runAnalyticsFetch);
        });
        if (resetBtn) {
            resetBtn.addEventListener("click", () => {
                floorEl.value = "ALL";
                startEl.value = window.AQUASAVE_ANALYTICS_DATA.filters.min_date || "";
                endEl.value = window.AQUASAVE_ANALYTICS_DATA.filters.max_date || "";
                runAnalyticsFetch();
            });
        }
    }

    initAlertStatusHandlers();
});
