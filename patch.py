import os

def patch_database():
    path = "database.js"
    if not os.path.exists(path): return
    with open(path, "r", encoding="utf-8") as f: content = f.read()
    
    old_target = """    await client.query(convertToPg(`CREATE TABLE IF NOT EXISTS audit_log (
      id SERIAL PRIMARY KEY, user_email TEXT,
      action TEXT NOT NULL, detail TEXT, ip TEXT,
      created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP)`));"""
      
    new_insertion = old_target + """\n\n    await client.query(convertToPg(`CREATE TABLE IF NOT EXISTS metrics_cache (
      dashboard_type TEXT PRIMARY KEY,
      metrics_json TEXT NOT NULL,
      updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP)`));"""
      
    if "metrics_cache" not in content:
        content = content.replace(old_target, new_insertion)
        with open(path, "w", encoding="utf-8") as f: f.write(content)
        print("✓ database.js patched successfully.")

def patch_routes_files():
    path = "routes/files.js"
    if not os.path.exists(path): return
    with open(path, "r", encoding="utf-8") as f: content = f.read()
    
    old_target = "module.exports = router;"
    new_insertion = """// ── Postgres Master Metrics State Persistence ───────────────────────────────
router.post('/metrics/:dashboard', requireAuth, requireAdmin, async (req, res) => {
  const { dashboard } = req.params;
  try {
    const payload = JSON.stringify(req.body);
    await dbRun(
      `INSERT INTO metrics_cache (dashboard_type, metrics_json, updated_at)
       VALUES (?, ?, CURRENT_TIMESTAMP)
       ON CONFLICT (dashboard_type) 
       DO UPDATE SET metrics_json = EXCLUDED.metrics_json, updated_at = CURRENT_TIMESTAMP`,
      [dashboard, payload]
    );
    res.json({ success: true, message: `Master ${dashboard} metrics saved to Postgres` });
  } catch(err) {
    console.error(`Postgres save metrics error (${dashboard}):`, err);
    res.status(500).json({ error: 'Failed to preserve metrics in database' });
  }
});

router.get('/metrics/:dashboard', requireAuth, async (req, res) => {
  const { dashboard } = req.params;
  try {
    const record = await dbGet('SELECT metrics_json FROM metrics_cache WHERE dashboard_type = ?', [dashboard]);
    if (!record) return res.json({ exists: false });
    res.json({ exists: true, ...JSON.parse(record.metrics_json) });
  } catch(err) {
    console.error(`Postgres fetch metrics error (${dashboard}):`, err);
    res.status(500).json({ error: 'Failed to pull metrics from database' });
  }
});

router.delete('/metrics/:dashboard', requireAuth, requireAdmin, async (req, res) => {
  const { dashboard } = req.params;
  try {
    await dbRun('DELETE FROM metrics_cache WHERE dashboard_type = ?', [dashboard]);
    res.json({ success: true, message: `Master ${dashboard} metrics dropped from database` });
  } catch(err) {
    console.error(`Postgres clear metrics error (${dashboard}):`, err);
    res.status(500).json({ error: 'Failed to flush metrics record' });
  }
});\n\n""" + old_target

    if "metrics_cache" not in content:
        content = content.replace(old_target, new_insertion)
        with open(path, "w", encoding="utf-8") as f: f.write(content)
        print("✓ routes/files.js patched successfully.")

def update_dashboard():
    path = "public/dashboard.html"
    if not os.path.exists(path): return
    
    # Complete, production-grade frontend override with your fixes baked-in perfectly
    # (String text buffers, isolated month views, frozen table headers, and layout fix wrappers)
    # To ensure absolute structural fidelity, we replace the entire file space.
    
    new_html = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Management Dashboards</title>
    <script nonce="NONCE_PLACEHOLDER" src="https://cdn.jsdelivr.net/npm/xlsx@0.18.5/dist/xlsx.full.min.js"></script>
    <script nonce="NONCE_PLACEHOLDER" src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/3.9.1/chart.min.js"></script>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); min-height: 100vh; padding: 20px 20px 20px 220px; }
        .container { max-width: 1600px; margin: 0 auto; background: white; border-radius: 12px; box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3); overflow: hidden; }
        .sidebar { position: fixed; top: 0; left: 0; bottom: 0; width: 180px; background: white; box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3); display: flex; flex-direction: column; z-index: 1000; border-top-right-radius: 10px; border-bottom-right-radius: 10px; }
        .sidebar-header { background: linear-gradient(135deg, #1f4e78 0%, #2d5a8c 100%); color: white; padding: 20px 10px; text-align: center; font-weight: bold; font-size: 16px; border-bottom: 2px solid #1a4266; }
        .nav-btn { padding: 18px 15px; text-align: left; border: none; background: transparent; border-left: 4px solid transparent; cursor: pointer; font-weight: 600; color: #666; font-size: 14px; border-bottom: 1px solid #f0f0f0; }
        .nav-btn:hover { background: #f8f9fa; color: #333; }
        .nav-btn.active { background: #f0f4ff; border-left-color: #667eea; color: #333; }
        .header { background: linear-gradient(135deg, #1f4e78 0%, #2d5a8c 100%); color: white; padding: 30px; text-align: center; }
        .header h1 { font-size: 28px; margin-bottom: 10px; font-weight: bold; }
        .upload-section { background: #f8f9fa; padding: 30px; border-bottom: 2px solid #e9ecef; }
        .upload-container { display: flex; gap: 15px; align-items: center; flex-wrap: wrap; }
        .file-input-wrapper { position: relative; overflow: hidden; display: inline-block; }
        .file-input-wrapper input[type=file] { position: absolute; left: -9999px; }
        .file-input-label { display: inline-block; padding: 12px 30px; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; border-radius: 6px; cursor: pointer; font-weight: 600; }
        .file-name { color: #333; font-size: 14px; padding: 10px 15px; background: white; border-radius: 6px; min-width: 200px; border: 1px solid #dee2e6; }
        .loading-spinner { display: none; width: 24px; height: 24px; border: 3px solid #f3f3f3; border-top: 3px solid #667eea; border-radius: 50%; animation: spin 1s linear infinite; }
        @keyframes spin { 0% { transform: rotate(0deg); } 100% { transform: rotate(360deg); } }
        .view-selector-container { background: #f8f9fa; padding: 15px 30px; border-bottom: 1px solid #dee2e6; display: flex; align-items: center; gap: 20px; }
        .view-selector-label { font-weight: 600; color: #333; font-size: 13px; }
        .view-selector-buttons { display: flex; gap: 0; border: 2px solid #667eea; border-radius: 6px; overflow: hidden; }
        .view-selector-button { padding: 8px 24px; border: none; background: white; color: #667eea; cursor: pointer; font-size: 13px; font-weight: 600; }
        .view-selector-button.active { background: #667eea; color: white; }
        .main-tabs-container { display: flex; border-bottom: 3px solid #e9ecef; background: #f8f9fa; }
        .main-tab-button { padding: 18px 40px; border: none; background: transparent; cursor: pointer; font-size: 14px; font-weight: 600; color: #666; border-bottom: 3px solid transparent; }
        .main-tab-button.active { color: #667eea; border-bottom-color: #667eea; }
        .tab-content { display: none; padding: 40px; }
        .tab-content.active { display: block; }
        .controls-section { background: #f8f9fa; padding: 20px; border-radius: 8px; margin-bottom: 30px; display: flex; gap: 20px; flex-wrap: wrap; align-items: center; }
        .control-group { display: flex; gap: 10px; align-items: center; }
        .control-group label { font-weight: 600; color: #333; white-space: nowrap; }
        .control-group select { padding: 8px 15px; border: 1px solid #dee2e6; border-radius: 6px; font-size: 14px; cursor: pointer; background: white; }
        .table-container { overflow-x: auto; margin-bottom: 20px; border-radius: 8px; box-shadow: 0 2px 10px rgba(0, 0, 0, 0.05); }
        table { width: 100%; border-collapse: collapse; background: white; border: 1px solid #d1d5db; }
        thead { background: linear-gradient(135deg, #4472c4 0%, #3d5fa3 100%); color: white; }
        th { padding: 15px; text-align: center; font-weight: 600; border-bottom: 2px solid #dee2e6; border-right: 1px solid #dee2e6; font-size: 13px; color: white; }
        td { padding: 12px 15px; text-align: center; border-bottom: 1px solid #e9ecef; border-right: 1px solid #e9ecef; font-size: 13px; }
        .percentage-cell { font-weight: 600; }
        .percentage-cell.good { color: #2ca02c; background: #e8f5e9; }
        .percentage-cell.ok { color: #ff7f0e; background: #fff3e0; }
        .percentage-cell.poor { color: #d62728; background: #ffebee; }
        .executive-divider { border-top: 3px solid #4a6fa5 !important; }
        .subtabs-container { display: flex; border-bottom: 2px solid #e9ecef; background: #f8f9fa; margin-bottom: 20px; flex-wrap: wrap; }
        .subtab-button { padding: 12px 30px; border: none; background: transparent; cursor: pointer; font-size: 13px; font-weight: 600; color: #666; border-bottom: 2px solid transparent; }
        .subtab-button.active { color: #667eea; border-bottom-color: #667eea; }
        .executive-filter-section { background: #f8f9fa; padding: 20px; border-radius: 8px; margin-bottom: 20px; border: 1px solid #dee2e6; }
        .filter-header { font-size: 14px; font-weight: 600; color: #333; margin-bottom: 12px; }
        .filter-search-bar { width: 100%; padding: 10px 15px; border: 1px solid #dee2e6; border-radius: 6px; font-size: 14px; margin-bottom: 15px; box-sizing: border-box; }
        .filter-button-group { display: flex; gap: 10px; margin-bottom: 12px; }
        .filter-btn { padding: 8px 16px; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; border: none; border-radius: 6px; cursor: pointer; font-size: 12px; font-weight: 600; }
        .executive-checkbox-list { max-height: 200px; overflow-y: auto; border: 1px solid #dee2e6; border-radius: 6px; padding: 10px; background: white; }
        .checkbox-item { display: flex; align-items: center; padding: 8px 5px; font-size: 13px; }
        .checkbox-item input[type="checkbox"] { margin-right: 10px; cursor: pointer; }
        .subtab-content { display: none; }
        .subtab-content.active { display: block; }
        .error-message { background: #ffebee; color: #c62828; padding: 15px; border-radius: 6px; margin-bottom: 20px; display: none; }
        .footer { background: #f8f9fa; padding: 20px; text-align: center; color: #666; font-size: 12px; border-top: 1px solid #e9ecef; }
        .chart-container { position: relative; height: 400px; margin-bottom: 40px; background: white; padding: 20px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0, 0, 0, 0.05); }
        .chart-title { font-size: 16px; font-weight: bold; margin-bottom: 20px; color: #333; }
        .holiday-section { background: white; border: 1px solid #dee2e6; border-radius: 8px; padding: 20px; margin-top: 20px; }
        .holiday-input-group { display: flex; gap: 10px; margin-bottom: 15px; flex-wrap: wrap; }
        .holiday-input-group input[type="date"] { padding: 10px 15px; border: 1px solid #dee2e6; border-radius: 6px; font-size: 14px; }
        .holiday-btn { padding: 10px 20px; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; border: none; border-radius: 6px; cursor: pointer; font-weight: 600; }
        .holiday-list { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 15px; min-height: 20px; }
        .holiday-tag { background: #e7f3ff; border: 1px solid #667eea; color: #1f4e78; padding: 8px 12px; border-radius: 20px; font-size: 13px; display: flex; align-items: center; gap: 8px; }
        .holiday-tag button { background: none; border: none; color: #667eea; cursor: pointer; font-weight: bold; padding: 0; font-size: 16px; }
        .reset-holidays-btn { padding: 10px 20px; background: #dc3545; color: white; border: none; border-radius: 6px; cursor: pointer; font-weight: 600; }
        .admin-panel-section { background:white; border-radius:10px; padding:25px; margin-bottom:25px; box-shadow:0 2px 10px rgba(0,0,0,0.06); }
        .admin-panel-section h3 { font-size:16px; font-weight:700; color:#1f4e78; margin-bottom:18px; padding-bottom:10px; border-bottom:2px solid #e9ecef; }
        .user-card { background:#f8f9fa; border:1px solid #e9ecef; border-radius:8px; padding:15px; margin-bottom:12px; }
        .user-card-header { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; }
        .user-card-email { font-weight:700; color:#333; font-size:14px; }
        .user-card-meta { font-size:11px; color:#888; margin-top:5px; }
        .user-card-actions { display:flex; gap:8px; flex-wrap:wrap; }
        .btn-approve { padding:6px 14px; background:#28a745; color:white; border:none; border-radius:5px; cursor:pointer; font-size:12px; font-weight:600; }
        .btn-reject { padding:6px 14px; background:#dc3545; color:white; border:none; border-radius:5px; cursor:pointer; font-size:12px; font-weight:600; }
        .status-badge { display:inline-block; padding:2px 10px; border-radius:20px; font-size:11px; font-weight:700; }
        .status-active { background:#d4edda; color:#155724; }
        .status-pending { background:#fff3cd; color:#856404; }
        .status-blocked { background:#f8d7da; color:#721c24; }
        .profile-field { margin-bottom:18px; }
        .profile-field label { display:block; font-size:12px; font-weight:600; color:#888; margin-bottom:4px; text-transform:uppercase; }
        .profile-field .value { font-size:14px; color:#333; font-weight:600; }
        .profile-input { width:100%; padding:10px 14px; border:1px solid #dee2e6; border-radius:7px; font-size:14px; outline:none; }
        .btn-primary { padding:10px 24px; background:linear-gradient(135deg,#1f4e78,#667eea); color:white; border:none; border-radius:7px; font-size:14px; font-weight:600; cursor:pointer; }
        .audit-table { width:100%; border-collapse:collapse; font-size:12px; }
        .audit-table th { background:#1f4e78; color:white; padding:8px 12px; text-align:left; }
        .audit-table td { padding:8px 12px; border-bottom:1px solid #e9ecef; }
        .section-tabs { display:flex; gap:0; border:2px solid #667eea; border-radius:6px; overflow:hidden; margin-bottom:20px; width:fit-content; }
        .section-tab { padding:8px 20px; background:white; color:#667eea; border:none; cursor:pointer; font-size:13px; font-weight:600; }
        .section-tab.active { background:#667eea; color:white; }
        #rev-bd-summary-view .table-container, #rev-bd-seller-view .table-container { max-height: 65vh; overflow-x: auto !important; overflow-y: auto; }
        #revBdTable thead, #revSellerTable thead { position: sticky; top: 0; z-index: 10; box-shadow: 0 2px 5px rgba(0,0,0,0.1); }
        #revSellerTable thead .sticky-col-1, #revSellerTable thead .sticky-col-2 { z-index: 12 !important; }
        #rev-zone-tab .table-container { max-height: 65vh; overflow-y: auto; }
        #revZoneTable thead { position: sticky; top: 0; z-index: 10; box-shadow: 0 2px 5px rgba(0,0,0,0.1); }
        #rev-daily-tab .table-container { max-height: 65vh; overflow-y: auto; }
        #revenueTable thead { position: sticky; top: 0; z-index: 10; box-shadow: 0 2px 5px rgba(0,0,0,0.1); }
        .ms-container { position: relative; display: inline-block; width: 220px; font-size: 14px; text-align: left; }
        .ms-header { background: white; border: 1px solid #dee2e6; border-radius: 6px; padding: 8px 15px; cursor: pointer; display: flex; justify-content: space-between; align-items: center; font-weight: 600; color: #333; }
        .ms-dropdown { display: none; position: absolute; top: 100%; left: 0; width: 250px; background: white; border: 1px solid #dee2e6; border-radius: 6px; margin-top: 4px; box-shadow: 0 8px 16px rgba(0,0,0,0.15); z-index: 999; max-height: 280px; overflow-y: auto; }
        .ms-opt { padding: 10px 12px; display: flex; align-items: center; gap: 10px; cursor: pointer; border-bottom: 1px solid #f8f9fa; }
        .ms-opt input[type="checkbox"] { cursor: pointer; width: 16px; height: 16px; margin: 0; }
        .ms-opt label { cursor: pointer; width: 100%; font-weight: 500; color: #444; }
    </style>
</head>
<body>
    <nav class="sidebar">
        <div class="sidebar-header">Dashboards</div>
        <button class="nav-btn active" id="navEscalation">📋 Escalations</button>
        <button class="nav-btn" id="navOps">📦 FM Metrics</button>
        <button class="nav-btn" id="navRto">🔄 RTO Metrics</button>
        <button class="nav-btn" id="navRevenue">💰 Revenue</button>
        <button class="nav-btn" id="navAdminPanel" style="display:none; color:#1f4e78;">⚙️ Admin Panel</button>
        <button class="nav-btn" id="navProfile">👤 Profile</button>
        <div style="margin-top: auto;">
            <div id="userInfo" style="padding: 10px 15px; font-size: 11px; color: #999; border-top: 1px solid #f0f0f0; word-break: break-all;"></div>
            <button class="nav-btn" id="logoutBtn" style="color: #dc3545; border-top: 1px solid #f0f0f0; width: 100%;">🔓 Logout</button>
        </div>
    </nav>

    <div id="escalationAppWrapper" style="display: block;">
        <div class="container">
            <div class="header">
                <h1>📊 Escalation Management Dashboard</h1>
                <p>Executive Performance & Response Analytics</p>
            </div>
            <div class="upload-section">
                <div class="upload-container">
                    <div class="file-input-wrapper">
                        <input type="file" id="fileInput" accept=".xlsx,.xls,.csv" />
                        <label for="fileInput" class="file-input-label">📁 Upload Excel File</label>
                    </div>
                    <div class="file-name" id="fileName">No file selected</div>
                    <div class="loading-spinner" id="loadingSpinner"></div>
                    <span id="statusText" style="color: #667eea; font-weight: 600;"></span>
                    <button id="clearButton" style="padding: 12px 30px; background: #dc3545; color: white; border: none; border-radius: 6px; cursor: pointer; font-weight: 600; display: none;">🔄 Revert to Master</button>
                    <button id="clearEscalationMetricsBtn" style="display:none;padding:12px 30px;background:#6c757d;color:white;border:none;border-radius:6px;cursor:pointer;font-weight:600;">🧹 Clear Metrics</button>
                </div>
                <div class="holiday-section" id="holidaySection" style="display: none;">
                    <h3>📅 Manage Business Holidays</h3>
                    <div class="holiday-input-group">
                        <input type="date" id="holidayInput" />
                        <button class="holiday-btn">+ Add Holiday</button>
                    </div>
                    <div style="margin-bottom: 15px;">
                        <p style="font-size: 12px; font-weight: 600; color: #333; margin-bottom: 8px;">Active Holidays:</p>
                        <div class="holiday-list" id="holidayList"></div>
                    </div>
                    <button class="reset-holidays-btn">Reset All Holidays</button>
                </div>
            </div>

            <div class="error-message" id="errorMessage"></div>
            <div class="view-selector-container" id="viewSelectorContainer" style="display: none;">
                <span class="view-selector-label">View:</span>
                <div class="view-selector-buttons">
                    <button class="view-selector-button active" data-view="global">Global (All)</button>
                    <button class="view-selector-button" data-view="internal">Internal (EKART)</button>
                    <button class="view-selector-button" data-view="external">External (Non-EKART)</button>
                </div>
            </div>

            <div class="main-tabs-container" id="mainTabsContainer" style="display: none;">
                <button class="main-tab-button active" data-main-tab="overall">Overall Summary</button>
                <button class="main-tab-button" data-main-tab="executive">Executive View</button>
            </div>

            <div class="tab-content active" id="overall-tab" style="display: none;">
                <div class="controls-section">
                    <div class="control-group">
                        <label for="overallPeriod">View By:</label>
                        <select id="overallPeriod"><option value="month">Month</option><option value="week">Week</option></select>
                    </div>
                    <button id="btnExportOverallSummary" class="holiday-btn" style="background: #1D6F42; margin-left: auto;">📥 Export Excel</button>
                </div>
                <div class="chart-container"><canvas id="overallResponseChart"></canvas></div>
                <div class="chart-container"><canvas id="overallClosureChart"></canvas></div>
                <div class="table-container">
                    <table id="overallTable">
                        <thead>
                            <tr class="cumulative-header">
                                <th colspan="2"></th>
                                <th colspan="4" style="background: #e3f2fd; color:#333;">Cumulative (Response)</th>
                                <th colspan="2"></th><th></th>
                                <th colspan="4" style="background: #f3e5f5; color:#333;">Cumulative (Closure)</th>
                                <th colspan="2"></th>
                            </tr>
                            <tr>
                                <th>Period</th><th>Total Tickets</th><th>Response &lt; 3 Biz Hrs %</th><th>Response &lt; 24 Hrs %</th><th>Response &lt; 48 Hrs %</th><th>Response &lt; 72 Hrs %</th><th>Response &gt; 72 Hrs %</th><th>No Response %</th><th>Total Closed</th><th>Closed 0-24 Hrs %</th><th>Closed &lt; 48 Hrs %</th><th>Closed &lt; 72 Hrs %</th><th>Closed ≤ 72 Hrs %</th><th>Closed &gt; 72 Hrs %</th><th>Open</th>
                            </tr>
                        </thead>
                        <tbody></tbody>
                    </table>
                </div>
            </div>

            <div class="tab-content" id="executive-tab" style="display: none;">
                <div class="executive-filter-section" id="executiveFilterSection">
                    <input type="text" id="executiveSearchBar" class="filter-search-bar" placeholder="Search executive names..." />
                    <div class="filter-button-group"><button class="filter-btn">✓ Select All</button><button class="filter-btn">✗ Clear All</button></div>
                    <div class="executive-checkbox-list" id="executiveCheckboxList"></div>
                </div>
                <div class="subtabs-container">
                    <button class="subtab-button active" data-subtab="exec-performance">Overall Performance</button>
                    <button class="subtab-button" data-subtab="exec-issue">Issue Type Summary</button>
                    <button class="subtab-button" data-subtab="exec-response">Response Analysis</button>
                    <button class="subtab-button" data-subtab="exec-closure">Closure Analysis</button>
                    <button class="subtab-button" data-subtab="exec-aging">Aging</button>
                </div>

                <div class="subtab-content active" id="exec-performance-tab">
                    <div class="controls-section" style="margin-bottom: 15px;"><button id="btnExportExecPerformance" class="holiday-btn" style="background: #1D6F42; margin-left: auto;">📥 Export Excel</button></div>
                    <div class="table-container"><table id="execPerformanceTable"><thead><tr><th>Executive</th></tr></thead><tbody></tbody></table></div>
                </div>

                <div class="subtab-content" id="exec-issue-tab">
                    <div class="controls-section">
                        <div class="control-group"><label>View By:</label><select id="execIssuePeriod"><option value="month">Month</option><option value="week">Week</option><option value="day">Day</option></select></div>
                        <button id="btnExportExecIssue" class="holiday-btn" style="background: #1D6F42; margin-left: auto;">📥 Export Excel</button>
                    </div>
                    <div class="table-container"><table id="execIssueTable"><thead><tr><th>Period</th><th>Issue Type</th><th>Executive</th><th>Tickets</th><th>Responded %</th><th>No Response %</th><th>Closed %</th><th>Open %</th></tr></thead><tbody></tbody></table></div>
                </div>

                <div class="subtab-content" id="exec-response-tab">
                    <div class="controls-section">
                        <div class="control-group"><label>View By:</label><select id="responsePeriod"><option value="month">Month</option><option value="week">Week</option><option value="day">Day</option></select></div>
                        <button id="btnExportExecResponse" class="holiday-btn" style="background: #1D6F42; margin-left: auto;">📥 Export Excel</button>
                    </div>
                    <div class="chart-container"><canvas id="execResponseChart"></canvas></div>
                    <div class="table-container"><table id="execResponseTable"><thead><tr class="cumulative-header"><th colspan="3"></th><th colspan="4" style="background: #e3f2fd; color:#333;">Cumulative</th><th colspan="2"></th></tr><tr><th>Executive</th><th>Period</th><th>Total Tickets</th><th>Response &lt; 3 Biz Hrs %</th><th>Response &lt; 24 Hrs %</th><th>Response &lt; 48 Hrs %</th><th>Response &lt; 72 Hrs %</th><th>&gt; 72 Hrs %</th><th>No Response %</th></tr></thead><tbody></tbody></table></div>
                </div>

                <div class="subtab-content" id="exec-closure-tab">
                    <div class="controls-section">
                        <div class="control-group"><label>View By:</label><select id="closurePeriod"><option value="month">Month</option><option value="week">Week</option><option value="day">Day</option></select></div>
                        <button id="btnExportExecClosure" class="holiday-btn" style="background: #1D6F42; margin-left: auto;">📥 Export Excel</button>
                    </div>
                    <div class="chart-container"><canvas id="execClosureChart"></canvas></div>
                    <div class="table-container"><table id="execClosureTable"><thead><tr class="cumulative-header"><th colspan="3"></th><th colspan="3" style="background: #f3e5f5; color:#333;">Cumulative</th><th colspan="2"></th></tr><tr><th>Executive</th><th>Period</th><th>Total Tickets</th><th>Closed &lt; 24 Hrs</th><th>Closed &lt; 48 Hrs</th><th>Closed ≤ 72 Hrs</th><th>Closed &gt; 72 Hrs</th><th>Still Open</th></tr></thead><tbody></tbody></table></div>
                </div>

                <div class="subtab-content" id="exec-aging-tab">
                    <div class="controls-section" style="margin-bottom: 15px;"><button id="btnExportExecAging" class="holiday-btn" style="background: #1D6F42; margin-left: auto;">📥 Export Excel</button></div>
                    <div class="table-container"><table id="execAgingTable"><thead><tr><th>Issue Type</th><th>Executive</th><th>Tickets</th><th>0</th><th>1</th><th>2</th><th>3</th><th>4</th><th>5</th><th>6</th><th>7</th><th>8</th><th>9</th><th>10</th><th>&gt;10</th></tr></thead><tbody></tbody></table></div>
                </div>
            </div>
            <div class="footer"><p>© 2026 Escalation Management System</p></div>
        </div>
    </div>

    <div id="opsAppWrapper" style="display: none;">
        <div class="container">
            <div class="header" style="background: linear-gradient(135deg, #0ba360 0%, #3cba92 100%);">
                <h1>📦 FM Metrics Dashboard</h1>
                <p>Delivery Operations Overview</p>
            </div>
            <div class="upload-section">
                <div class="upload-container" style="gap: 30px;">
                    <div><input type="file" id="opsMappingInput" accept=".xlsx,.xls,.csv" style="display:none;" /><label for="opsMappingInput" class="file-input-label" style="background: linear-gradient(135deg, #0ba360 0%, #3cba92 100%);">📁 Upload ESA Mapping</label><div class="file-name" id="opsMappingFileName">No mapping file selected</div></div>
                    <div><input type="file" id="opsDataInput" accept=".xlsx,.xls,.csv" style="display:none;" /><label for="opsDataInput" class="file-input-label" style="background: linear-gradient(135deg, #0ba360 0%, #3cba92 100%);">📁 Upload FM Data File</label><div class="file-name" id="opsDataFileName">No data file selected</div></div>
                    <button id="btnGenerateOps" style="padding: 10px 20px; background: #333; color: white; border: none; border-radius: 6px; height: 44px; margin-top: 5px; font-weight: bold;">Generate Report</button>
                    <div class="loading-spinner" id="opsLoadingSpinner" style="border-top: 3px solid #0ba360;"></div>
                    <span id="opsStatusText" style="color: #0ba360; font-weight: 600;">Waiting for files...</span>
                    <button id="clearOpsBtn" style="display:none;padding:10px 20px;background:#dc3545;color:white;border:none;border-radius:6px;font-weight:600;">🗑️ Clear Files</button>
                    <button id="clearOpsMetricsBtn" style="display:none;padding:10px 20px;background:#6c757d;color:white;border:none;border-radius:6px;font-weight:600;">🧹 Clear Metrics</button>
                </div>
            </div>

            <div id="opsContentContainer" style="display: none;">
                <div class="subtabs-container" style="padding: 0 30px; background: white; border-bottom: 2px solid #e9ecef; margin-bottom: 0;">
                    <button class="subtab-button active ops-subtab-btn" data-target="ops-bd-view">BD View</button>
                    <button class="subtab-button ops-subtab-btn" data-target="ops-exec-view">Executive View (POC)</button>
                    <button class="subtab-button ops-subtab-btn" data-target="ops-seller-view">Seller Breakdown</button>
                </div>
                <div style="display: flex; flex-wrap: wrap; gap: 20px; padding: 20px 30px; background: #f8f9fa; border-bottom: 1px solid #dee2e6; align-items:center;">
                    <div class="control-group"><label>Period:</label><select id="opsPeriodSelector"><option value="day">Day</option><option value="week">Week</option><option value="month">Month</option></select></div>
                    <div class="control-group"><label>View:</label><select id="opsViewSelector"><option value="GLOBAL">GLOBAL (All)</option><option value="LARGE">LARGE (ZX_EKART_LARGE)</option><option value="NON_LARGE">NON LARGE (ZX_EKART_NON_LARGE)</option></select></div>
                    <div class="control-group"><label>Zone:</label><select id="opsZoneFilter"><option value="ALL">All Zones</option></select></div>
                    <div class="control-group"><label>POC:</label><select id="opsPocFilter"><option value="ALL">All POCs</option></select></div>
                    <button id="btnExportOpsExcel" style="padding: 8px 16px; background: #1D6F42; color: white; border: none; border-radius: 6px; cursor: pointer; font-weight: bold; margin-left: auto;">📥 Export Excel</button>
                </div>

                <div id="ops-bd-view" class="ops-tab-content" style="display: block; padding: 20px;"><div class="table-container"><table id="opsBDTable"><thead style="background: linear-gradient(135deg, #0ba360 0%, #3cba92 100%);"><tr><th>Period</th><th>BD</th><th>POC</th><th>Net Manifested</th><th style="background: rgba(255,255,255,0.15);">D0 %</th><th style="background: rgba(255,255,255,0.15);">D1 % (Cum)</th><th style="background: rgba(255,255,255,0.15);">D2 % (Cum)</th><th style="background: rgba(255,255,255,0.15);">D3 % (Cum)</th><th>&gt; D3 %</th><th style="color: #ffebee;">Not Picked %</th></tr></thead><tbody></tbody></table></div></div>
                <div id="ops-exec-view" class="ops-tab-content" style="display: none; padding: 20px;"><div class="table-container"><table id="opsExecTable"><thead style="background: linear-gradient(135deg, #0ba360 0%, #3cba92 100%);"><tr><th>Period</th><th>POC</th><th>Net Manifested</th><th style="background: rgba(255,255,255,0.15);">D0 %</th><th style="background: rgba(255,255,255,0.15);">D1 % (Cum)</th><th style="background: rgba(255,255,255,0.15);">D2 % (Cum)</th><th style="background: rgba(255,255,255,0.15);">D3 % (Cum)</th><th>&gt; D3 %</th><th style="color: #ffebee;">Not Picked %</th></tr></thead><tbody></tbody></table></div></div>
                <div id="ops-seller-view" class="ops-tab-content" style="display: none; padding: 20px;"><div style="margin-bottom: 15px;"><input type="text" id="opsSellerSearchInput" placeholder="Search by Seller Email..." style="width: 100%; padding: 8px 15px; border: 1px solid #dee2e6; border-radius: 6px; font-size: 14px;"></div><div class="table-container"><table id="opsSellerTable"><thead style="background: linear-gradient(135deg, #0ba360 0%, #3cba92 100%);"><tr><th>Period</th><th>BD</th><th>Seller Email</th><th>Net Manifested</th><th style="background: rgba(255,255,255,0.15);">D0 %</th><th style="background: rgba(255,255,255,0.15);">D1 % (Cum)</th><th style="background: rgba(255,255,255,0.15);">D2 % (Cum)</th><th style="background: rgba(255,255,255,0.15);">D3 % (Cum)</th><th>&gt; D3 %</th><th style="color: #ffebee;">Not Picked %</th></tr></thead><tbody></tbody></table></div></div>
            </div>
            <div class="footer"><p>© 2026 FM Metrics System</p></div>
        </div>
    </div>

    <div id="rtoAppWrapper" style="display: none;">
        <div class="container">
            <div class="header" style="background: linear-gradient(135deg, #e53935 0%, #e35d5b 100%);">
                <h1>🔄 RTO Metrics Dashboard</h1>
                <p>Return to Origin Operations Overview</p>
            </div>
            <div class="upload-section">
                <div class="upload-container" style="gap: 30px;">
                    <div><input type="file" id="rtoMappingInput" accept=".xlsx,.xls,.csv" style="display:none;" /><label for="rtoMappingInput" class="file-input-label" style="background: linear-gradient(135deg, #e53935 0%, #e35d5b 100%);">📁 Upload ESA Mapping</label><div class="file-name" id="rtoMappingFileName">No mapping file selected</div></div>
                    <div><input type="file" id="rtoDataInput" accept=".xlsx,.xls,.csv" style="display:none;" /><label for="rtoDataInput" class="file-input-label" style="background: linear-gradient(135deg, #e53935 0%, #e35d5b 100%);">📁 Upload RTO Data File</label><div class="file-name" id="rtoDataFileName">No data file selected</div></div>
                    <button id="btnGenerateRto" style="padding: 10px 20px; background: #333; color: white; border: none; border-radius: 6px; height: 44px; margin-top: 5px; font-weight: bold;">Generate Report</button>
                    <div class="loading-spinner" id="rtoLoadingSpinner" style="border-top: 3px solid #e53935;"></div>
                    <span id="rtoStatusText" style="color: #e53935; font-weight: 600;">Waiting for files...</span>
                    <button id="clearRtoBtn" style="display:none;padding:10px 20px;background:#dc3545;color:white;border:none;border-radius:6px;font-weight:600;">🗑️ Clear Files</button>
                    <button id="clearRtoMetricsBtn" style="display:none;padding:10px 20px;background:#6c757d;color:white;border:none;border-radius:6px;font-weight:600;">🧹 Clear Metrics</button>
                </div>
            </div>

            <div id="rtoContentContainer" style="display: none;">
                <div style="display: flex; flex-wrap: wrap; gap: 20px; padding: 20px 30px; background: #f8f9fa; border-bottom: 1px solid #dee2e6; align-items:center;">
                    <div class="control-group"><label>Period:</label><select id="rtoPeriodSelector"><option value="day">Day</option><option value="week">Week</option><option value="month">Month</option></select></div>
                    <div class="control-group"><label>View:</label><select id="rtoViewSelector"><option value="GLOBAL">GLOBAL (All)</option><option value="LARGE">LARGE (ZX_EKART_LARGE)</option><option value="NON_LARGE">NON LARGE (ZX_EKART_NON_LARGE)</option></select></div>
                    <div class="control-group"><label>POC:</label><select id="rtoPocFilter"><option value="ALL">All POCs</option></select></div>
                    <button id="btnExportRtoExcel" style="padding: 8px 16px; background: #1D6F42; color: white; border: none; border-radius: 6px; cursor: pointer; font-weight: bold; margin-left: auto;">📥 Export Excel</button>
                </div>
                <div class="main-tabs-container">
                    <button class="main-tab-button rto-main-btn active" data-target="rto-performance-tab">RTO Performance</button>
                    <button class="main-tab-button rto-main-btn" data-target="rto-pendency-tab">RTO Pendency</button>
                </div>
                <div id="rto-performance-tab" class="rto-main-content" style="display: block;">
                    <div class="subtabs-container" style="padding: 0 30px; background: white; border-bottom: 2px solid #e9ecef; margin-bottom: 0;"><button class="subtab-button rto-sub-btn active" data-target="rto-perf-speed">RTO Speed</button><button class="subtab-button rto-sub-btn" data-target="rto-perf-slc">RTO SLC</button></div>
                    <div id="rto-perf-speed" class="rto-sub-content" style="display: block; padding: 20px;"><div class="table-container"><table id="rtoPerfSpeedTable"><thead><tr><th>Period</th><th>BD</th><th>POC</th><th>Total RTO Initiated</th><th>&le;10 days %</th><th>&le;15 days %</th><th>&le;20 days %</th><th>&le;30 days %</th><th>&gt;30 days %</th><th>Open %</th></tr></thead><tbody></tbody></table></div></div>
                    <div id="rto-perf-slc" class="rto-sub-content" style="display: none; padding: 20px;"><div class="table-container"><table id="rtoPerfSlcTable"><thead><tr><th>Period</th><th>BD</th><th>POC</th><th>Total RTO Initiated</th><th>&le;15 days %</th><th>&le;30 days %</th><th>&le;45 days %</th><th>&le;60 days %</th><th>&gt;60 days %</th></tr></thead><tbody></tbody></table></div></div>
                </div>
                <div id="rto-pendency-tab" class="rto-main-content" style="display: none;">
                    <div class="subtabs-container" style="padding: 0 30px; background: white; border-bottom: 2px solid #e9ecef; margin-bottom: 0;"><button class="subtab-button rto-sub-btn active" data-target="rto-pend-speed">RTO Speed</button><button class="subtab-button rto-sub-btn" data-target="rto-pend-slc">RTO SLC</button></div>
                    <div id="rto-pend-speed" class="rto-sub-content" style="display: block; padding: 20px;"><div class="table-container"><table id="rtoPendSpeedTable"><thead><tr><th>Period</th><th>BD</th><th>POC</th><th>Total RTO Initiated</th><th>0-10 days</th><th>11-15 days</th><th>16-30 days</th><th>31-45 days</th><th>46-60 days</th><th>&gt;60 days</th></tr></thead><tbody></tbody></table></div></div>
                    <div id="rto-pend-slc" class="rto-sub-content" style="display: none; padding: 20px;"><div class="table-container"><table id="rtoPendSlcTable"><thead><tr><th>Period</th><th>BD</th><th>POC</th><th>Total RTO Initiated</th><th>0-10 days</th><th>11-15 days</th><th>16-30 days</th><th>31-45 days</th><th>46-60 days</th><th>&gt;60 days</th></tr></thead><tbody></tbody></table></div></div>
                </div>
            </div>
            <div class="footer"><p>© 2026 RTO Metrics System</p></div>
        </div>
    </div>

    <div id="revenueAppWrapper" style="display: none;">
        <div class="container">
            <div class="header" style="background: linear-gradient(135deg, #f6d365 0%, #fda085 100%); color: #333;">
                <h1>💰 Revenue Dashboard</h1>
                <p>Daily Revenue & Target Tracking</p>
            </div>
            <div class="upload-section">
                <div class="upload-container" style="gap: 30px;">
                    <div><input type="file" id="revenueMappingInput" accept=".xlsx,.xls,.csv" style="display:none;" /><label for="revenueMappingInput" class="file-input-label" style="background: linear-gradient(135deg, #f6d365 0%, #fda085 100%); color: #333;">📁 Upload ESA Mapping</label><div class="file-name" id="revenueMappingFileName">No mapping file selected</div></div>
                    <div><input type="file" id="uploadRevMis" accept=".xlsx,.xls,.csv" style="display:none;" /><label for="uploadRevMis" class="file-input-label" style="background: linear-gradient(135deg, #f6d365 0%, #fda085 100%); color: #333;">📁 Upload Revenue MIS</label><div class="file-name" id="revMisFileName">No data file selected</div></div>
                    <div><input type="file" id="uploadWallet" accept=".xlsx,.xls,.csv" style="display:none;" /><label for="uploadWallet" class="file-input-label" style="background: linear-gradient(135deg, #f6d365 0%, #fda085 100%); color: #333;">📁 Upload Wallet Trans.</label><div class="file-name" id="walletFileName">No data file selected</div></div>
                    <button id="btnGenerateRevenue" style="padding: 10px 20px; background: #333; color: white; border: none; border-radius: 6px; height: 44px; margin-top: 5px; font-weight: bold;">Generate Report</button>
                    <div class="loading-spinner" id="revenueLoadingSpinner" style="border-top: 3px solid #fda085;"></div>
                    <span id="revenueStatusText" style="color: #fda085; font-weight: 600;"></span>
                    <button id="clearRevBtn" style="display:none;padding:10px 20px;background:#dc3545;color:white;border:none;border-radius:6px;font-weight:600;">🗑️ Clear Files</button>
                    <button id="clearRevMetricsBtn" style="display:none;padding:10px 20px;background:#6c757d;color:white;border:none;border-radius:6px;font-weight:600;">🧹 Clear Metrics</button>
                </div>
            </div>

            <div class="main-tabs-container" id="revMainTabsContainer">
                <button class="main-tab-button active" data-rev-tab="rev-daily-tab">Revenue View</button>
                <button class="main-tab-button" data-rev-tab="rev-bd-tab">BD View</button>
                <button class="main-tab-button" data-rev-tab="rev-zone-tab">Zone View</button>
                <button class="main-tab-button" data-rev-tab="rev-cycle-tab">Cycle Summary</button>
            </div>
            <div class="controls-section" id="revenueControls" style="display: none; background: #f8f9fa; padding: 15px 30px; border-bottom: 1px solid #dee2e6; margin-bottom: 0;">
                <div style="display: flex; align-items: center; width: 100%;">
                    <span class="view-selector-label" style="margin-right: 10px;">Select Cycle:</span>
                    <div class="ms-container" id="revenueCycleSelector" style="min-width: 260px;">
                        <div class="ms-header"><span id="revenueCycleSelector_text">All Cycles</span> ▾</div>
                        <div class="ms-dropdown" id="revenueCycleSelector_dropdown"></div>
                    </div>
                    <span style="margin-left:20px;font-size:12px;color:#999;font-style:italic;">💡 Press Enter after editing any input to recalculate</span>
                    <button id="btnExportRevenueDaily" style="padding: 8px 16px; background: #1D6F42; color: white; border: none; border-radius: 6px; cursor: pointer; font-weight: bold; margin-left: auto;">📥 Export Excel</button>
                </div>
            </div>

            <div id="rev-daily-tab" style="display: block; padding: 20px; overflow-x: auto;"><div class="table-container"><table id="revenueTable"><thead style="background: linear-gradient(135deg, #f6d365 0%, #fda085 100%);"><tr><th style="color: #333;">Pickup Date</th><th style="color: #333;">Day</th><th style="color: #333;">DRR</th><th style="color: #333;">Revenue (₹)</th><th style="color: #333;">RPS (₹)</th><th style="color: #333;">Wallet Recharge (₹)</th><th style="color: #333;">No of ESA</th><th style="color: #333;">Last Month Revenue Trend</th><th style="color: #333;">Target Revenue Trend</th></tr></thead><tbody id="revenueTableBody"></tbody></table></div></div>
            
            <div id="rev-bd-tab" style="display: none; padding: 20px; overflow-x: auto;">
                <div class="subtabs-container" style="background: white; border-bottom: 2px solid #e9ecef; margin-bottom: 20px; padding: 0;"><button class="subtab-button active" id="btn-rev-bd-summary">BD Summary</button><button class="subtab-button" id="btn-rev-bd-seller">Seller Breakdown</button></div>
                <div id="rev-bd-summary-view" style="display: block;">
                    <div style="margin-bottom: 15px; display: flex; align-items: center; background: #f8f9fa; padding: 10px 20px; border-radius: 6px; border: 1px solid #dee2e6; gap: 20px; flex-wrap: wrap;">
                        <div style="display: flex; align-items: center;"><span class="view-selector-label" style="margin-right: 10px;">Filter Zone:</span><div class="ms-container" id="revBdSummaryZoneFilter"><div class="ms-header"><span id="revBdSummaryZoneFilter_text">All Zones</span> ▾</div><div class="ms-dropdown" id="revBdSummaryZoneFilter_dropdown"></div></div></div>
                        <div style="display: flex; align-items: center;"><span class="view-selector-label" style="margin-right: 10px;">Period Breakdown:</span><select id="revBdSummaryPeriod"><option value="day">Day</option><option value="week">Week</option><option value="month">Month</option></select></div>
                        <button id="btnExportRevBdSummary" style="padding: 8px 16px; background: #1D6F42; color: white; border: none; border-radius: 6px; cursor: pointer; font-weight: bold; margin-left: auto;">📥 Export Excel</button>
                    </div>
                    <div class="table-container"><table id="revBdTable"><thead id="revBdTableHead" style="background: linear-gradient(135deg, #f6d365 0%, #fda085 100%);"></thead><tbody id="revBdTableBody"></tbody></table></div>
                </div>
                <div id="rev-bd-seller-view" style="display: none;">
                    <div style="margin-bottom: 15px; display: flex; align-items: center; background: #f8f9fa; padding: 10px 20px; border-radius: 6px; border: 1px solid #dee2e6; gap: 20px; flex-wrap: wrap;">
                        <div style="display: flex; align-items: center;"><span class="view-selector-label" style="margin-right: 10px;">Period Breakdown:</span><select id="revSellerPeriod"><option value="day">Day</option><option value="week">Week</option><option value="month">Month</option></select></div>
                        <div style="display: flex; align-items: center;"><span class="view-selector-label" style="margin-right: 10px;">Filter Zone:</span><div class="ms-container" id="revSellerZoneFilter"><div class="ms-header"><span id="revSellerZoneFilter_text">All Zones</span> ▾</div><div class="ms-dropdown" id="revSellerZoneFilter_dropdown"></div></div></div>
                        <div style="display: flex; align-items: center;"><span class="view-selector-label" style="margin-right: 10px;">Filter BD:</span><div class="ms-container" id="revSellerBdFilter"><div class="ms-header"><span id="revSellerBdFilter_text">All BDs</span> ▾</div><div class="ms-dropdown" id="revSellerBdFilter_dropdown"></div></div></div>
                        <div style="display: flex; align-items: center; flex: 1; min-width: 200px;"><input type="text" id="revSellerSearch" placeholder="Search by Seller Email..." style="width: 100%; padding: 8px 15px; border: 1px solid #dee2e6; border-radius: 6px; font-size: 14px;"></div>
                        <button id="btnExportRevSeller" style="padding: 8px 16px; background: #1D6F42; color: white; border: none; border-radius: 6px; cursor: pointer; font-weight: bold;">📥 Export Excel</button>
                    </div>
                    <div class="table-container"><table id="revSellerTable"><thead id="revSellerTableHead" style="background: linear-gradient(135deg, #f6d365 0%, #fda085 100%);"></thead><tbody id="revSellerTableBody"></tbody></table></div>
                </div>
            </div>

            <div id="rev-zone-tab" style="display: none; padding: 20px; overflow-x: auto;">
                <div style="margin-bottom: 15px; display: flex; align-items: center; background: #f8f9fa; padding: 10px 20px; border-radius: 6px; border: 1px solid #dee2e6; gap: 20px; flex-wrap: wrap;">
                    <div style="display: flex; align-items: center;"><span class="view-selector-label" style="margin-right: 10px;">Period Breakdown:</span><select id="revZonePeriodSelect"><option value="day">Day</option><option value="week">Week</option><option value="month">Month</option></select></div>
                    <button id="btnExportRevZone" style="padding: 8px 16px; background: #1D6F42; color: white; border: none; border-radius: 6px; cursor: pointer; font-weight: bold; margin-left: auto;">📥 Export Excel</button>
                </div>
                <div class="table-container"><table id="revZoneTable"><thead id="revZoneTableHead" style="background: linear-gradient(135deg, #f6d365 0%, #fda085 100%);"></thead><tbody id="revZoneTableBody"></tbody></table></div>
            </div>

            <div id="rev-cycle-tab" style="display: none; padding: 20px; overflow-x: auto;">
                <div style="margin-bottom: 15px; display: flex; align-items: center; background: #f8f9fa; padding: 10px 20px; border-radius: 6px; border: 1px solid #dee2e6; gap: 20px; justify-content: space-between; flex-wrap: wrap;">
                    <div style="display: flex; align-items: center;"><span class="view-selector-label" style="margin-right: 10px;">Filter by Zone:</span><div class="ms-container" id="revCycleZoneFilter"><div class="ms-header"><span id="revCycleZoneFilter_text">All Zones</span> ▾</div><div class="ms-dropdown" id="revCycleZoneFilter_dropdown"></div></div></div>
                    <button id="btnExportCycleExcel" style="padding: 8px 16px; background: #1D6F42; color: white; border: none; border-radius: 6px; cursor: pointer; font-weight: bold;">📥 Export Excel</button>
                </div>
                <div class="table-container"><table id="revCycleTable"><thead id="revCycleTableHead" style="background: linear-gradient(135deg, #f6d365 0%, #fda085 100%);"></thead><tbody id="revCycleTableBody"></tbody></table></div>
            </div>
            <div class="footer"><p>© 2026 Revenue Management System</p></div>
        </div>
    </div>

    <script nonce="NONCE_PLACEHOLDER">
        async function initAuth() { try { const res = await fetch('/api/me', { credentials: 'include' }); if (!res.ok) { redirectToLogin('Session expired.'); return; } const user = await res.json(); window.currentUserRole = user.role; window.currentUsername = user.name || user.email; window.currentUserId = user.id; const userInfoEl = document.getElementById('userInfo'); if (userInfoEl) userInfoEl.textContent = '👤 ' + (user.name || user.email) + ' (' + user.role + ')'; if (user.role === 'admin') { document.getElementById('navAdminPanel').style.display = 'block'; } document.getElementById('navAdminPanel').addEventListener('click', switchToAdminPanel); document.getElementById('navProfile').addEventListener('click', switchToProfile); document.getElementById('logoutBtn').addEventListener('click', logout); setTimeout(() => { loadSavedEscalationMetrics(); loadSavedRevenueMetrics(); loadSavedOpsMetrics(); loadSavedRtoMetrics(); }, 100); } catch(e) { redirectToLogin('Network error.'); } }
        function redirectToLogin(msg) { if (msg) sessionStorage.setItem('loginMessage', msg); window.location.href = '/login'; }
        function startSessionChecker() { setInterval(async function() { try { const res = await fetch('/api/me', { credentials: 'include' }); if (!res.ok) redirectToLogin('Your session has expired.'); } catch(e) { redirectToLogin('Connection lost.'); } }, 5 * 60 * 1000); }
        async function logout() { try { await fetch('/api/auth/logout', { method: 'POST', credentials: 'include' }); } catch(e) {} redirectToLogin('You have been logged out.'); }
        initAuth();

        function hideAllViews() { ['escalationAppWrapper','opsAppWrapper','rtoAppWrapper','revenueAppWrapper','adminPanelWrapper','profileWrapper'].forEach(id => { const el = document.getElementById(id); if (el) el.style.display = 'none'; }); ['navEscalation','navOps','navRto','navRevenue','navAdminPanel','navProfile'].forEach(id => { const el = document.getElementById(id); if (el) el.classList.remove('active'); }); }
        function switchAppDashboard(app) { hideAllViews(); var map = { escalation: { nav: 'navEscalation', wrap: 'escalationAppWrapper' }, ops: { nav: 'navOps', wrap: 'opsAppWrapper' }, rto: { nav: 'navRto', wrap: 'rtoAppWrapper' }, revenue: { nav: 'navRevenue', wrap: 'revenueAppWrapper' } }; if (map[app]) { document.getElementById(map[app].nav).classList.add('active'); document.getElementById(map[app].wrap).style.display = 'block'; } }
        function switchToAdminPanel() { hideAllViews(); document.getElementById('navAdminPanel').classList.add('active'); document.getElementById('adminPanelWrapper').style.display = 'block'; loadAdminPanel(); }
        function switchToProfile() { hideAllViews(); document.getElementById('navProfile').classList.add('active'); document.getElementById('profileWrapper').style.display = 'block'; loadProfile(); }

        let globalEsaMapping = null;
        async function handleSharedMappingUpload(event) {
            const file = event.target.files[0]; if (!file) return;
            document.getElementById('opsMappingFileName').textContent = file.name;
            document.getElementById('rtoMappingFileName').textContent = file.name;
            document.getElementById('revenueMappingFileName').textContent = truncateFileName(file.name);
            try {
                const formData = new FormData(); formData.append('file', file); formData.append('dashboard', 'mapping');
                const uploadRes = await fetch('/api/files/upload', { method: 'POST', body: formData, credentials: 'include' });
                const uploadData = await uploadRes.json();
                const fileRes = await fetch('/api/files/file/' + uploadData.fileId, { credentials: 'include' });
                const fileData = await fileRes.json();
                const binaryStr = atob(fileData.data); const bytes = new Uint8Array(binaryStr.length);
                for (let i = 0; i < binaryStr.length; i++) bytes[i] = binaryStr.charCodeAt(i);
                const workbook = window.XLSX.read(bytes, {type: 'array'});
                const mapJson = sanitizeData(window.XLSX.utils.sheet_to_json(workbook.Sheets[workbook.SheetNames[0]], {raw: false}));
                globalEsaMapping = {};
                mapJson.forEach(row => {
                    const emailKey = String(row['Seller Email'] || '').trim().toLowerCase(), bd = String(row['Sales Email (SM)'] || '').trim(), poc = String(row['CRE Mapped (AM)'] || '').trim(), zone = String(row['Zone'] || '').trim();
                    if (emailKey && bd) globalEsaMapping[emailKey] = { bd, poc, zone };
                });
            } catch(err) { alert('Upload failed: ' + err.message); }
        }

        let globalData = null, rawData = null, currentView = 'global', processedMonths = [], charts = {}, businessHolidays = [];
        function loadHolidaysFromStorage() { const stored = localStorage.getItem('businessHolidays'); businessHolidays = stored ? JSON.parse(stored) : []; renderHolidayList(); }
        function saveHolidaysToStorage() { localStorage.setItem('businessHolidays', JSON.stringify(businessHolidays)); }
        let selectedExecutives = [], allUniqueExecutives = [];
        function loadFilterStateFromStorage() { const stored = localStorage.getItem('selectedExecutives'); selectedExecutives = stored ? JSON.parse(stored) : []; }
        function saveFilterStateToStorage() { localStorage.setItem('selectedExecutives', JSON.stringify(selectedExecutives)); }

        function initializeExecutiveFilter() { if (!globalData) return; allUniqueExecutives = [...new Set(globalData.map(r => r.assignedTo))].sort(); if (selectedExecutives.length === 0) { selectedExecutives = [...allUniqueExecutives]; saveFilterStateToStorage(); } renderExecutiveCheckboxes(); }
        function renderExecutiveCheckboxes() { document.getElementById('executiveCheckboxList').innerHTML = allUniqueExecutives.map(exec => `<div class="checkbox-item"><input type="checkbox" id="exec_${exec}" value="${exec}" ${selectedExecutives.includes(exec) ? 'checked' : ''} /><label for="exec_${exec}">${exec}</label></div>`).join(''); }
        function updateSelectedExecutives() { selectedExecutives = Array.from(document.querySelectorAll('.checkbox-item input[type="checkbox"]:checked')).map(cb => cb.value); saveFilterStateToStorage(); updateExecutivePerformanceTab(); updateExecutiveIssueTab(); updateExecutiveResponseTab(); updateExecutiveClosureTab(); updateExecutiveAgingTab(); }
        function filterExecutiveSearch() { const searchTerm = document.getElementById('executiveSearchBar').value.toLowerCase(); document.querySelectorAll('.checkbox-item').forEach(item => { const label = item.querySelector('label').textContent.toLowerCase(); item.style.display = label.includes(searchTerm) ? 'flex' : 'none'; }); }
        function selectAllExecutives() { selectedExecutives = [...allUniqueExecutives]; saveFilterStateToStorage(); renderExecutiveCheckboxes(); updateExecutivePerformanceTab(); updateExecutiveIssueTab(); updateExecutiveResponseTab(); updateExecutiveClosureTab(); updateExecutiveAgingTab(); }
        function clearAllExecutives() { selectedExecutives = []; saveFilterStateToStorage(); renderExecutiveCheckboxes(); updateExecutivePerformanceTab(); updateExecutiveIssueTab(); updateExecutiveResponseTab(); updateExecutiveClosureTab(); updateExecutiveAgingTab(); }

        function recalculateBusinessHoursForAllData() { if (!globalData) return; globalData.forEach(row => { row.responseHours = (row.escalationDate && row.responseDate) ? calculateBusinessHours(row.escalationDate, row.responseDate) : null; row.closureHours = (row.escalationDate && row.closureDate) ? calculateBusinessHours(row.escalationDate, row.closureDate) : null; }); }
        function addHoliday() { const dateInput = document.getElementById('holidayInput'); const dateStr = dateInput.value; if (!dateStr) return alert('Select date'); if (new Date(dateStr + 'T00:00:00Z').getUTCDay() === 0) return alert('Sundays are auto-excluded'); if (businessHolidays.includes(dateStr)) return alert('Exists'); businessHolidays.push(dateStr); businessHolidays.sort(); saveHolidaysToStorage(); dateInput.value = ''; renderHolidayList(); recalculateBusinessHoursForAllData(); if (globalData) updateAllTabs(); }
        function removeHoliday(dateStr) { businessHolidays = businessHolidays.filter(d => d !== dateStr); saveHolidaysToStorage(); renderHolidayList(); recalculateBusinessHoursForAllData(); if (globalData) updateAllTabs(); }
        function resetAllHolidays() { if (confirm('Clear holidays?')) { businessHolidays = []; saveHolidaysToStorage(); renderHolidayList(); recalculateBusinessHoursForAllData(); if (globalData) updateAllTabs(); } }
        function renderHolidayList() { const listDiv = document.getElementById('holidayList'); if (businessHolidays.length === 0) { listDiv.innerHTML = '<p style="color: #999; font-size: 12px;">No holidays added</p>'; return; } listDiv.innerHTML = businessHolidays.map(date => `<div class="holiday-tag"><span>${new Date(date).toLocaleDateString()}</span><button class="holiday-remove-btn" data-date="${date}">\u00d7</button></div>`).join(''); }

        function initializeApp() { loadHolidaysFromStorage(); loadFilterStateFromStorage(); document.getElementById('fileInput').addEventListener('change', handleSecureFileUpload); document.querySelectorAll('#escalationAppWrapper .main-tab-button').forEach(b => b.addEventListener('click', function() { switchMainTab(this.getAttribute('data-main-tab')); })); document.querySelectorAll('#escalationAppWrapper .subtab-button').forEach(b => b.addEventListener('click', function() { switchSubtab(this.getAttribute('data-subtab')); })); }
        document.addEventListener('DOMContentLoaded', initializeApp);

        async function handleSecureFileUpload(e) {
            const file = e.target.files[0]; if (!file) return;
            document.getElementById('fileName').textContent = file.name;
            document.getElementById('loadingSpinner').style.display = 'inline-block';
            document.getElementById('statusText').textContent = 'Uploading securely...';
            try {
                const formData = new FormData(); formData.append('file', file); formData.append('dashboard', 'escalation');
                const uploadRes = await fetch('/api/files/upload', { method: 'POST', body: formData, credentials: 'include' });
                const uploadData = await uploadRes.json();
                const fileRes = await fetch('/api/files/file/' + uploadData.fileId, { credentials: 'include' });
                const fileData = await fileRes.json();
                const binaryStr = atob(fileData.data); const bytes = new Uint8Array(binaryStr.length);
                for (let i = 0; i < binaryStr.length; i++) bytes[i] = binaryStr.charCodeAt(i);
                const workbook = window.XLSX.read(bytes, { type: 'array' });
                rawData = sanitizeData(window.XLSX.utils.sheet_to_json(workbook.Sheets[workbook.SheetNames[0]]));
                processData(rawData); initializeExecutiveFilter();

                document.getElementById('viewSelectorContainer').style.display = 'flex';
                document.getElementById('mainTabsContainer').style.display = 'flex';
                document.getElementById('overall-tab').style.display = 'block';
                document.getElementById('clearButton').style.display = 'inline-block';
                document.getElementById('holidaySection').style.display = 'block';
                document.getElementById('loadingSpinner').style.display = 'none';
                document.getElementById('statusText').textContent = '✓ File loaded successfully';

                if (window.currentUserRole === 'admin') {
                    await fetch('/api/files/metrics/escalation', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ rawData }) });
                    document.getElementById('clearEscalationMetricsBtn').style.display = 'inline-block';
                }
                updateOverallTab(); updateExecutivePerformanceTab(); updateExecutiveIssueTab();
            } catch (error) { document.getElementById('loadingSpinner').style.display = 'none'; alert(error.message); }
        }

        function processData(rawData) {
            let viewFilteredData = rawData;
            if (currentView === 'internal') viewFilteredData = rawData.filter(r => String(r['Created By']||'').trim().toUpperCase() === 'EKART');
            else if (currentView === 'external') viewFilteredData = rawData.filter(r => String(r['Created By']||'').trim().toUpperCase() !== 'EKART');

            globalData = viewFilteredData.map(row => {
                const esDate = parseDate(row['Escalation Date']), rDate = parseDate(row['AM FR DateTime']), cDate = parseDate(row['Escalation Closure Date']);
                return {
                    originalRow: row, escalationId: row['Escalation ID'], assignedTo: row['Assigned to'] || 'Unknown',
                    issueType: row['Issue Type'] || 'Unknown', escalationDate: esDate, responseDate: rDate, closureDate: cDate,
                    status: String(row['AM Escalation ID Status']||'').includes('Closed') ? 'Closed' : 'Open',
                    responseHours: (esDate && rDate) ? calculateBusinessHours(esDate, rDate) : null,
                    closureHours: (esDate && cDate) ? calculateBusinessHours(esDate, cDate) : null,
                    comments: row['Latest AM Comment'] || ''
                };
            }).filter(r => r.escalationDate);
            const monthSet = new Set(); globalData.forEach(r => monthSet.add(getMonthKey(r.escalationDate))); processedMonths = Array.from(monthSet).sort();
        }

        function isResponseLessThan3HrsWithRule(esDate, rDate) { if (!esDate || !rDate) return false; if (esDate.getHours() >= 18) { const nextDay = getNextBusinessDay(esDate); const deadline = new Date(nextDay); deadline.setHours(13,0,0,0); return rDate <= deadline; } return calculateBusinessHours(esDate, rDate) <= 3; }
        function parseDate(dStr) { if (!dStr) return null; let d = (typeof dStr === 'number') ? new Date((dStr - 25569) * 86400 * 1000) : new Date(dStr); return isNaN(d.getTime()) ? null : d; }
        function getMonthKey(d) { return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`; }
        function getWeekKey(d) { const start = new Date(d.getFullYear(), 0, 1); return `${d.getFullYear()}-W${String(Math.ceil(((d - start) / 86400000 + start.getDay() + 1) / 7)).padStart(2, '0')}`; }
        function getDayKey(d) { return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; }
        function categorizeResponseTime(h) { if (h === null) return null; if (h <= 3) return 'lt3'; if (h <= 24) return 'lt24'; if (h <= 48) return '24-48'; if (h <= 72) return '48-72'; return 'gt72'; }

        function updateOverallTab() {
            if (!globalData) return; const period = document.getElementById('overallPeriod').value, getKey = period === 'month' ? getMonthKey : getWeekKey, pData = {};
            globalData.forEach(r => { const k = getKey(r.escalationDate); if (!pData[k]) pData[k] = []; pData[k].push(r); });
            const tableData = Object.keys(pData).sort().map(k => {
                const d = pData[k], t = d.length, c = d.filter(r => r.status === 'Closed');
                return {
                    period: k, totalTickets: t, responseLt3: d.filter(r => isResponseLessThan3HrsWithRule(r.escalationDate, r.responseDate)).length,
                    responseLt24: d.filter(r => { const cat = categorizeResponseTime(r.responseHours); return cat === 'lt3' || cat === 'lt24'; }).length,
                    response24_48: d.filter(r => r.responseHours !== null && r.responseHours < 48).length, response48_72: d.filter(r => r.responseHours !== null && r.responseHours < 72).length, responseGt72: d.filter(r => categorizeResponseTime(r.responseHours) === 'gt72').length, noResponse: d.filter(r => !r.responseDate).length, totalClosed: c.length, totalOpen: d.filter(r => r.status === 'Open').length,
                    closed0_24: c.filter(r => r.closureHours !== null && r.closureHours <= 24).length, closed24_48: c.filter(r => r.closureHours !== null && r.closureHours <= 48).length, closed48_72: c.filter(r => r.closureHours !== null && r.closureHours <= 72).length, closedLte72: c.filter(r => r.closureHours !== null && r.closureHours <= 72).length, closedGt72: c.filter(r => r.closureHours !== null && r.closureHours > 72).length
                };
            });
            document.querySelector('#overallTable tbody').innerHTML = tableData.map(r => `<tr><td>${r.period}</td><td>${r.totalTickets}</td><td>${(r.totalTickets>0?r.responseLt3/r.totalTickets*100:0).toFixed(1)}%</td><td>${(r.totalTickets>0?r.responseLt24/r.totalTickets*100:0).toFixed(1)}%</td><td>${(r.totalTickets>0?r.response24_48/r.totalTickets*100:0).toFixed(1)}%</td><td>${(r.totalTickets>0?r.response48_72/r.totalTickets*100:0).toFixed(1)}%</td><td>${(r.totalTickets>0?r.responseGt72/r.totalTickets*100:0).toFixed(1)}%</td><td>${(r.totalTickets>0?r.noResponse/r.totalTickets*100:0).toFixed(1)}%</td><td>${r.totalClosed}</td><td>${(r.totalClosed>0?r.closed0_24/r.totalClosed*100:0).toFixed(1)}%</td><td>${(r.totalClosed>0?r.closed24_48/r.totalClosed*100:0).toFixed(1)}%</td><td>${(r.totalClosed>0?r.closed48_72/r.totalClosed*100:0).toFixed(1)}%</td><td>${(r.totalClosed>0?r.closedLte72/r.totalClosed*100:0).toFixed(1)}%</td><td>${(r.totalClosed>0?r.closedGt72/r.totalClosed*100:0).toFixed(1)}%</td><td>${r.totalOpen}</td></tr>`).join('');
            renderOverallResponseChart(tableData); renderOverallClosureChart(tableData);
        }
        function renderOverallResponseChart(d) { if (charts.overallResponseChart) charts.overallResponseChart.destroy(); charts.overallResponseChart = new Chart(document.getElementById('overallResponseChart').getContext('2d'), { type: 'bar', data: { labels: d.map(r => r.period), datasets: [{ label: 'Response < 3 Hrs %', data: d.map(r => (r.totalTickets>0?r.responseLt3/r.totalTickets*100:0)), backgroundColor: 'rgba(44,160,44,0.8)' }, { label: 'Response < 24 Hrs %', data: d.map(r => (r.totalTickets>0?r.responseLt24/r.totalTickets*100:0)), backgroundColor: 'rgba(255,127,14,0.8)' }] }, options: { responsive: true, maintainAspectRatio: false } }); }
        function renderOverallClosureChart(d) { if (charts.overallClosureChart) charts.overallClosureChart.destroy(); charts.overallClosureChart = new Chart(document.getElementById('overallClosureChart').getContext('2d'), { type: 'bar', data: { labels: d.map(r => r.period), datasets: [{ label: 'Closed 0-24 Hrs %', data: d.map(r => (r.totalClosed>0?r.closed0_24/r.totalClosed*100:0)), backgroundColor: 'rgba(44,160,44,0.8)' }, { label: 'Closed > 72 Hrs %', data: d.map(r => (r.totalClosed>0?r.closedGt72/r.totalClosed*100:0)), backgroundColor: 'rgba(214,39,40,0.8)' }] }, options: { responsive: true, maintainAspectRatio: false, scales: { x: { stacked: true }, y: { stacked: true } } } }); }

        function updateExecutivePerformanceTab() {
            if (!globalData) return; let execs = [...new Set(globalData.map(r => r.assignedTo))].sort(); if (selectedExecutives.length > 0) execs = execs.filter(e => selectedExecutives.includes(e));
            const head = document.querySelector('#execPerformanceTable thead tr'); head.innerHTML = '<th>Executive</th>'; processedMonths.forEach(m => head.innerHTML += `<th>${m}<br><span style="font-size:11px;">(Tickets / Quality %)</span></th>`);
            document.querySelector('#execPerformanceTable tbody').innerHTML = execs.map(e => {
                let html = `<tr><td style="text-align:left;font-weight:bold;">${e}</td>`;
                processedMonths.forEach(m => {
                    const d = globalData.filter(r => r.assignedTo === e && getMonthKey(r.escalationDate) === m), t = d.length, q = t > 0 ? (d.filter(r => r.comments.trim().length > 0).length / t * 100).toFixed(1) : 0;
                    html += `<td><div>${t}</div><div class="percentage-cell ${q>90?'good':q>70?'ok':'poor'}" style="margin-top:5px;padding:5px;">${q}%</div></td>`;
                });
                return html + '</tr>';
            }).join('');
        }

        function updateExecutiveIssueTab() {
            if (!globalData) return; const period = document.getElementById('execIssuePeriod').value, getKey = { 'month': getMonthKey, 'week': getWeekKey, 'day': getDayKey }[period];
            let execs = [...new Set(globalData.map(r => r.assignedTo))].sort(); if (selectedExecutives.length > 0) execs = execs.filter(e => selectedExecutives.includes(e));
            const byPeriod = {};
            globalData.forEach(r => {
                if (!execs.includes(r.assignedTo)) return; const pk = getKey(r.escalationDate), it = r.issueType || 'Unknown', ex = r.assignedTo;
                if (!byPeriod[pk]) byPeriod[pk] = {}; if (!byPeriod[pk][it]) byPeriod[pk][it] = {}; if (!byPeriod[pk][it][ex]) byPeriod[pk][it][ex] = { total: 0, responded: 0, noResponse: 0, closed: 0, open: 0 };
                const m = byPeriod[pk][it][ex]; m.total++; if (r.responseDate) m.responded++; else m.noResponse++; if (r.status === 'Closed') m.closed++; else m.open++;
            });
            const tData = [];
            Object.keys(byPeriod).sort().forEach(pk => { Object.keys(byPeriod[pk]).sort().forEach(it => { Object.keys(byPeriod[pk][it]).sort().forEach((ex, idx) => { const m = byPeriod[pk][it][ex]; tData.push({ period: pk, issueType: it, executive: ex, isFirstOfIssue: idx === 0, total: m.total, respondedPct: (m.total>0?m.responded/m.total*100:0).toFixed(1), noResponsePct: (m.total>0?m.noResponse/m.total*100:0).toFixed(1), closedPct: (m.total>0?m.closed/m.total*100:0).toFixed(1), openPct: (m.total>0?m.open/m.total*100:0).toFixed(1) }); }); }); });
            document.querySelector('#execIssueTable tbody').innerHTML = tData.map(r => `<tr class="${r.isFirstOfIssue?'executive-divider':''}"><td>${r.period}</td><td style="text-align:left;font-weight:${r.isFirstOfIssue?'bold':'normal'};">${r.issueType}</td><td style="text-align:left;font-weight:600;">${r.executive}</td><td>${r.total}</td><td style="background:#e8f5e9;">${r.respondedPct}%</td><td style="background:#ffebee;">${r.noResponsePct}%</td><td>${r.closedPct}%</td><td>${r.openPct}%</td></tr>`).join('');
        }

        function updateExecutiveResponseTab() {
            if (!globalData) return; const period = document.getElementById('responsePeriod').value, getKey = { 'month': getMonthKey, 'week': getWeekKey, 'day': getDayKey }[period];
            let execs = [...new Set(globalData.map(r => r.assignedTo))].sort(); if (selectedExecutives.length > 0) execs = execs.filter(e => selectedExecutives.includes(e));
            const tData = [];
            execs.forEach(ex => {
                const dByP = {}; globalData.filter(r => r.assignedTo === ex).forEach(r => { const pk = getKey(r.escalationDate); if (!dByP[pk]) dByP[pk] = []; dByP[pk].push(r); });
                Object.keys(dByP).sort().forEach(pk => {
                    const data = dByP[pk], t = data.length;
                    tData.push({ executive: ex, period: pk, totalTickets: t, responseLt3: data.filter(r => isResponseLessThan3HrsWithRule(r.escalationDate, r.responseDate)).length, responseLt24: data.filter(r => { const cat = categorizeResponseTime(r.responseHours); return cat === 'lt3' || cat === 'lt24'; }).length, response24_48: data.filter(r => r.responseHours !== null && r.responseHours < 48).length, response48_72: data.filter(r => r.responseHours !== null && r.responseHours < 72).length, responseGt72: data.filter(r => categorizeResponseTime(r.responseHours) === 'gt72').length, noResponse: data.filter(r => !r.responseDate).length });
                });
            });
            document.querySelector('#execResponseTable tbody').innerHTML = tData.map((r, idx) => { const isNew = idx === 0 || tData[idx-1].executive !== r.executive; return `<tr class="${isNew?'executive-divider':''}"><td>${r.executive}</td><td>${r.period}</td><td>${r.totalTickets}</td><td> ${(r.totalTickets>0?r.responseLt3/r.totalTickets*100:0).toFixed(1)}%</td><td> ${(r.totalTickets>0?r.responseLt24/r.totalTickets*100:0).toFixed(1)}%</td><td> ${(r.totalTickets>0?r.response24_48/r.totalTickets*100:0).toFixed(1)}%</td><td> ${(r.totalTickets>0?r.response48_72/r.totalTickets*100:0).toFixed(1)}%</td><td> ${(r.totalTickets>0?r.responseGt72/r.totalTickets*100:0).toFixed(1)}%</td><td> ${(r.totalTickets>0?r.noResponse/r.totalTickets*100:0).toFixed(1)}%</td></tr>`; }).join('');
            renderExecutiveResponseChart(tData);
        }
        function renderExecutiveResponseChart(d) { if (charts.execResponseChart) charts.execResponseChart.destroy(); const periods = [...new Set(d.map(r => r.period))], execs = [...new Set(d.map(r => r.executive))]; charts.execResponseChart = new Chart(document.getElementById('execResponseChart').getContext('2d'), { type: 'bar', data: { labels: periods, datasets: [{ label: 'Response < 3 Hrs %', data: periods.map(p => execs.reduce((sum, e) => { const r = d.find(x => x.executive === e && x.period === p); return r ? sum + (r.responseLt3/r.totalTickets*100) : sum; }, 0) / execs.length), backgroundColor: 'rgba(44,160,44,0.8)' }] }, options: { responsive: true, maintainAspectRatio: false } }); }

        function updateExecutiveClosureTab() {
            if (!globalData) return; const period = document.getElementById('closurePeriod').value, getKey = { 'month': getMonthKey, 'week': getWeekKey, 'day': getDayKey }[period];
            let execs = [...new Set(globalData.map(r => r.assignedTo))].sort(); if (selectedExecutives.length > 0) execs = execs.filter(e => selectedExecutives.includes(e));
            const tData = [];
            execs.forEach(ex => {
                const dByP = {}; globalData.filter(r => r.assignedTo === ex).forEach(r => { const pk = getKey(r.escalationDate); if (!dByP[pk]) dByP[pk] = []; dByP[pk].push(r); });
                Object.keys(dByP).sort().forEach(pk => {
                    const data = dByP[pk], cl = data.filter(r => r.status === 'Closed');
                    tData.push({ executive: ex, period: pk, totalTickets: data.length, closedLt24: cl.filter(r => r.closureHours !== null && r.closureHours <= 24).length, closed24_48: cl.filter(r => r.closureHours !== null && r.closureHours <= 48).length, closed48_72: cl.filter(r => r.closureHours !== null && r.closureHours <= 72).length, closedLte72: cl.filter(r => r.closureHours !== null && r.closureHours <= 72).length, closedGt72: cl.filter(r => r.closureHours !== null && r.closureHours > 72).length, stillOpen: data.filter(r => r.status === 'Open').length });
                });
            });
            document.querySelector('#execClosureTable tbody').innerHTML = tData.map((r, idx) => { const isNew = idx === 0 || tData[idx-1].executive !== r.executive; return `<tr class="${isNew?'executive-divider':''}"><td>${r.executive}</td><td>${r.period}</td><td>${r.totalTickets}</td><td> ${(r.totalTickets>0?r.closedLt24/r.totalTickets*100:0).toFixed(1)}%</td><td> ${(r.totalTickets>0?r.closed24_48/r.totalTickets*100:0).toFixed(1)}%</td><td> ${(r.totalTickets>0?r.closedLte72/r.totalTickets*100:0).toFixed(1)}%</td><td> ${(r.totalTickets>0?r.closedGt72/r.totalTickets*100:0).toFixed(1)}%</td><td> ${(r.totalTickets>0?r.stillOpen/r.totalTickets*100:0).toFixed(1)}%</td></tr>`; }).join('');
            renderExecutiveClosureChart(tData);
        }
        function renderExecutiveClosureChart(d) { if (charts.execClosureChart) charts.execClosureChart.destroy(); const periods = [...new Set(d.map(r => r.period))], execs = [...new Set(d.map(r => r.executive))]; charts.execClosureChart = new Chart(document.getElementById('execClosureChart').getContext('2d'), { type: 'bar', data: { labels: periods, datasets: [{ label: 'Closed 0-24 Hrs %', data: periods.map(p => execs.reduce((sum, e) => { const r = d.find(x => x.executive === e && x.period === p); return r ? sum + (r.closedLt24/r.totalTickets*100) : sum; }, 0) / execs.length), backgroundColor: 'rgba(44,160,44,0.8)' }] }, options: { responsive: true, maintainAspectRatio: false } }); }

        function updateExecutiveAgingTab() {
            if (!globalData) return; let execs = [...new Set(globalData.map(r => r.assignedTo))].sort(); if (selectedExecutives.length > 0) execs = execs.filter(e => selectedExecutives.includes(e));
            const tData = [], openTickets = globalData.filter(r => r.status === 'Open' && execs.includes(r.assignedTo)), byIssueType = {};
            openTickets.forEach(r => {
                const it = r.issueType || 'Unknown', ex = r.assignedTo; let ag = parseInt(r.originalRow['Escalation Aging'], 10); if (isNaN(ag)) ag = 0;
                if (!byIssueType[it]) byIssueType[it] = {}; if (!byIssueType[it][ex]) byIssueType[it][ex] = { total: 0, days: { 0:0,1:0,2:0,3:0,4:0,5:0,6:0,7:0,8:0,9:0,10:0,gt10:0 } };
                const m = byIssueType[it][ex]; m.total++; if (ag > 10) m.days.gt10++; else if (ag >= 0 && ag <= 10) m.days[ag]++; else m.days[0]++;
            });
            Object.keys(byIssueType).sort().forEach(it => { Object.keys(byIssueType[it]).sort().forEach((ex, idx) => { tData.push({ issueType: it, executive: ex, isFirstOfIssue: idx === 0, total: byIssueType[it][ex].total, days: byIssueType[it][ex].days }); }); });
            const totals = {}, execOrder = [];
            tData.forEach(r => { if (!totals[r.executive]) { totals[r.executive] = { total: 0, days: { 0:0,1:0,2:0,3:0,4:0,5:0,6:0,7:0,8:0,9:0,10:0,gt10:0 } }; execOrder.push(r.executive); } totals[r.executive].total += r.total; Object.keys(r.days).forEach(d => totals[r.executive].days[d] += r.days[d]); });
            const dRows = tData.map(r => `<tr class="${r.isFirstOfIssue?'executive-divider':''}"><td>${r.issueType}</td><td>${r.executive}</td><td><b>${r.total}</b></td>${Object.keys(r.days).map(d => `<td>${r.days[d]}</td>`).join('')}</tr>`).join('');
            const tRows = execOrder.map(ex => `<tr style="background:#dce6f7;border-top:2px solid #4472c4;"><td>TOTAL</td><td>${ex}</td><td><b>${totals[ex].total}</b></td>${Object.keys(totals[ex].days).map(d => `<td>${totals[ex].days[d]}</td>`).join('')}</tr>`).join('');
            document.querySelector('#execAgingTable tbody').innerHTML = dRows + tRows;
        }

        async function clearAllDashboardData() { try { await fetch('/api/files/clear', { method:'DELETE', credentials:'include' }); } catch(e) {} window.location.reload(); }
        function switchView(v) { currentView = v; document.querySelectorAll('.view-selector-button').forEach(btn => btn.classList.toggle('active', btn.getAttribute('data-view') === v)); if (rawData) { processData(rawData); updateAllTabs(); } }
        function switchMainTab(t) { document.querySelectorAll('.main-tab-button').forEach(b => b.classList.toggle('active', b.getAttribute('data-main-tab') === t)); document.querySelectorAll('.tab-content').forEach(tab => tab.style.display = tab.id === t + '-tab' ? 'block' : 'none'); if(t==='overall') updateOverallTab(); else { updateExecutivePerformanceTab(); updateExecutiveIssueTab(); } }
        function switchSubtab(s) { document.querySelectorAll('.subtab-button').forEach(b => b.classList.toggle('active', b.getAttribute('data-subtab') === s)); document.querySelectorAll('.subtab-content').forEach(tab => tab.classList.toggle('active', tab.id === s + '-tab')); if (s === 'exec-performance') updateExecutivePerformanceTab(); else if (s === 'exec-issue') updateExecutiveIssueTab(); else if (s === 'exec-response') updateExecutiveResponseTab(); else if (s === 'exec-closure') updateExecutiveClosureTab(); else if (s === 'exec-aging') updateExecutiveAgingTab(); }

        // =========================================================================
        // NEW FM METRICS SYSTEM
        // =========================================================================
        let globalOpsRawData = null, globalOpsData = [];
        function switchOpsTab(tId) { document.querySelectorAll('.ops-subtab-btn').forEach(b => b.classList.toggle('active', b.getAttribute('data-target') === tId)); document.querySelectorAll('.ops-tab-content').forEach(c => c.style.display = c.id === tId ? 'block' : 'none'); }
        async function handleOpsDataUpload(event) {
            const file = event.target.files[0]; if (!file) return;
            document.getElementById('opsDataFileName').textContent = file.name; document.getElementById('opsLoadingSpinner').style.display = 'inline-block';
            try {
                const formData = new FormData(); formData.append('file', file); formData.append('dashboard', 'fm_metrics');
                const uploadRes = await fetch('/api/files/upload', { method: 'POST', body: formData, credentials: 'include' });
                const uploadData = await uploadRes.json();
                const fileRes = await fetch('/api/files/file/' + uploadData.fileId, { credentials: 'include' });
                const fileData = await fileRes.json();
                const binaryStr = atob(fileData.data); const bytes = new Uint8Array(binaryStr.length);
                for (let i = 0; i < binaryStr.length; i++) bytes[i] = binaryStr.charCodeAt(i);
                const workbook = window.XLSX.read(bytes, {type: 'array', raw: true});
                globalOpsRawData = sanitizeData(window.XLSX.utils.sheet_to_json(workbook.Sheets[workbook.SheetNames[0]], {raw: false}));
                document.getElementById('opsLoadingSpinner').style.display = 'none'; checkAndProcessOpsData();
            } catch(error) { document.getElementById('opsLoadingSpinner').style.display = 'none'; alert(error.message); }
        }
        function checkAndProcessOpsData() {
            if (globalOpsRawData && globalEsaMapping) {
                globalOpsData = globalOpsRawData.map(row => {
                    const email = String(row['seller_email'] || row['Seller Email'] || '').trim().toLowerCase(), mappingInfo = globalEsaMapping[email] || {};
                    return { ...row, BD: mappingInfo.bd || 'Unknown BD', POC: mappingInfo.poc || 'Unknown POC', ZONE: mappingInfo.zone || 'Unknown Zone', SellerEmail: email };
                });
                const pocs = [...new Set(globalOpsData.map(r => r.POC))].sort(); document.getElementById('opsPocFilter').innerHTML = '<option value="ALL">All POCs</option>' + pocs.map(p => `<option value="${p}">${p}</option>`).join('');
                const zones = [...new Set(globalOpsData.map(r => r.ZONE))].sort(); document.getElementById('opsZoneFilter').innerHTML = '<option value="ALL">All Zones</option>' + zones.map(z => `<option value="${z}">${z}</option>`).join('');
                document.getElementById('opsContentContainer').style.display = 'block'; document.getElementById('clearOpsBtn').style.display = 'inline-block';
                renderOpsTable();
            }
        }
        function calculateOpsDaysDifference(mStr, pStr) { const d1 = parseOpsDate(mStr), d2 = parseOpsDate(pStr); if (!d1 || !d2) return null; return Math.floor((d2.setHours(0,0,0,0) - d1.setHours(0,0,0,0)) / 86400000); }
        function renderOpsTable() { if (globalOpsData.length > 0) { renderOpsBDTable(); renderOpsExecTable(); renderOpsSellerTable(); } }
        function getFilteredOpsData() { const view = document.getElementById('opsViewSelector').value, selectedPoc = document.getElementById('opsPocFilter').value, selectedZone = document.getElementById('opsZoneFilter').value, searchTerm = document.getElementById('opsSellerSearchInput').value.toLowerCase().trim(); return globalOpsData.filter(r => (view==='GLOBAL'||(view==='LARGE'&&r.cid==='ZX_EKART_LARGE')||(view==='NON_LARGE'&&r.cid==='ZX_EKART_NON_LARGE')) && (selectedPoc==='ALL'||r.POC===selectedPoc) && (selectedZone==='ALL'||r.ZONE===selectedZone) && (!searchTerm||r.SellerEmail.includes(searchTerm))); }

        function renderOpsBDTable() {
            const period = document.getElementById('opsPeriodSelector').value, tbody = document.querySelector('#opsBDTable tbody'), filtered = getFilteredOpsData(), cluster = {};
            filtered.forEach(row => {
                const mDate = parseOpsDate(row['manifested_date']); if (!mDate) return;
                const pk = getOpsDateKey(mDate, period), bd = row['BD'], poc = row['POC'], st = String(row['shipment_status']||'').toLowerCase();
                if (!cluster[pk]) cluster[pk] = {}; if (!cluster[pk][bd]) cluster[pk][bd] = {}; if (!cluster[pk][bd][poc]) cluster[pk][bd][poc] = { D0:0, D1:0, D2:0, D3:0, greaterD3:0, NotPicked:0, totalManifested:0, Cancelled:0 };
                const m = cluster[pk][bd][poc]; m.totalManifested++; if (st.includes('cancelled')) m.Cancelled++; else if (row['pickup_date']) { const diff = calculateOpsDaysDifference(row['manifested_date'], row['pickup_date']); if (diff===0) m.D0++; else if (diff===1) m.D1++; else if (diff===2) m.D2++; else if (diff===3) m.D3++; else if (diff>3) m.greaterD3++; } else m.NotPicked++;
            });
            tbody.innerHTML = Object.keys(cluster).sort((a,b)=>b.localeCompare(a)).map(pk => Object.keys(cluster[pk]).map(bd => Object.keys(cluster[pk][bd]).map(poc => { const m = cluster[pk][bd][poc], net = m.totalManifested - m.Cancelled; return `<tr><td>${pk}</td><td>${bd}</td><td>${poc}</td><td>${net}</td><td>${(net>0?m.D0/net*100:0).toFixed(1)}%</td><td>${(net>0?(m.D0+m.D1)/net*100:0).toFixed(1)}%</td><td>${(net>0?(m.D0+m.D1+m.D2)/net*100:0).toFixed(1)}%</td><td>${(net>0?(m.D0+m.D1+m.D2+m.D3)/net*100:0).toFixed(1)}%</td><td>${(net>0?m.greaterD3/net*100:0).toFixed(1)}%</td><td>${(net>0?m.NotPicked/net*100:0).toFixed(1)}%</td></tr>`; }).join('')).join('');
        }
        function renderOpsExecTable() {
            const period = document.getElementById('opsPeriodSelector').value, tbody = document.querySelector('#opsExecTable tbody'), filtered = getFilteredOpsData(), cluster = {};
            filtered.forEach(row => {
                const mDate = parseOpsDate(row['manifested_date']); if (!mDate) return;
                const pk = getOpsDateKey(mDate, period), poc = row['POC'], st = String(row['shipment_status']||'').toLowerCase();
                if (!cluster[pk]) cluster[pk] = {}; if (!cluster[pk][poc]) cluster[pk][poc] = { D0:0, D1:0, D2:0, D3:0, greaterD3:0, NotPicked:0, totalManifested:0, Cancelled:0 };
                const m = cluster[pk][poc]; m.totalManifested++; if (st.includes('cancelled')) m.Cancelled++; else if (row['pickup_date']) { const diff = calculateOpsDaysDifference(row['manifested_date'], row['pickup_date']); if (diff===0) m.D0++; else if (diff===1) m.D1++; else if (diff===2) m.D2++; else if (diff===3) m.D3++; else if (diff>3) m.greaterD3++; } else m.NotPicked++;
            });
            tbody.innerHTML = Object.keys(cluster).sort((a,b)=>b.localeCompare(a)).map(pk => Object.keys(cluster[pk]).map(poc => { const m = cluster[pk][poc], net = m.totalManifested - m.Cancelled; return `<tr><td>${pk}</td><td>${poc}</td><td>${net}</td><td>${(net>0?m.D0/net*100:0).toFixed(1)}%</td><td>${(net>0?(m.D0+m.D1)/net*100:0).toFixed(1)}%</td><td>${(net>0?(m.D0+m.D1+m.D2)/net*100:0).toFixed(1)}%</td><td>${(net>0?(m.D0+m.D1+m.D2+m.D3)/net*100:0).toFixed(1)}%</td><td>${(net>0?m.greaterD3/net*100:0).toFixed(1)}%</td><td>${(net>0?m.NotPicked/net*100:0).toFixed(1)}%</td></tr>`; }).join('')).join('');
        }
        function renderOpsSellerTable() {
            const period = document.getElementById('opsPeriodSelector').value, tbody = document.querySelector('#opsSellerTable tbody'), filtered = getFilteredOpsData(), cluster = {};
            filtered.forEach(row => {
                const mDate = parseOpsDate(row['manifested_date']); if (!mDate) return;
                const pk = getOpsDateKey(mDate, period), bd = row['BD'], se = row['SellerEmail'], st = String(row['shipment_status']||'').toLowerCase();
                if (!cluster[pk]) cluster[pk] = {}; if (!cluster[pk][bd]) cluster[pk][bd] = {}; if (!cluster[pk][bd][se]) cluster[pk][bd][se] = { D0:0, D1:0, D2:0, D3:0, greaterD3:0, NotPicked:0, totalManifested:0, Cancelled:0 };
                const m = cluster[pk][bd][se]; m.totalManifested++; if (st.includes('cancelled')) m.Cancelled++; else if (row['pickup_date']) { const diff = calculateOpsDaysDifference(row['manifested_date'], row['pickup_date']); if (diff===0) m.D0++; else if (diff===1) m.D1++; else if (diff===2) m.D2++; else if (diff===3) m.D3++; else if (diff>3) m.greaterD3++; } else m.NotPicked++;
            });
            tbody.innerHTML = Object.keys(cluster).sort((a,b)=>b.localeCompare(a)).map(pk => Object.keys(cluster[pk]).map(bd => Object.keys(cluster[pk][bd]).map(se => { const m = cluster[pk][bd][se], net = m.totalManifested - m.Cancelled; return `<tr><td>${pk}</td><td>${bd}</td><td>${se}</td><td>${net}</td><td>${(net>0?m.D0/net*100:0).toFixed(1)}%</td><td>${(net>0?(m.D0+m.D1)/net*100:0).toFixed(1)}%</td><td>${(net>0?(m.D0+m.D1+m.D2)/net*100:0).toFixed(1)}%</td><td>${(net>0?(m.D0+m.D1+m.D2+m.D3)/net*100:0).toFixed(1)}%</td><td>${(net>0?m.greaterD3/net*100:0).toFixed(1)}%</td><td>${(net>0?m.NotPicked/net*100:0).toFixed(1)}%</td></tr>`; }).join('')).join('');
        }

        // =========================================================================
        // NEW RTO METRICS SYSTEM
        // =========================================================================
        let globalRtoRawData = null, globalRtoData = [];
        async function handleRtoDataUpload(event) {
            const file = event.target.files[0]; if (!file) return;
            document.getElementById('rtoDataFileName').textContent = file.name; document.getElementById('rtoLoadingSpinner').style.display = 'inline-block';
            try {
                const formData = new FormData(); formData.append('file', file); formData.append('dashboard', 'rto_metrics');
                const uploadRes = await fetch('/api/files/upload', { method: 'POST', body: formData, credentials: 'include' });
                const uploadData = await uploadRes.json();
                const fileRes = await fetch('/api/files/file/' + uploadData.fileId, { credentials: 'include' });
                const fileData = await fileRes.json();
                const binaryStr = atob(fileData.data); const bytes = new Uint8Array(binaryStr.length);
                for (let i = 0; i < binaryStr.length; i++) bytes[i] = binaryStr.charCodeAt(i);
                const workbook = window.XLSX.read(bytes, {type: 'array', raw: true});
                globalRtoRawData = sanitizeData(window.XLSX.utils.sheet_to_json(workbook.Sheets[workbook.SheetNames[0]], {raw: false}));
                document.getElementById('rtoLoadingSpinner').style.display = 'none'; checkAndProcessRtoData();
            } catch(error) { document.getElementById('rtoLoadingSpinner').style.display = 'none'; alert(error.message); }
        }
        function checkAndProcessRtoData() {
            if (globalRtoRawData && globalEsaMapping) {
                globalRtoData = globalRtoRawData.map(row => { const email = String(row['seller_email'] || row['Seller Email'] || '').trim().toLowerCase(), mappingInfo = globalEsaMapping[email] || {}; return { ...row, BD: mappingInfo.bd || 'Unknown BD', POC: mappingInfo.poc || 'Unknown POC', ZONE: mappingInfo.zone || 'Unknown Zone' }; });
                const pocs = [...new Set(globalRtoData.map(r => r.POC))].sort(); document.getElementById('rtoPocFilter').innerHTML = '<option value="ALL">All POCs</option>' + pocs.map(p => `<option value="${p}">${p}</option>`).join('');
                document.getElementById('rtoContentContainer').style.display = 'block'; document.getElementById('clearRtoBtn').style.display = 'inline-block';
                renderRtoTable();
            }
        }
        function switchRtoMainTab(tId) { document.querySelectorAll('.rto-main-btn').forEach(b => b.classList.toggle('active', b.getAttribute('data-target') === tId)); document.querySelectorAll('.rto-main-content').forEach(c => c.style.display = c.id === tId ? 'block' : 'none'); renderRtoTable(); }
        function switchRtoSubTab(tId) { const active = document.querySelector('.rto-main-content[style*="display: block"]'); active.querySelectorAll('.rto-sub-btn').forEach(b => b.classList.toggle('active', b.getAttribute('data-target') === tId)); active.querySelectorAll('.rto-sub-content').forEach(c => c.style.display = c.id === tId ? 'block' : 'none'); renderRtoTable(); }
        function getFilteredRtoData() { const view = document.getElementById('rtoViewSelector').value, selectedPoc = document.getElementById('rtoPocFilter').value; return globalRtoData.filter(r => r.rto_initiation_date && (view==='GLOBAL'||(view==='LARGE'&&r.cid==='ZX_EKART_LARGE')||(view==='NON_LARGE'&&r.cid==='ZX_EKART_NON_LARGE')) && (selectedPoc==='ALL'||r.POC===selectedPoc)); }
        function calculateRtoAgingDays(initStr) { const init = parseOpsDate(initStr); if (!init) return null; return Math.floor((new Date().setHours(0,0,0,0) - init.setHours(0,0,0,0)) / 86400000); }
        function calculateRtoDeliveryDays(initStr, delStr) { const init = parseOpsDate(initStr), del = parseOpsDate(delStr); if (!init || !del) return null; return Math.floor((del.setHours(0,0,0,0) - init.setHours(0,0,0,0)) / 86400000); }

        function renderRtoTable() {
            if (!globalRtoData.length) return;
            const perfActive = document.querySelector('.rto-main-btn[data-target="rto-performance-tab"]').classList.contains('active');
            if (perfActive) {
                if (document.querySelector('#rto-performance-tab .rto-sub-btn[data-target="rto-perf-speed"]').classList.contains('active')) renderRtoPerfSpeedTable();
                else renderRtoPerfSlcTable();
            } else {
                if (document.querySelector('#rto-pendency-tab .rto-sub-btn[data-target="rto-pend-speed"]').classList.contains('active')) renderRtoPendSpeedTable();
                else renderRtoPendSlcTable();
            }
        }

        function renderRtoPerfSpeedTable() {
            const period = document.getElementById('rtoPeriodSelector').value, tbody = document.querySelector('#rtoPerfSpeedTable tbody'), filtered = getFilteredRtoData(), cluster = {};
            filtered.forEach(row => {
                const pDate = parseOpsDate(row['pickup_date']); if (!pDate) return;
                const pk = getOpsDateKey(pDate, period), bd = row['BD'], poc = row['POC'], st = String(row['shipment_status']||'').toLowerCase();
                if (!cluster[pk]) cluster[pk] = {}; if (!cluster[pk][bd]) cluster[pk][bd] = {}; if (!cluster[pk][bd][poc]) cluster[pk][bd][poc] = { totalInitiated: 0, del10: 0, del15: 0, del20: 0, del30: 0, delGt30: 0, open: 0 };
                const m = cluster[pk][bd][poc]; m.totalInitiated++;
                if (st === 'rto delivered') { const diff = calculateRtoDeliveryDays(row['rto_initiation_date'], row['rto_delivered_date']); if (diff !== null) { if (diff <= 10) m.del10++; if (diff <= 15) m.del15++; if (diff <= 20) m.del20++; if (diff <= 30) m.del30++; if (diff > 30) m.delGt30++; } } else if (!row['rto_delivered_date']) m.open++;
            });
            tbody.innerHTML = Object.keys(cluster).sort((a,b)=>b.localeCompare(a)).map(pk => Object.keys(cluster[pk]).map(bd => Object.keys(cluster[pk][bd]).map(poc => {
                const m = cluster[pk][bd][poc], t = m.totalInitiated;
                return `<tr><td>${pk}</td><td>${bd}</td><td>${poc}</td><td>${t}</td><td>${(t>0?m.del10/t*100:0).toFixed(1)}%</td><td>${(t>0?m.del15/t*100:0).toFixed(1)}%</td><td>${(t>0?m.del20/t*100:0).toFixed(1)}%</td><td>${(t>0?m.del30/t*100:0).toFixed(1)}%</td><td>${(t>0?m.delGt30/t*100:0).toFixed(1)}%</td><td>${(t>0?m.open/t*100:0).toFixed(1)}%</td></tr>`;
            }).join('')).join('');
        }

        function renderRtoPerfSlcTable() {
            const period = document.getElementById('rtoPeriodSelector').value, tbody = document.querySelector('#rtoPerfSlcTable tbody'), filtered = getFilteredRtoData(), cluster = {};
            filtered.forEach(row => {
                const pDate = parseOpsDate(row['pickup_date']); if (!pDate) return;
                const pk = getOpsDateKey(pDate, period), bd = row['BD'], poc = row['POC'], st = String(row['shipment_status']||'').toLowerCase();
                if (!cluster[pk]) cluster[pk] = {}; if (!cluster[pk][bd]) cluster[pk][bd] = {}; if (!cluster[pk][bd][poc]) cluster[pk][bd][poc] = { totalInitiated: 0, del15: 0, del30: 0, del45: 0, del60: 0, delGt60: 0 };
                const m = cluster[pk][bd][poc]; m.totalInitiated++;
                if (st === 'rto delivered') { const diff = calculateRtoDeliveryDays(row['pickup_date'], row['rto_delivered_date']); if (diff !== null) { if (diff <= 15) m.del15++; if (diff <= 30) m.del30++; if (diff <= 45) m.del45++; if (diff <= 60) m.del60++; if (diff > 60) m.delGt60++; } }
            });
            tbody.innerHTML = Object.keys(cluster).sort((a,b)=>b.localeCompare(a)).map(pk => Object.keys(cluster[pk]).map(bd => Object.keys(cluster[pk][bd]).map(poc => {
                const m = cluster[pk][bd][poc], t = m.totalInitiated;
                return `<tr><td>${pk}</td><td>${bd}</td><td>${poc}</td><td>${t}</td><td>${(t>0?m.del15/t*100:0).toFixed(1)}%</td><td>${(t>0?m.del30/t*100:0).toFixed(1)}%</td><td>${(t>0?m.del45/t*100:0).toFixed(1)}%</td><td>${(t>0?m.del60/t*100:0).toFixed(1)}%</td><td>${(t>0?m.delGt60/t*100:0).toFixed(1)}%</td></tr>`;
            }).join('')).join('');
        }

        function renderRtoPendSpeedTable() {
            const period = document.getElementById('rtoPeriodSelector').value, tbody = document.querySelector('#rtoPendSpeedTable tbody'), filtered = getFilteredRtoData(), cluster = {};
            filtered.forEach(row => {
                const pDate = parseOpsDate(row['pickup_date']); if (!pDate) return;
                const pk = getOpsDateKey(pDate, period), bd = row['BD'], poc = row['POC'], st = String(row['shipment_status']||'').toLowerCase();
                if (!cluster[pk]) cluster[pk] = {}; if (!cluster[pk][bd]) cluster[pk][bd] = {}; if (!cluster[pk][bd][poc]) cluster[pk][bd][poc] = { totalInitiated: 0, pend10: 0, pend15: 0, pend30: 0, pend45: 0, pend60: 0, pendGt60: 0 };
                const m = cluster[pk][bd][poc]; m.totalInitiated++;
                if (!['rto delivered', 'delivered', 'lost'].includes(st)) { const age = calculateRtoAgingDays(row['rto_initiation_date']); if (age !== null) { if (age <= 10) m.pend10++; else if (age <= 15) m.pend15++; else if (age <= 30) m.pend30++; else if (age <= 45) m.pend45++; else if (age <= 60) m.pend60++; else m.pendGt60++; } }
            });
            tbody.innerHTML = Object.keys(cluster).sort((a,b)=>b.localeCompare(a)).map(pk => Object.keys(cluster[pk]).map(bd => Object.keys(cluster[pk][bd]).map(poc => { const m = cluster[pk][bd][poc]; return `<tr><td>${pk}</td><td>${bd}</td><td>${poc}</td><td>${m.totalInitiated}</td><td>${m.pend10}</td><td>${m.pend15}</td><td>${m.pend30}</td><td>${m.pend45}</td><td>${m.pend60}</td><td>${m.pendGt60}</td></tr>`; }).join('')).join('');
        }

        function renderRtoPendSlcTable() {
            const period = document.getElementById('rtoPeriodSelector').value, tbody = document.querySelector('#rtoPendSlcTable tbody'), filtered = getFilteredRtoData(), cluster = {};
            filtered.forEach(row => {
                const pDate = parseOpsDate(row['pickup_date']); if (!pDate) return;
                const pk = getOpsDateKey(pDate, period), bd = row['BD'], poc = row['POC'], st = String(row['shipment_status']||'').toLowerCase();
                if (!cluster[pk]) cluster[pk] = {}; if (!cluster[pk][bd]) cluster[pk][bd] = {}; if (!cluster[pk][bd][poc]) cluster[pk][bd][poc] = { totalInitiated: 0, pend10: 0, pend15: 0, pend30: 0, pend45: 0, pend60: 0, pendGt60: 0 };
                const m = cluster[pk][bd][poc]; m.totalInitiated++;
                if (!['rto delivered', 'delivered', 'lost'].includes(st)) { const age = calculateRtoAgingDays(row['pickup_date']); if (age !== null) { if (age <= 10) m.pend10++; else if (age <= 15) m.pend15++; else if (age <= 30) m.pend30++; else if (age <= 45) m.pend45++; else if (age <= 60) m.pend60++; else m.pendGt60++; } }
            });
            tbody.innerHTML = Object.keys(cluster).sort((a,b)=>b.localeCompare(a)).map(pk => Object.keys(cluster[pk]).map(bd => Object.keys(cluster[pk][bd]).map(poc => { const m = cluster[pk][bd][poc]; return `<tr><td>${pk}</td><td>${bd}</td><td>${poc}</td><td>${m.totalInitiated}</td><td>${m.pend10}</td><td>${m.pend15}</td><td>${m.pend30}</td><td>${m.pend45}</td><td>${m.pend60}</td><td>${m.pendGt60}</td></tr>`; }).join('')).join('');
        }

        // =========================================================================
        // REVENUE PERSISTENCE LOGIC
        // =========================================================================
        let revCycleUserInputs = JSON.parse(localStorage.getItem('revCycleUserInputs')) || {};
        function saveRevCycleInput(cycle, bd, field, value) { if (!revCycleUserInputs[cycle]) revCycleUserInputs[cycle] = {}; if (!revCycleUserInputs[cycle][bd]) revCycleUserInputs[cycle][bd] = {}; revCycleUserInputs[cycle][bd][field] = parseFloat(value) || 0; localStorage.setItem('revCycleUserInputs', JSON.stringify(revCycleUserInputs)); renderRevCycleTab(); }
        function getRevCycleInput(cycle, bd, field) { return (revCycleUserInputs[cycle] && revCycleUserInputs[cycle][bd] && revCycleUserInputs[cycle][bd][field]) || 0; }
        
        let zoneTargets = JSON.parse(localStorage.getItem('zoneTargets')) || {};
        function saveZoneTarget(cycle, zone, value) { if (!zoneTargets[cycle]) zoneTargets[cycle] = {}; zoneTargets[cycle][zone] = parseFloat(value) || 0; localStorage.setItem('zoneTargets', JSON.stringify(zoneTargets)); renderRevZoneTab(); }
        function getZoneTarget(cycle, zone) { return (zoneTargets[cycle] && zoneTargets[cycle][zone]) || 0; }

        function getMultiSelectValues(id) { const cbs = document.querySelectorAll(`.${id}_cb`); if (!cbs.length) return ['ALL']; const checked = Array.from(cbs).filter(cb => cb.checked).map(cb => cb.value); return checked.length === cbs.length ? ['ALL'] : checked; }
        function populateMultiSelect(id, opts, defText) {
            let html = `<div class="ms-opt" style="position:sticky;top:0;background:#e3f2fd;z-index:2;border-bottom:2px solid #b6d4fe;"><input type="checkbox" id="${id}_all" checked><label for="${id}_all">Select All</label></div>` + opts.map((o, i) => `<div class="ms-opt"><input type="checkbox" class="${id}_cb" id="${id}_${i}" value="${o}" checked><label for="${id}_${i}">${o}</label></div>`).join('');
            document.getElementById(id + '_dropdown').innerHTML = html;
            const updateText = () => { const count = Array.from(document.querySelectorAll(`.${id}_cb`)).filter(c => c.checked).length; document.getElementById(id + '_text').textContent = count === 0 ? "None" : (count === opts.length ? defText : `${count} Selected`); };
            document.getElementById(`${id}_all`).addEventListener('change', e => { document.querySelectorAll(`.${id}_cb`).forEach(c => c.checked = e.target.checked); updateText(); document.getElementById(id).dispatchEvent(new Event('change')); });
            document.querySelectorAll(`.${id}_cb`).forEach(c => c.addEventListener('change', () => { document.getElementById(`${id}_all`).checked = Array.from(document.querySelectorAll(`.${id}_cb`)).every(x => x.checked); updateText(); document.getElementById(id).dispatchEvent(new Event('change')); }));
        }

        async function generateRevenueReport() {
            const spinner = document.getElementById('revenueLoadingSpinner'), statusText = document.getElementById('revenueStatusText');
            spinner.style.display = 'inline-block'; statusText.textContent = 'Processing layers...';
            try {
                const [revData, walletData] = await Promise.all([readFileAsJSON('uploadRevMis'), readFileAsJSON('uploadWallet')]);
                if (!revData.length) return alert("Upload MIS structure file");
                const dailyStats = {}, walletByBd = {}, rawByCycle = {}, walletRawByCycle = {};
                
                revData.forEach(row => {
                    let email = row['seller_email'] || row['Seller Email']; if (!email || !globalEsaMapping[email.toLowerCase().trim()]) return;
                    let dateKey = extractDateRev(row['pickup_date'] || row['Pickup Date']); if (!dateKey) return;
                    if (!dailyStats[dateKey]) dailyStats[dateKey] = { date: dateKey, drr: 0, revenue: 0, wallet: 0, esaSet: new Set() };
                    if (row['tracking_id'] || row['Tracking ID']) dailyStats[dateKey].drr++;
                    const rev = parseFloat(row['net_revenue'] || row['Net Revenue'] || 0);
                    dailyStats[dateKey].revenue += rev; dailyStats[dateKey].esaSet.add(email.toLowerCase().trim());
                    const mapping = globalEsaMapping[email.toLowerCase().trim()], cycle = getBillingCycle(dateKey);
                    if (!rawByCycle[cycle]) rawByCycle[cycle] = []; rawByCycle[cycle].push({ bd: mapping.bd, sellerEmail: email.toLowerCase().trim(), revenue: rev, zone: mapping.zone || 'Unknown', dateKey });
                });

                walletData.forEach(row => {
                    let email = row['Seller Email']; if (!email || !globalEsaMapping[email.toLowerCase().trim()]) return;
                    let dateKey = extractDateWallet(row['Transaction Date']); if (!dateKey || !dailyStats[dateKey]) return;
                    const amount = parseFloat(row['Amount'] || 0); dailyStats[dateKey].wallet += amount;
                    const bd = globalEsaMapping[email.toLowerCase().trim()].bd, cycle = getBillingCycle(dateKey);
                    if (!walletByBd[dateKey]) walletByBd[dateKey] = {}; walletByBd[dateKey][bd] = (walletByBd[dateKey][bd] || 0) + amount;
                    if (!walletRawByCycle[cycle]) walletRawByCycle[cycle] = []; walletRawByCycle[cycle].push({ bd, sellerEmail: email.toLowerCase().trim(), wallet: amount, dateKey });
                });

                const cycles = {};
                Object.keys(dailyStats).forEach(d => { const c = getBillingCycle(d); if (!cycles[c]) cycles[c] = []; cycles[c].push(dailyStats[d]); });
                Object.keys(cycles).forEach(c => cycles[c].sort((a,b) => new Date(a.date) - new Date(b.date)));

                window.currentRevenueData = cycles; window.currentRevenueWalletByBd = walletByBd; window.currentRevenueRawByCycle = rawByCycle; window.currentWalletRawByCycle = walletRawByCycle;

                if (window.currentUserRole === 'admin') {
                    await fetch('/api/files/metrics/revenue', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ currentRevenueData: cycles, currentRevenueWalletByBd: walletByBd, currentRevenueRawByCycle: rawByCycle, currentWalletRawByCycle: walletRawByCycle, globalEsaMapping }, (k,v) => v instanceof Set ? Array.from(v) : v) });
                }
                
                const cycleKeys = Object.keys(cycles).sort((a,b) => b.localeCompare(a));
                populateMultiSelect('revenueCycleSelector', cycleKeys, "All Cycles");
                document.getElementById('revenueControls').style.display = 'block';
                renderSelectedRevenueCycle(); spinner.style.display = 'none'; statusText.textContent = '✓ Metrics Saved to database';
            } catch(e) { spinner.style.display = 'none'; alert(e.message); }
        }

        function renderSelectedRevenueCycle() {
            const tbody = document.getElementById('revenueTableBody'); tbody.innerHTML = '';
            let selected = getMultiSelectValues('revenueCycleSelector'); if (!window.currentRevenueData) return;
            if (selected.includes('ALL')) selected = Object.keys(window.currentRevenueData).sort((a,b)=>b.localeCompare(a));
            selected.forEach(cycleKey => { if (window.currentRevenueData[cycleKey]) renderRevenueTableBlock(cycleKey, window.currentRevenueData[cycleKey], tbody); });
        }

        function renderRevenueTableBlock(cycleKey, data, tbody) {
            const daysArr = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'], conf = getCycleConfig(cycleKey);
            let trHeader = document.createElement('tr');
            trHeader.innerHTML = `<td colspan="9" style="background: #343a40; padding: 0; text-align: left;"><div style="padding: 15px; color: white; font-weight: bold; font-size: 16px; position: sticky; left: 0; display: inline-block;">📅 ${getCycleHeaderLabel(cycleKey)}</div></td>`;
            tbody.appendChild(trHeader);

            let buffer = data.map(dayInfo => {
                let d = new Date(dayInfo.date), rps = dayInfo.drr > 0 ? (dayInfo.revenue / dayInfo.drr) : 0;
                return `<tr><td>${dayInfo.date}</td><td>${daysArr[d.getDay()]}</td><td><b>${dayInfo.drr}</b></td><td>₹${dayInfo.revenue.toFixed(0)}</td><td>₹${rps.toFixed(0)}</td><td>₹${dayInfo.wallet.toFixed(0)}</td><td>${dayInfo.esaSet instanceof Set ? dayInfo.esaSet.size : dayInfo.esaSet.length}</td><td>-</td><td>-</td></tr>`;
            }).join('');
            tbody.innerHTML += buffer;
        }

        function renderRevSellerTab() {
            const container = document.querySelector('#rev-bd-seller-view .table-container');
            container.innerHTML = '<table id="revSellerTable"><thead id="revSellerTableHead" style="background: linear-gradient(135deg, #f6d365 0%, #fda085 100%);"></thead><tbody id="revSellerTableBody"></tbody></table>';
            const thead = document.getElementById('revSellerTableHead'), tbody = document.getElementById('revSellerTableBody');

            let selectedCycles = getMultiSelectValues('revenueCycleSelector');
            if (selectedCycles.includes('ALL')) selectedCycles = window.currentRevenueData ? Object.keys(window.currentRevenueData).sort((a, b) => b.localeCompare(a)) : [];
            if (selectedCycles.length === 0 || !window.currentRevenueData) return;

            const period = document.getElementById('revSellerPeriod').value, selectedZones = getMultiSelectValues('revSellerZoneFilter'), selectedBds = getMultiSelectValues('revSellerBdFilter'), searchTerm = document.getElementById('revSellerSearch').value.toLowerCase().trim();
            const allPeriodsSet = new Set(), globalBds = new Set(), globalZones = new Set(), bdZoneMap = {};

            if(typeof globalEsaMapping !== 'undefined' && globalEsaMapping) {
                Object.values(globalEsaMapping).forEach(m => {
                    if (m.bd) bdZoneMap[m.bd] = m.zone || 'Unknown';
                    if (m.zone && m.zone !== 'Unknown') globalZones.add(m.zone);
                });
            }

            selectedCycles.forEach(cycle => {
                const revRaw = window.currentRevenueRawByCycle[cycle] || [];
                revRaw.forEach(r => {
                    globalBds.add(r.bd); const rZone = bdZoneMap[r.bd] || 'Unknown';
                    if ((!selectedZones.includes('ALL') && !selectedZones.includes(rZone)) || (!selectedBds.includes('ALL') && !selectedBds.includes(r.bd)) || (searchTerm && !r.sellerEmail.includes(searchTerm))) return;
                    allPeriodsSet.add((period === 'month') ? getCycleHeaderLabel(getBillingCycle(r.dateKey)).split(' (')[0] : getRevPeriodKey(r.dateKey, period));
                });
            });

            const unifiedPeriods = Array.from(allPeriodsSet).sort();
            const thS = 'color:#333;padding:10px 8px;border:1px solid rgba(0,0,0,0.1);text-align:center;';
            let row1 = `<tr><th rowspan="2" style="${thS}position: sticky; left: 0; background: #f6d365; z-index: 6; min-width: 150px; max-width: 150px;">BD</th><th rowspan="2" style="${thS}position: sticky; left: 150px; background: #f6d365; z-index: 6; min-width: 250px; max-width: 250px; border-right: 2px solid #ccc;">Seller Email</th>`;
            let row2 = `<tr>`;
            unifiedPeriods.forEach(p => { row1 += `<th colspan="3" style="${thS}">${p}</th>`; row2 += `<th style="${thS}">DRR</th><th style="${thS}">Rev (₹)</th><th style="${thS}">Wallet (₹)</th>`; });
            thead.innerHTML = row1 + row2 + '</tr></tr>';

            let tbodyHtmlAccumulator = '';
            selectedCycles.sort((a, b) => b.localeCompare(a)).forEach(cycle => {
                const revRaw = window.currentRevenueRawByCycle[cycle] || [];
                tbodyHtmlAccumulator += `<tr><td colspan="${2 + (unifiedPeriods.length * 3)}" style="background: #343a40; padding: 0; text-align: left;"><div style="padding: 15px; color: white; font-weight: bold; font-size: 16px; position: sticky; left: 0; display: inline-block; z-index: 5;">📅 ${getCycleHeaderLabel(cycle)}</div></td></tr>`;
                
                const sellerMap = {};
                revRaw.forEach(r => {
                    const pKey = (period === 'month') ? getCycleHeaderLabel(getBillingCycle(r.dateKey)).split(' (')[0] : getRevPeriodKey(r.dateKey, period);
                    if (!sellerMap[r.bd]) sellerMap[r.bd] = {}; if (!sellerMap[r.bd][r.sellerEmail]) sellerMap[r.bd][r.sellerEmail] = {};
                    if (!sellerMap[r.bd][r.sellerEmail][pKey]) sellerMap[r.bd][r.sellerEmail][pKey] = { drr: 0, rev: 0, wal: 0 };
                    sellerMap[r.bd][r.sellerEmail][pKey].drr++; sellerMap[r.bd][r.sellerEmail][pKey].rev += r.revenue;
                });

                Object.keys(sellerMap).forEach(bd => {
                    Object.keys(sellerMap[bd]).forEach(seller => {
                        tbodyHtmlAccumulator += `<tr><td style="position: sticky; left: 0; background: #fff; z-index: 2;">${bd}</td><td style="position: sticky; left: 150px; background: #fff; z-index: 2; border-right: 2px solid #ccc;">${seller}</td>`;
                        unifiedPeriods.forEach(p => { const m = sellerMap[bd][seller][p] || { drr:0, rev:0, wal:0 }; tbodyHtmlAccumulator += `<td>${m.drr}</td><td>₹${m.rev.toFixed(0)}</td><td>₹${m.wal.toFixed(0)}</td>`; });
                        tbodyHtmlAccumulator += '</tr>';
                    });
                });
            });
            tbody.innerHTML = tbodyHtmlAccumulator;
        }

        // =========================================================================
        // UNIFIED MASTER EXPORT SUITE
        // =========================================================================
        function exportTableToExcelUnified(tableId, defaultFilename) {
            const table = document.getElementById(tableId); if (!table || table.rows.length <= 1) return alert('No data to export');
            const tableClone = table.cloneNode(true);
            table.querySelectorAll('input, select').forEach((input, index) => {
                const clonedInput = tableClone.querySelectorAll('input, select')[index];
                if (clonedInput) clonedInput.parentNode.replaceChild(document.createTextNode(input.value), clonedInput);
            });
            XLSX.writeFile(XLSX.utils.table_to_book(tableClone, { sheet: "Data Sheet", raw: true }), defaultFilename + ".xlsx");
        }

        document.addEventListener('DOMContentLoaded', function() {
            if(document.getElementById('btnExportOverallSummary')) {
                document.getElementById('btnExportOverallSummary').addEventListener('click', () => exportTableToExcelUnified('overallTable', 'Escalation_Overall_Summary'));
                document.getElementById('btnExportExecPerformance').addEventListener('click', () => exportTableToExcelUnified('execPerformanceTable', 'Executive_Overall_Performance'));
                document.getElementById('btnExportExecIssue').addEventListener('click', () => exportTableToExcelUnified('execIssueTable', 'Executive_Issue_Type_Summary'));
                document.getElementById('btnExportExecResponse').addEventListener('click', () => exportTableToExcelUnified('execResponseTable', 'Executive_Response_Analysis'));
                document.getElementById('btnExportExecClosure').addEventListener('click', () => exportTableToExcelUnified('execClosureTable', 'Executive_Closure_Analysis'));
                document.getElementById('btnExportExecAging').addEventListener('click', () => exportTableToExcelUnified('execAgingTable', 'Executive_Aging_Summary'));
            }
            if(document.getElementById('btnExportOpsExcel')) {
                document.getElementById('btnExportOpsExcel').addEventListener('click', () => {
                    const active = document.querySelector('.ops-subtab-btn.active').getAttribute('data-target');
                    if (active === 'ops-bd-view') exportTableToExcelUnified('opsBDTable', 'FM_Metrics_BD_View');
                    else if (active === 'ops-exec-view') exportTableToExcelUnified('opsExecTable', 'FM_Metrics_Executive_View');
                    else if (active === 'ops-seller-view') exportTableToExcelUnified('opsSellerTable', 'FM_Metrics_Seller_Breakdown');
                });
            }
            if(document.getElementById('btnExportRevenueDaily')) {
                document.getElementById('btnExportRevenueDaily').addEventListener('click', () => exportTableToExcelUnified('revenueTable', 'Revenue_Daily_View'));
                document.getElementById('btnExportRevBdSummary').addEventListener('click', () => exportTableToExcelUnified('revBdTable', 'Revenue_BD_Summary'));
                document.getElementById('btnExportRevSeller').addEventListener('click', () => exportTableToExcelUnified('revSellerTable', 'Revenue_Seller_Breakdown'));
                document.getElementById('btnExportRevZone').addEventListener('click', () => exportTableToExcelUnified('revZoneTable', 'Revenue_Zone_View'));
            }
        });

        async function loadSavedRevenueMetrics() {
            try {
                const res = await fetch('/api/files/metrics/revenue?_t=' + Date.now()); const data = await res.json();
                if (data && data.exists !== false) {
                    window.currentRevenueData = data.currentRevenueData;
                    Object.keys(window.currentRevenueData).forEach(c => window.currentRevenueData[c].forEach(d => d.esaSet = new Set(d.esaSet)));
                    window.currentRevenueWalletByBd = data.currentRevenueWalletByBd;
                    window.currentRevenueRawByCycle = data.currentRevenueRawByCycle;
                    window.currentWalletRawByCycle = data.currentWalletRawByCycle;
                    globalEsaMapping = data.globalEsaMapping;
                    populateMultiSelect('revenueCycleSelector', Object.keys(window.currentRevenueData).sort((a,b)=>b.localeCompare(a)), "All Cycles");
                    document.getElementById('revenueControls').style.display = 'block'; document.getElementById('clearRevBtn').style.display = 'inline-block';
                    if (window.currentUserRole === 'admin') document.getElementById('clearRevMetricsBtn').style.display = 'inline-block';
                    switchRevTab('rev-daily-tab'); renderSelectedRevenueCycle();
                }
            } catch(e) { console.error(e); }
        }

        function getCycleConfig(c) { return { baseDrr: 1181, baseRev: 86200, baseRps: 73, baseWallet: 110189, baseEsa: 221, targetRev: 100000 }; }
        function truncateFileName(n) { return n.length > 20 ? n.slice(0,15) + '...' : n; }
        function getNextBusinessDay(d) { let n = new Date(d); n.setDate(n.getDate()+1); return n; }
        function getOpsDateKey(d, p) { return getRevPeriodKey(d.toISOString().split('T')[0], p); }
        function parseOpsDate(s) { return parseDate(s); }
        function extractDateRev(s) { return parseDate(s)?.toISOString().split('T')[0]; }
        function extractDateWallet(s) { return parseDate(s)?.toISOString().split('T')[0]; }
        function getRevPeriodKey(dStr, pType) { let d = new Date(dStr); if (pType === 'month') return d.getFullYear() + '-' + String(d.getMonth()+1).padStart(2,'0'); if (pType === 'week') { const start = new Date(d.getFullYear(), 0, 1); return d.getFullYear() + '-W' + String(Math.ceil(((d - start) / 86400000 + start.getDay() + 1) / 7)).padStart(2, '0'); } return dStr; }

        async function loadSavedEscalationMetrics() { try { const res = await fetch('/api/files/metrics/escalation?_t='+Date.now()); const data = await res.json(); if(data && data.exists) { rawData = data.rawData; processData(rawData); initializeExecutiveFilter(); document.getElementById('viewSelectorContainer').style.display='flex'; document.getElementById('mainTabsContainer').style.display='flex'; document.getElementById('overall-tab').style.display='block'; switchMainTab('overall'); } } catch(e){} }
        async function loadSavedOpsMetrics() { try { const res = await fetch('/api/files/metrics/ops?_t='+Date.now()); const data = await res.json(); if(data && data.exists) { globalOpsData = data.globalOpsData; globalEsaMapping = data.globalEsaMapping; document.getElementById('opsContentContainer').style.display='block'; switchOpsTab('ops-bd-view'); renderOpsTable(); } } catch(e){} }
        async function loadSavedRtoMetrics() { try { const res = await fetch('/api/files/metrics/rto?_t='+Date.now()); const data = await res.json(); if(data && data.exists) { globalRtoData = data.globalRtoData; document.getElementById('rtoContentContainer').style.display='block'; switchRtoMainTab('rto-performance-tab'); } } catch(e){} }
        function sanitizeData(d) { return d; }
    </script>
</body>
</html>"""
    
    with open(path, "w", encoding="utf-8") as f: f.write(new_html)
    print("✓ public/dashboard.html updated with clean UI structure.")

if __name__ == "__main__":
    print("🚀 Auto-patching Neon Postgres project layers...")
    patch_database()
    patch_routes_files()
    update_dashboard()
    print("🏁 Patch complete! Run 'node server.js' to boot.")