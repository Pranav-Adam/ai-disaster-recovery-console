import React, { useCallback, useEffect, useState } from "react";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

function formatTimestamp(isoString) {
  if (!isoString) return "Never";
  try {
    return new Date(isoString).toLocaleString();
  } catch {
    return isoString;
  }
}

export default function App() {
  const [status, setStatus] = useState({
    state: "HEALTHY",
    last_backup_time: null,
    latest_snapshot: null,
    primary_record_count: 0,
    backup_record_count: 0,
    unbacked_up_count: 0,
    last_recovery_report: null,
  });
  const [primaryRecords, setPrimaryRecords] = useState([]);
  const [backupRecords, setBackupRecords] = useState([]);
  const [backupSnapshot, setBackupSnapshot] = useState(null);
  const [logs, setLogs] = useState([]);
  const [recordCountInput, setRecordCountInput] = useState(5);
  const [busyAction, setBusyAction] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");
  const [infoMessage, setInfoMessage] = useState("");

  const fetchStatusAndLogs = useCallback(async () => {
    try {
      const [statusRes, logsRes] = await Promise.all([
        fetch(`${API_BASE_URL}/status`),
        fetch(`${API_BASE_URL}/logs`),
      ]);
      if (statusRes.ok) {
        setStatus(await statusRes.json());
      }
      if (logsRes.ok) {
        const logsData = await logsRes.json();
        // Show newest API calls first for easy live inspection
        setLogs([...(logsData.logs || [])].reverse());
      }
    } catch {
      setErrorMessage(
        "Cannot reach the Python backend. Ensure FastAPI is running on " +
          API_BASE_URL
      );
    }
  }, []);

  const fetchTables = useCallback(async () => {
    try {
      const [primaryRes, backupRes] = await Promise.all([
        fetch(`${API_BASE_URL}/records`),
        fetch(`${API_BASE_URL}/backup/records`),
      ]);

      if (primaryRes.ok) {
        const pData = await primaryRes.json();
        setPrimaryRecords(pData.records || []);
      } else if (primaryRes.status === 503) {
        // Primary is FAILED: clear live primary table cleanly
        setPrimaryRecords([]);
      }

      if (backupRes.ok) {
        const bData = await backupRes.json();
        setBackupRecords(bData.records || []);
        setBackupSnapshot(bData.snapshot || null);
      }
    } catch {
      // Connection error handled by fetchStatusAndLogs
    }
  }, []);

  const refreshAll = useCallback(async () => {
    await Promise.all([fetchStatusAndLogs(), fetchTables()]);
  }, [fetchStatusAndLogs, fetchTables]);

  useEffect(() => {
    refreshAll();
    const timer = setInterval(fetchStatusAndLogs, 3000);
    return () => clearInterval(timer);
  }, [refreshAll, fetchStatusAndLogs]);

  async function runAction(actionName, fn) {
    setBusyAction(true);
    setErrorMessage("");
    setInfoMessage("");
    try {
      await fn();
      await refreshAll();
    } catch (err) {
      setErrorMessage(`${actionName} failed: ${err.message}`);
      await fetchStatusAndLogs();
    } finally {
      setBusyAction(false);
    }
  }

  async function parseErrorDetail(res) {
    try {
      const data = await res.json();
      return data.detail || `HTTP ${res.status}`;
    } catch {
      return `HTTP ${res.status}`;
    }
  }

  function handleGenerate() {
    const count = Math.max(1, Math.min(500, Number(recordCountInput) || 1));
    runAction("Generate Records", async () => {
      const res = await fetch(
        `${API_BASE_URL}/records/generate?count=${count}`,
        { method: "POST" }
      );
      if (!res.ok) {
        const detail = await parseErrorDetail(res);
        throw new Error(`HTTP ${res.status} — ${detail}`);
      }
      const data = await res.json();
      setInfoMessage(`Generated ${data.created} synthetic record(s) in primary-records.`);
    });
  }

  function handleBackup() {
    runAction("Take Backup", async () => {
      const res = await fetch(`${API_BASE_URL}/backup`, { method: "POST" });
      if (!res.ok) {
        const detail = await parseErrorDetail(res);
        throw new Error(`HTTP ${res.status} — ${detail}`);
      }
      const data = await res.json();
      setInfoMessage(
        `Snapshot ${data.snapshot} saved (${data.record_count} record(s)).`
      );
    });
  }

  function handleSimulateFailure() {
    runAction("Simulate Primary Failure", async () => {
      const res = await fetch(`${API_BASE_URL}/failure/simulate`, {
        method: "POST",
      });
      if (!res.ok) {
        const detail = await parseErrorDetail(res);
        throw new Error(`HTTP ${res.status} — ${detail}`);
      }
      const data = await res.json();
      setInfoMessage(data.message);
    });
  }

  function handleRestore() {
    // Briefly show amber RESTORING state while the backend copies objects back
    setStatus((prev) => ({ ...prev, state: "RESTORING" }));
    runAction("Restore", async () => {
      const res = await fetch(`${API_BASE_URL}/restore`, { method: "POST" });
      if (!res.ok) {
        const detail = await parseErrorDetail(res);
        throw new Error(`HTTP ${res.status} — ${detail}`);
      }
      const report = await res.json();
      setInfoMessage(
        `Restored ${report.records_restored} record(s) from ${report.snapshot} in ${report.recovery_time_seconds}s.`
      );
    });
  }

  function handleResetDemo() {
    runAction("Reset Demo", async () => {
      const res = await fetch(`${API_BASE_URL}/reset`, { method: "POST" });
      if (!res.ok) {
        const detail = await parseErrorDetail(res);
        throw new Error(`HTTP ${res.status} — ${detail}`);
      }
      setInfoMessage("Buckets and console state reset.");
    });
  }

  const report = status.last_recovery_report;

  return (
    <div className="container">
      <header className="header">
        <div>
          <h1>AI-Assisted Disaster Recovery Console</h1>
          <p className="subtitle">
            Primary &amp; backup S3 object recovery prototype with synthetic data
          </p>
        </div>
        <div className="sim-banner">
          Failure is simulated; Floci emulates S3 locally.
        </div>
      </header>

      {/* Status Panel */}
      <section className="status-grid" aria-label="System Status">
        <div className="card">
          <div className="card-label">Primary Storage State</div>
          <div className={`state-badge state-${status.state}`}>
            <span className="state-dot" />
            {status.state}
          </div>
          <div className="card-sub">
            {status.unbacked_up_count > 0
              ? `${status.unbacked_up_count} record(s) not yet backed up`
              : "All primary records backed up"}
          </div>
        </div>

        <div className="card">
          <div className="card-label">Last Backup Time</div>
          <div className="card-value" style={{ fontSize: "1.05rem" }}>
            {formatTimestamp(status.last_backup_time)}
          </div>
          <div className="card-sub">
            {status.latest_snapshot || "No snapshot taken yet"}
          </div>
        </div>

        <div className="card">
          <div className="card-label">Primary Records</div>
          <div className="card-value">{status.primary_record_count}</div>
          <div className="card-sub">Bucket: primary-records</div>
        </div>

        <div className="card">
          <div className="card-label">Backup Records</div>
          <div className="card-value">{status.backup_record_count}</div>
          <div className="card-sub">Bucket: backup-records</div>
        </div>
      </section>

      {/* Action Controls */}
      <section className="controls" aria-label="Recovery Actions">
        <div className="count-group">
          <label htmlFor="record-count">Count:</label>
          <input
            id="record-count"
            className="count-input"
            type="number"
            min={1}
            max={500}
            value={recordCountInput}
            onChange={(e) => setRecordCountInput(e.target.value)}
            disabled={busyAction}
          />
        </div>

        <button
          className="btn btn-primary"
          onClick={handleGenerate}
          disabled={busyAction}
        >
          Generate Records
        </button>

        <button
          className="btn btn-backup"
          onClick={handleBackup}
          disabled={busyAction}
        >
          Take Backup
        </button>

        <button
          className="btn btn-danger"
          onClick={handleSimulateFailure}
          disabled={busyAction}
        >
          Simulate Primary Failure
        </button>

        <button
          className="btn btn-restore"
          onClick={handleRestore}
          disabled={busyAction}
        >
          Restore
        </button>

        <button
          className="btn btn-secondary"
          onClick={handleResetDemo}
          disabled={busyAction}
        >
          Reset Demo
        </button>
      </section>

      {/* Error & Info Banners */}
      {errorMessage && (
        <div className="alert alert-error" role="alert">
          <span>
            <strong>Blocked / Error:</strong> {errorMessage}
          </span>
          <button
            className="alert-dismiss"
            onClick={() => setErrorMessage("")}
          >
            Dismiss
          </button>
        </div>
      )}

      {infoMessage && (
        <div className="alert alert-info" role="status">
          <span>{infoMessage}</span>
          <button
            className="alert-dismiss"
            onClick={() => setInfoMessage("")}
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Recovery Report Card */}
      {report && (
        <section className="report-card" aria-label="Recovery Report">
          <h2>Last Recovery Report</h2>
          <div className="report-grid">
            <div>
              <div className="card-label">Recovery Time (Simulated RTO)</div>
              <div className="card-value">
                {report.recovery_time_seconds} s
              </div>
            </div>
            <div>
              <div className="card-label">Records Restored</div>
              <div className="card-value">{report.records_restored}</div>
            </div>
            <div>
              <div className="card-label">Actual Data Loss</div>
              <div
                className="card-value"
                style={{
                  color:
                    report.records_lost?.count > 0 ? "#f87171" : "#34d399",
                }}
              >
                {report.records_lost?.count ?? 0} record(s) lost
              </div>
            </div>
            <div>
              <div className="card-label">Snapshot Used</div>
              <div className="mono">{report.snapshot}</div>
            </div>
          </div>
          {report.records_lost?.ids?.length > 0 && (
            <div className="lost-ids">
              <strong>Missing Record IDs:</strong>{" "}
              <span className="mono">{report.records_lost.ids.join(", ")}</span>
            </div>
          )}
        </section>
      )}

      {/* Primary & Backup Record Tables */}
      <section className="tables-grid">
        <div className="panel">
          <div className="panel-header">
            <h2>Primary Records (primary-records)</h2>
            <span className="pill">{primaryRecords.length} rows</span>
          </div>
          {status.state === "FAILED" ? (
            <div className="failed-state-box">
              Primary storage is FAILED (HTTP 503 on read/write). Click{" "}
              <strong>Restore</strong> to recover from the latest backup
              snapshot.
            </div>
          ) : primaryRecords.length === 0 ? (
            <div className="empty-state">
              No records in primary bucket. Click Generate Records to create
              synthetic data.
            </div>
          ) : (
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Customer</th>
                    <th>Amount</th>
                    <th>Created At</th>
                  </tr>
                </thead>
                <tbody>
                  {primaryRecords.map((rec) => (
                    <tr key={rec.id}>
                      <td className="mono">{rec.id}</td>
                      <td>{rec.customer_name}</td>
                      <td>${Number(rec.amount).toFixed(2)}</td>
                      <td className="mono">{formatTimestamp(rec.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="panel">
          <div className="panel-header">
            <h2>Backup Records (backup-records)</h2>
            <span className="pill">
              {backupSnapshot ? `${backupRecords.length} rows` : "No snapshot"}
            </span>
          </div>
          {backupRecords.length === 0 ? (
            <div className="empty-state">
              No backup snapshot taken yet. Click Take Backup to snapshot
              primary records.
            </div>
          ) : (
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Customer</th>
                    <th>Amount</th>
                    <th>Created At</th>
                  </tr>
                </thead>
                <tbody>
                  {backupRecords.map((rec) => (
                    <tr key={rec.id}>
                      <td className="mono">{rec.id}</td>
                      <td>{rec.customer_name}</td>
                      <td>${Number(rec.amount).toFixed(2)}</td>
                      <td className="mono">{formatTimestamp(rec.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </section>

      {/* AWS API Call Log Panel */}
      <section className="panel" aria-label="AWS S3 API Call Log">
        <div className="panel-header">
          <h2>Local AWS S3 API Call Log (Floci)</h2>
          <span className="pill">{logs.length} calls</span>
        </div>
        {logs.length === 0 ? (
          <div className="empty-state">No S3 API calls logged yet.</div>
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Timestamp</th>
                  <th>Operation</th>
                  <th>Bucket</th>
                  <th>Key</th>
                </tr>
              </thead>
              <tbody>
                {logs.map((entry, idx) => (
                  <tr key={`${entry.timestamp}-${idx}`}>
                    <td className="mono">{formatTimestamp(entry.timestamp)}</td>
                    <td className="mono">{entry.operation}</td>
                    <td className="mono">{entry.bucket}</td>
                    <td className="mono">{entry.key}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
