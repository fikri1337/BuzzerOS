import { useEffect, useMemo, useState } from "react";
import { api, clearToken, isLoggedIn } from "./api";
import Login from "./Login";
import "./App.css";

const TABS = [
  { id: "dashboard", label: "Dashboard", icon: "◈" },
  { id: "mass-comment", label: "Mass Komentar", icon: "◉" },
  { id: "mass-report", label: "Mass Report", icon: "⤴" },
  { id: "mass-like", label: "Mass Like", icon: "♥" },
  { id: "mass-follow", label: "Mass Follow", icon: "↗" },
  { id: "account-care", label: "Account Care", icon: "◎" },
  { id: "edit-account", label: "Edit Akun", icon: "✎" },
  { id: "add-account", label: "Add Akun", icon: "+" },
  { id: "proxy-setup", label: "Proxy Setup", icon: "⬡" },
];

function accountStatusBadge(account, verifying) {
  if (verifying) {
    return <span className="badge running">cek live...</span>;
  }
  if (account.check_mode === "live") {
    if (account.session_valid) {
      return <span className="badge ok" title="Terverifikasi live di Instagram">valid</span>;
    }
    return (
      <span className="badge fail" title={account.session_error || "Session invalid"}>
        invalid
      </span>
    );
  }
  if (!account.cookie_valid) {
    return (
      <span className="badge fail" title={account.session_error || "Cookie bermasalah"}>
        cookie invalid
      </span>
    );
  }
  return <span className="badge running">menunggu cek</span>;
}

function formatCheckedAt(timestamp) {
  if (!timestamp) return "Belum pernah dicek live";
  return `Cek live terakhir: ${new Date(timestamp * 1000).toLocaleString("id-ID")}`;
}

function isJobBusy(job) {
  return Boolean(job && ["queued", "running"].includes(job.status));
}

function proxyStatusBadge(status) {
  if (status === "valid") return <span className="badge ok">valid</span>;
  if (status === "invalid") return <span className="badge fail">invalid</span>;
  return <span className="badge running">belum dicek</span>;
}

function statusBadge(status) {
  if (status === "completed") return <span className="badge ok">completed</span>;
  if (status === "failed") return <span className="badge fail">failed</span>;
  if (status === "running") return <span className="badge running">running</span>;
  return <span className="badge">{status}</span>;
}

function formatJobTime(iso) {
  if (!iso) return "-";
  return new Date(iso).toLocaleString("id-ID", {
    timeZone: "Asia/Jakarta",
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

function formatJobDuration(startedAt, finishedAt) {
  if (!startedAt || !finishedAt) return null;
  const seconds = Math.max(0, Math.round((new Date(finishedAt) - new Date(startedAt)) / 1000));
  if (seconds < 60) return `${seconds} detik`;
  const minutes = Math.floor(seconds / 60);
  const rem = seconds % 60;
  if (minutes < 60) return `${minutes} menit ${rem} detik`;
  const hours = Math.floor(minutes / 60);
  return `${hours} jam ${minutes % 60} menit`;
}

function metricTone(percent) {
  if (percent >= 85) return "critical";
  if (percent >= 65) return "warn";
  return "ok";
}

export default function App() {
  const [authenticated, setAuthenticated] = useState(isLoggedIn());
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [tab, setTab] = useState("dashboard");
  const [overview, setOverview] = useState(null);
  const [accounts, setAccounts] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [activeJob, setActiveJob] = useState(null);
  const [headless, setHeadless] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [accountName, setAccountName] = useState("");
  const [sessionJson, setSessionJson] = useState("");
  const [accountProxy, setAccountProxy] = useState("");
  const [suggestInfo, setSuggestInfo] = useState(null);
  const [editingAccountName, setEditingAccountName] = useState("");
  const [editProxy, setEditProxy] = useState("");
  const [editAccountDetail, setEditAccountDetail] = useState(null);
  const [liveCheckedAt, setLiveCheckedAt] = useState(null);
  const [liveVerifying, setLiveVerifying] = useState(false);
  const [apiOnline, setApiOnline] = useState(null);
  const [hasRunningJob, setHasRunningJob] = useState(false);
  const [systemMetrics, setSystemMetrics] = useState(null);

  const [caption, setCaption] = useState("");
  const [postUrl, setPostUrl] = useState("");
  const [followTarget, setFollowTarget] = useState("");
  const [ekseTarget, setEkseTarget] = useState("");
  const [parallelEkse, setParallelEkse] = useState(true);
  const [maxParallelEkse, setMaxParallelEkse] = useState(20);
  const [parallelLike, setParallelLike] = useState(true);
  const [maxParallelLike, setMaxParallelLike] = useState(20);
  const [parallelFollow, setParallelFollow] = useState(true);
  const [maxParallelFollow, setMaxParallelFollow] = useState(20);
  const [parallelCare, setParallelCare] = useState(true);
  const [maxParallelCare, setMaxParallelCare] = useState(20);
  const [commentsContent, setCommentsContent] = useState(
    "[1] sangat bagus\n[2] luar biasa"
  );
  const [parallelComments, setParallelComments] = useState(true);
  const [maxParallelWorkers, setMaxParallelWorkers] = useState(20);
  const [commentsPreview, setCommentsPreview] = useState(null);
  const [proxyPool, setProxyPool] = useState(null);
  const [proxyLoading, setProxyLoading] = useState(false);
  const [checkLimit, setCheckLimit] = useState(80);
  const [assignRows, setAssignRows] = useState([{ proxyId: "", account: "" }]);
  const [proxyFilter, setProxyFilter] = useState("all");

  const parallelTabConfig = {
    "mass-comment": {
      enabled: parallelComments,
      setEnabled: setParallelComments,
      max: maxParallelWorkers,
      setMax: setMaxParallelWorkers,
    },
    "mass-report": {
      enabled: parallelEkse,
      setEnabled: setParallelEkse,
      max: maxParallelEkse,
      setMax: setMaxParallelEkse,
    },
    "mass-like": {
      enabled: parallelLike,
      setEnabled: setParallelLike,
      max: maxParallelLike,
      setMax: setMaxParallelLike,
    },
    "mass-follow": {
      enabled: parallelFollow,
      setEnabled: setParallelFollow,
      max: maxParallelFollow,
      setMax: setMaxParallelFollow,
    },
    "account-care": {
      enabled: parallelCare,
      setEnabled: setParallelCare,
      max: maxParallelCare,
      setMax: setMaxParallelCare,
    },
  };
  const activeParallel = parallelTabConfig[tab];

  const logText = useMemo(() => {
    if (!activeJob?.logs?.length) return "Belum ada log job.";
    return activeJob.logs.join("\n");
  }, [activeJob]);

  const editingAccountLive = useMemo(
    () => accounts.find((account) => account.name === editingAccountName) || null,
    [accounts, editingAccountName]
  );

  const botIsBusy = useMemo(
    () => hasRunningJob || isJobBusy(activeJob),
    [hasRunningJob, activeJob]
  );

  const validProxies = useMemo(
    () => (proxyPool?.proxies || []).filter((item) => item.status === "valid"),
    [proxyPool]
  );

  const filteredProxies = useMemo(() => {
    const items = proxyPool?.proxies || [];
    if (proxyFilter === "valid") return items.filter((item) => item.status === "valid");
    if (proxyFilter === "invalid") return items.filter((item) => item.status === "invalid");
    if (proxyFilter === "unchecked") return items.filter((item) => item.status === "unchecked");
    return items;
  }, [proxyPool, proxyFilter]);

  const accountOptions = useMemo(
    () => proxyPool?.accounts || accounts.map((item) => item.name),
    [proxyPool, accounts]
  );

  async function checkApiHealth() {
    const health = await api.health();
    setApiOnline(health.online);
    return health.online;
  }

  async function refreshDashboard() {
    const [overviewData, accountsData, jobsData] = await Promise.all([
      api.overview(),
      api.accounts(),
      api.jobs(),
    ]);
    setOverview(overviewData);
    setAccounts(accountsData.accounts || []);
    setLiveCheckedAt(accountsData.live_checked_at || null);
    setJobs(jobsData.jobs || []);
    setHasRunningJob(Boolean(jobsData.has_running_jobs));
    await checkApiHealth();
  }

  async function loadProxyPool() {
    const data = await api.proxyPool();
    setProxyPool(data);
    return data;
  }

  async function handleProxyDownload() {
    setProxyLoading(true);
    setError("");
    setSuccess("");
    try {
      const result = await api.proxyDownload();
      await loadProxyPool();
      setSuccess(`Download OK: ${result.count} proxy dari free-proxy-list.net`);
    } catch (err) {
      setError(err.message);
    } finally {
      setProxyLoading(false);
    }
  }

  async function handleProxyCheck() {
    setProxyLoading(true);
    setError("");
    setSuccess("");
    try {
      const result = await api.proxyCheck({ limit: checkLimit, only_unchecked: true });
      setProxyPool(result);
      setSuccess(
        `${result.message || "Cek selesai"} · valid ${result.valid_count} · invalid ${result.invalid_count}`
      );
    } catch (err) {
      setError(err.message);
    } finally {
      setProxyLoading(false);
    }
  }

  async function handleProxyAssign() {
    const assignments = assignRows
      .filter((row) => row.proxyId && row.account)
      .map((row) => ({ proxy_id: Number(row.proxyId), account: row.account }));
    if (!assignments.length) {
      setError("Pilih proxy dan akun untuk setiap baris assign.");
      return;
    }
    setProxyLoading(true);
    setError("");
    setSuccess("");
    try {
      const result = await api.proxyAssign({ assignments });
      await Promise.all([loadProxyPool(), refreshDashboard()]);
      setSuccess(`Assign OK: ${result.count} akun`);
    } catch (err) {
      setError(err.message);
    } finally {
      setProxyLoading(false);
    }
  }

  function addAssignRow() {
    setAssignRows((rows) => [...rows, { proxyId: "", account: "" }]);
  }

  function updateAssignRow(index, field, value) {
    setAssignRows((rows) =>
      rows.map((row, rowIndex) => (rowIndex === index ? { ...row, [field]: value } : row))
    );
  }

  function removeAssignRow(index) {
    setAssignRows((rows) => (rows.length <= 1 ? rows : rows.filter((_, i) => i !== index)));
  }

  async function runLiveVerify({ silent = false, force = false } = {}) {
    if (liveVerifying || accounts.length === 0) return;
    if (!force && (botIsBusy || hasRunningJob || isJobBusy(activeJob))) return;
    setLiveVerifying(true);
    if (!silent) setError("");
    try {
      const result = await api.liveVerifyAccounts(true);
      if (result.live_verify_skipped) {
        return;
      }
      setAccounts(result.accounts || []);
      setLiveCheckedAt(result.live_checked_at || null);
    } catch (err) {
      if (!silent) {
        setError(err.message);
        if (err.message.includes("Login ulang")) {
          setAuthenticated(false);
        }
      }
    } finally {
      setLiveVerifying(false);
    }
  }

  async function refreshCommentsPreview(content = commentsContent) {
    if (!content.trim()) {
      setCommentsPreview(null);
      return;
    }
    const preview = await api.parseComments(content);
    setCommentsPreview(preview);
  }

  async function loadSuggestedAccountName() {
    const result = await api.suggestAccountName();
    setAccountName(result.name || "");
    setSuggestInfo(result);
  }

  async function loadAccountForEdit(name = editingAccountName) {
    if (!name) {
      setEditAccountDetail(null);
      setEditProxy("");
      return;
    }
    const detail = await api.getAccount(name);
    setEditAccountDetail(detail);
    setEditProxy(detail.proxy_raw || "");
  }

  function openEditAccount(name) {
    setEditingAccountName(name);
    setTab("edit-account");
    loadAccountForEdit(name).catch((err) => setError(err.message));
  }

  async function handleUpdateAccountProxy() {
    if (!editingAccountName) return;
    setLoading(true);
    setError("");
    setSuccess("");
    try {
      const result = await api.updateAccount(editingAccountName, {
        proxy: editProxy.trim() || null,
      });
      setEditAccountDetail(result);
      setEditProxy(result.proxy_raw || "");
      setSuccess(`Proxy akun '${result.name}' berhasil diperbarui.`);
      await refreshDashboard();
    } catch (err) {
      setError(err.message);
      if (err.message.includes("Login ulang")) {
        setAuthenticated(false);
      }
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (!authenticated) return;
    refreshDashboard().catch((err) => setError(err.message));
    refreshCommentsPreview().catch(() => setCommentsPreview(null));
  }, [authenticated]);

  useEffect(() => {
    if (!authenticated) return undefined;
    checkApiHealth().catch(() => setApiOnline(false));
    const timer = setInterval(() => {
      checkApiHealth().catch(() => setApiOnline(false));
    }, 15000);
    return () => clearInterval(timer);
  }, [authenticated]);

  useEffect(() => {
    if (!authenticated) {
      setSystemMetrics(null);
      return undefined;
    }

    let cancelled = false;

    async function pollMetrics() {
      try {
        const data = await api.systemMetrics();
        if (!cancelled) setSystemMetrics(data);
      } catch {
        if (!cancelled) setSystemMetrics(null);
      }
    }

    pollMetrics();
    const intervalMs = hasRunningJob || isJobBusy(activeJob) ? 1000 : 2000;
    const timer = setInterval(pollMetrics, intervalMs);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [authenticated, hasRunningJob, activeJob?.status, activeJob?.id]);

  useEffect(() => {
    if (!authenticated) return;
    if (tab === "add-account") {
      loadSuggestedAccountName().catch((err) => setError(err.message));
    }
    if (tab === "proxy-setup") {
      loadProxyPool().catch((err) => setError(err.message));
    }
    if ((tab === "add-account" || tab === "edit-account") && !botIsBusy) {
      runLiveVerify().catch(() => {});
    }
  }, [authenticated, tab, botIsBusy]);

  useEffect(() => {
    if (!authenticated || (tab !== "add-account" && tab !== "edit-account")) return undefined;
    if (botIsBusy) return undefined;
    const timer = setInterval(() => {
      runLiveVerify().catch(() => {});
    }, 45000);
    return () => clearInterval(timer);
  }, [authenticated, tab, botIsBusy]);

  useEffect(() => {
    if (!authenticated || tab !== "edit-account") return;
    if (!editingAccountName && accounts.length > 0) {
      setEditingAccountName(accounts[0].name);
      return;
    }
    loadAccountForEdit(editingAccountName).catch((err) => setError(err.message));
  }, [authenticated, tab, editingAccountName, accounts]);

  useEffect(() => {
    if (!activeJob || ["completed", "failed"].includes(activeJob.status)) {
      return undefined;
    }

    const timer = setInterval(async () => {
      try {
        const job = await api.job(activeJob.id);
        setActiveJob(job);
        setHasRunningJob(isJobBusy(job));
        if (["completed", "failed"].includes(job.status)) {
          await refreshDashboard();
          if (tab === "add-account" || tab === "edit-account") {
            runLiveVerify({ silent: true }).catch(() => {});
          }
        }
      } catch (err) {
        setError(err.message);
        if (err.message.includes("Login ulang")) {
          setAuthenticated(false);
        }
      }
    }, 1500);

    return () => clearInterval(timer);
  }, [activeJob]);

  async function runJob(starter) {
    setLoading(true);
    setError("");
    try {
      const job = await starter();
      setActiveJob(job);
      setHasRunningJob(true);
      setTab("dashboard");
      await refreshDashboard();
    } catch (err) {
      setError(err.message);
      if (err.message.includes("Login ulang")) {
        setAuthenticated(false);
      }
    } finally {
      setLoading(false);
    }
  }

  async function handleLogout() {
    try {
      await api.logout();
    } catch {
      // ignore
    } finally {
      clearToken();
      setAuthenticated(false);
    }
  }

  async function handleCommentsChange(value) {
    setCommentsContent(value);
    try {
      await refreshCommentsPreview(value);
    } catch (err) {
      setCommentsPreview({ assignment_error: err.message, map: {}, count: 0, active_count: 0 });
    }
  }

  async function handleAddAccount() {
    const name = accountName.trim();
    const session = sessionJson.trim();
    if (!name || name === "menghitung...") {
      setError("Nama akun belum siap. Tunggu sebentar atau refresh halaman.");
      return;
    }
    if (!session) {
      setError("Session JSON wajib diisi.");
      return;
    }

    setLoading(true);
    setError("");
    setSuccess("");
    try {
      const result = await api.addAccount({
        name,
        session_json: session,
        proxy: accountProxy.trim() || null,
      });
      const status = result.session_valid ? "valid" : "perlu dicek";
      setSuccess(
        `Akun '${result.name}' berhasil ditambahkan (user_id: ${result.user_id || "-"}, status cookie: ${status}).`
      );
      setSessionJson("");
      setAccountProxy("");
      await loadSuggestedAccountName();
      await refreshDashboard();
      await runLiveVerify({ silent: true });
    } catch (err) {
      setError(err.message);
      if (err.message.includes("Login ulang")) {
        setAuthenticated(false);
      }
    } finally {
      setLoading(false);
    }
  }

  async function handleSessionFileUpload(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".json")) {
      setError("Hanya file .json yang didukung untuk session.");
      return;
    }
    const text = await file.text();
    setSessionJson(text);
    event.target.value = "";
  }

  async function handleDeleteAccount(name) {
    if (!window.confirm(`Hapus akun '${name}'?`)) return;
    setLoading(true);
    setError("");
    setSuccess("");
    try {
      await api.deleteAccount(name);
      setSuccess(`Akun '${name}' berhasil dihapus.`);
      await refreshDashboard();
      if (tab === "add-account") {
        await loadSuggestedAccountName();
        await runLiveVerify();
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleCommentFileUpload(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".txt")) {
      setError("Hanya file .txt yang didukung.");
      return;
    }
    const text = await file.text();
    await handleCommentsChange(text);
    event.target.value = "";
  }

  if (!authenticated) {
    return <Login onSuccess={() => setAuthenticated(true)} />;
  }

  return (
    <div className={`app-shell ${sidebarCollapsed ? "collapsed" : ""}`}>
      <aside className="sidebar">
        <div className="sidebar-top">
          <div className="brand">
            <span className="brand-text">
              Buzzer<span>OS</span>
            </span>
          </div>
          <button
            className="collapse-btn"
            onClick={() => setSidebarCollapsed((value) => !value)}
            title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {sidebarCollapsed ? "»" : "«"}
          </button>
        </div>

        <p className="sidebar-subtitle">Futuristic IG automation panel</p>

        <div className="nav-list">
          {TABS.map((item) => (
            <button
              key={item.id}
              className={`nav-item ${tab === item.id ? "active" : ""}`}
              onClick={() => setTab(item.id)}
              title={item.label}
            >
              <span className="nav-icon">{item.icon}</span>
              <span className="nav-label">{item.label}</span>
            </button>
          ))}
        </div>

        <div className="sidebar-footer">
          <button className="nav-item btn-danger" onClick={handleLogout}>
            <span className="nav-icon">⏻</span>
            <span className="logout-label">Logout</span>
          </button>
        </div>
      </aside>

      <main className="content">
        <div className="page-header">
          <div>
            <h1>{TABS.find((item) => item.id === tab)?.label}</h1>
            <p>Kontrol semua bot dari dashboard futuristik.</p>
          </div>
          <div className="header-toggles">
            {activeParallel ? (
              <>
                <label className="toggle-row">
                  <input
                    type="checkbox"
                    checked={activeParallel.enabled}
                    onChange={(e) => activeParallel.setEnabled(e.target.checked)}
                  />
                  Paralel queue
                </label>
                {activeParallel.enabled ? (
                  <label className="toggle-row" style={{ gap: 8 }}>
                    <span style={{ fontSize: 13, color: "var(--text-dim)" }}>Max tab (1–20)</span>
                    <input
                      type="number"
                      min={1}
                      max={20}
                      value={activeParallel.max}
                      onChange={(e) => {
                        const value = Number(e.target.value);
                        if (Number.isNaN(value)) return;
                        activeParallel.setMax(Math.min(20, Math.max(1, value)));
                      }}
                      style={{ width: 56, padding: "4px 8px" }}
                    />
                  </label>
                ) : null}
              </>
            ) : null}
            <label className="toggle-row" title="Default mati — browser terlihat lebih ringan untuk pantau. Cek live tetap headless di background.">
              <input
                type="checkbox"
                checked={headless}
                onChange={(e) => setHeadless(e.target.checked)}
              />
              Headless (job saja)
            </label>
          </div>
        </div>

        {error ? <div className="error-box" style={{ marginBottom: 16 }}>{error}</div> : null}
        {success ? <div className="success-box" style={{ marginBottom: 16 }}>{success}</div> : null}

        {tab === "dashboard" && (
          <>
            <div className="grid-4" style={{ marginBottom: 16 }}>
              <div className="card stat-card">
                <h3>Akun</h3>
                <strong>{overview?.accounts_count ?? 0}</strong>
              </div>
              <div className="card stat-card">
                <h3>Gambar</h3>
                <strong>{overview?.images_count ?? 0}</strong>
              </div>
              <div className="card stat-card">
                <h3>Jobs</h3>
                <strong>{jobs.length}</strong>
              </div>
              <div className="card stat-card">
                <h3>API Python</h3>
                <strong
                  className={
                    apiOnline === null
                      ? "api-status-checking"
                      : apiOnline
                        ? "api-status-online"
                        : "api-status-offline"
                  }
                >
                  {apiOnline === null ? "..." : apiOnline ? "ONLINE" : "OFFLINE"}
                </strong>
              </div>
            </div>

            <div className="card system-monitor" style={{ marginBottom: 16 }}>
              <div className="system-monitor-head">
                <h2 style={{ margin: 0 }}>System Monitor</h2>
                <span className="system-monitor-live">LIVE</span>
              </div>
              <p style={{ color: "var(--text-dim)", margin: "8px 0 16px", fontSize: 13 }}>
                Pemantauan real-time CPU & RAM — naik saat bot Playwright membuka tab.
              </p>
              {systemMetrics ? (
                <div className="system-metrics-grid">
                  <div className="metric-block">
                    <div className="metric-label-row">
                      <span>CPU</span>
                      <strong>{Number(systemMetrics.cpu_percent).toFixed(1)}%</strong>
                    </div>
                    <div className="metric-bar">
                      <div
                        className={`metric-fill ${metricTone(systemMetrics.cpu_percent)}`}
                        style={{ width: `${Math.min(systemMetrics.cpu_percent, 100)}%` }}
                      />
                    </div>
                    <span className="metric-subtext">Pemakaian sistem (rata-rata 1 detik)</span>
                  </div>
                  <div className="metric-block">
                    <div className="metric-label-row">
                      <span>RAM</span>
                      <strong>{Number(systemMetrics.memory_percent).toFixed(1)}%</strong>
                    </div>
                    <div className="metric-bar">
                      <div
                        className={`metric-fill ${metricTone(systemMetrics.memory_percent)}`}
                        style={{ width: `${Math.min(systemMetrics.memory_percent, 100)}%` }}
                      />
                    </div>
                    <span className="metric-subtext">
                      {systemMetrics.memory_used_mb} / {systemMetrics.memory_total_mb} MB
                    </span>
                  </div>
                  <div className="metric-block metric-side">
                    <span className="metric-side-label">Playwright</span>
                    <strong className="metric-side-value">
                      {systemMetrics.playwright_processes ?? 0}
                    </strong>
                    <span className="metric-side-hint">proses bot aktif</span>
                  </div>
                </div>
              ) : (
                <p style={{ color: "var(--text-dim)", margin: 0 }}>Memuat data sistem...</p>
              )}
            </div>

            <div className="card">
                <h2 style={{ marginTop: 0 }}>Job Terbaru</h2>
                <div className="job-list">
                  {jobs.length === 0 ? (
                    <p style={{ color: "var(--text-dim)" }}>Belum ada job.</p>
                  ) : (
                    jobs.map((job) => (
                      <div className="job-item" key={job.id}>
                        <div>
                          <strong>{job.name}</strong>
                          <div style={{ marginTop: 6 }}>{statusBadge(job.status)}</div>
                          <div className="job-time-meta">
                            <span>Start: {formatJobTime(job.started_at)}</span>
                            {job.finished_at ? (
                              <span>Finish: {formatJobTime(job.finished_at)}</span>
                            ) : job.status === "running" ? (
                              <span className="job-running-hint">Sedang berjalan...</span>
                            ) : null}
                            {job.started_at && job.finished_at ? (
                              <span>
                                Durasi: {formatJobDuration(job.started_at, job.finished_at)}
                              </span>
                            ) : null}
                          </div>
                        </div>
                        <button onClick={() => setActiveJob(job)}>Lihat log</button>
                      </div>
                    ))
                  )}
                </div>
            </div>

            <div className="card" style={{ marginTop: 16 }}>
              <h2 style={{ marginTop: 0 }}>Log Job</h2>
              {activeJob ? (
                <>
                  <p style={{ color: "var(--text-dim)" }}>
                    {activeJob.name} · {activeJob.id} · {activeJob.status}
                  </p>
                  <div className="job-time-panel">
                    <div>
                      <span className="job-time-label">Start time</span>
                      <strong>{formatJobTime(activeJob.started_at)}</strong>
                    </div>
                    <div>
                      <span className="job-time-label">Finish time</span>
                      <strong>
                        {activeJob.finished_at
                          ? formatJobTime(activeJob.finished_at)
                          : activeJob.status === "running"
                            ? "Berjalan..."
                            : "-"}
                      </strong>
                    </div>
                    <div>
                      <span className="job-time-label">Durasi</span>
                      <strong>
                        {activeJob.started_at && activeJob.finished_at
                          ? formatJobDuration(activeJob.started_at, activeJob.finished_at)
                          : activeJob.status === "running"
                            ? "Berjalan..."
                            : "-"}
                      </strong>
                    </div>
                  </div>
                  <div className="log-box">{logText}</div>
                  {activeJob.result ? (
                    <p style={{ marginTop: 12 }}>
                      Hasil: {activeJob.result.success} berhasil, {activeJob.result.failed} gagal
                    </p>
                  ) : null}
                </>
              ) : (
                <div className="log-box">Pilih job untuk melihat log eksekusi.</div>
              )}
            </div>
          </>
        )}

        {tab === "add-account" && (
          <div className="grid-2 add-account-layout">
            <div className="card form-grid">
            <div>
              <label className="label">Nama akun (otomatis)</label>
              <div className="auto-name-box">
                <span className="auto-name-value">{accountName || "menghitung..."}</span>
                <span className="auto-name-tag">AUTO</span>
              </div>
              <p style={{ color: "var(--text-dim)", margin: "8px 0 0", fontSize: 13 }}>
                Nama di-set sistem dari <code>sessions/akunN.json</code> &{" "}
                <code>proxies/akunN.txt</code>
                {suggestInfo?.existing_akun?.length
                  ? ` · sudah ada: ${suggestInfo.existing_akun.map((n) => `akun${n}`).join(", ")} → berikutnya ${accountName || "-"}`
                  : ` · berikutnya: ${accountName || "akun1"}`}
              </p>
            </div>

            <div>
              <label className="label">Session cookie (EditThisCookie JSON)</label>
              <textarea
                value={sessionJson}
                onChange={(e) => setSessionJson(e.target.value)}
                placeholder='[{"domain": ".instagram.com", "name": "sessionid", ...}]'
                rows={12}
              />
            </div>

            <div className="upload-box">
              <label className="label">Upload file session .json</label>
              <input type="file" accept=".json,application/json" onChange={handleSessionFileUpload} />
            </div>

            <div>
              <label className="label">Proxy (opsional)</label>
              <input
                value={accountProxy}
                onChange={(e) => setAccountProxy(e.target.value)}
                placeholder="http://user:pass@ip:port"
              />
              <p style={{ color: "var(--text-dim)", margin: "8px 0 0", fontSize: 13 }}>
                Disimpan sebagai <code>proxies/{accountName || "nama"}.txt</code>
              </p>
            </div>

            <button
              className="btn btn-glow"
              disabled={
                loading ||
                !accountName.trim() ||
                accountName === "menghitung..." ||
                !sessionJson.trim()
              }
              onClick={handleAddAccount}
            >
              Tambah Akun
            </button>
            </div>

            <div className="card accounts-panel">
              <div className="panel-header">
                <div>
                  <h2 style={{ margin: 0 }}>Daftar Akun</h2>
                  <p className="panel-subtitle">{formatCheckedAt(liveCheckedAt)}</p>
                </div>
                <button
                  className="btn"
                  onClick={() => runLiveVerify()}
                  disabled={loading || liveVerifying || accounts.length === 0 || botIsBusy}
                  title={botIsBusy ? "Ditunda — bot sedang berjalan" : ""}
                >
                  {liveVerifying ? "Mengecek..." : botIsBusy ? "Bot aktif" : "Cek Live"}
                </button>
              </div>
              <p style={{ color: "var(--text-dim)", fontSize: 13, marginTop: 0 }}>
                Status <strong>valid</strong> = dicek real-time lewat browser ke Instagram (bukan
                hanya cek expiry cookie di file).
                {botIsBusy ? " Cek live ditunda saat bot berjalan." : ""}
              </p>
              {accounts.length === 0 ? (
                <p style={{ color: "var(--text-dim)" }}>Belum ada akun terdaftar.</p>
              ) : (
                <table className="accounts-table">
                  <thead>
                    <tr>
                      <th>Slot</th>
                      <th>Nama</th>
                      <th>User ID</th>
                      <th>Proxy</th>
                      <th>Status session</th>
                      <th></th>
                    </tr>
                  </thead>
                  <tbody>
                    {accounts.map((account) => (
                      <tr key={account.name}>
                        <td>{account.slot}</td>
                        <td>{account.name}</td>
                        <td>{account.user_id || "-"}</td>
                        <td>{account.proxy}</td>
                        <td>{accountStatusBadge(account, liveVerifying)}</td>
                        <td className="table-actions">
                          <button
                            className="btn-link"
                            onClick={() => openEditAccount(account.name)}
                            disabled={loading || liveVerifying}
                          >
                            Edit
                          </button>
                          <button
                            className="btn-danger-text"
                            onClick={() => handleDeleteAccount(account.name)}
                            disabled={loading || liveVerifying}
                          >
                            Hapus
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </div>
        )}

        {tab === "edit-account" && (
          <div className="card form-grid">
            {accounts.length === 0 ? (
              <p style={{ color: "var(--text-dim)", margin: 0 }}>
                Belum ada akun. Tambahkan dulu di menu Add Akun.
              </p>
            ) : (
              <>
                <div className="panel-header">
                  <p className="panel-subtitle" style={{ margin: 0 }}>
                    {formatCheckedAt(liveCheckedAt)}
                  </p>
                  <button
                    className="btn"
                    onClick={() => runLiveVerify()}
                    disabled={loading || liveVerifying || botIsBusy}
                    title={botIsBusy ? "Ditunda — bot sedang berjalan" : ""}
                  >
                    {liveVerifying ? "Mengecek..." : botIsBusy ? "Bot aktif" : "Cek Live"}
                  </button>
                </div>

                <div>
                  <label className="label">Pilih akun</label>
                  <div className="select-wrap">
                    <select
                      className="select-field"
                      value={editingAccountName}
                      onChange={(e) => setEditingAccountName(e.target.value)}
                      disabled={loading || liveVerifying}
                    >
                      {accounts.map((account) => (
                        <option key={account.name} value={account.name}>
                          {account.name} · {account.user_id || "tanpa user_id"} ·{" "}
                          {account.check_mode === "live"
                            ? account.session_valid
                              ? "valid"
                              : "invalid"
                            : "belum dicek live"}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                {editAccountDetail ? (
                  <div className="info-panel">
                    <p>
                      <strong>User ID:</strong> {editAccountDetail.user_id || "-"}
                    </p>
                    <p style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                      <strong>Status session:</strong>
                      {editingAccountLive ? (
                        accountStatusBadge(editingAccountLive, liveVerifying)
                      ) : (
                        <span className="badge running">menunggu cek</span>
                      )}
                    </p>
                    {editingAccountLive?.check_mode === "live" &&
                    !editingAccountLive.session_valid &&
                    editingAccountLive.session_error ? (
                      <p className="session-error-hint">{editingAccountLive.session_error}</p>
                    ) : null}
                    <p style={{ color: "var(--text-dim)", fontSize: 13 }}>
                      Proxy saat ini: {editAccountDetail.proxy}
                    </p>
                  </div>
                ) : null}

                <div>
                  <label className="label">Proxy</label>
                  <input
                    value={editProxy}
                    onChange={(e) => setEditProxy(e.target.value)}
                    placeholder="http://user:pass@ip:port (kosongkan untuk hapus proxy)"
                  />
                  <p style={{ color: "var(--text-dim)", margin: "8px 0 0", fontSize: 13 }}>
                    Disimpan ke <code>proxies/{editingAccountName || "nama"}.txt</code>. Kosongkan
                    field lalu simpan untuk menghapus proxy.
                  </p>
                </div>

                <button
                  className="btn btn-glow"
                  disabled={loading || !editingAccountName}
                  onClick={handleUpdateAccountProxy}
                >
                  Simpan Perubahan Proxy
                </button>
              </>
            )}
          </div>
        )}

        {tab === "account-care" && (
          <div className="card form-grid">
            <div>
              <label className="label">Caption postingan</label>
              <input
                value={caption}
                onChange={(e) => setCaption(e.target.value)}
                placeholder="Tulis caption untuk semua akun"
              />
            </div>
            <button
              className="btn btn-glow"
              disabled={loading || !caption.trim()}
              onClick={() =>
                runJob(() =>
                  api.startAccountCare({
                    caption,
                    headless,
                    parallel: parallelCare,
                    max_parallel: maxParallelCare,
                  })
                )
              }
            >
              Jalankan Account Care
            </button>
          </div>
        )}

        {tab === "mass-comment" && (
          <div className="card form-grid">
            <div>
              <label className="label">URL postingan target</label>
              <input
                value={postUrl}
                onChange={(e) => setPostUrl(e.target.value)}
                placeholder="https://www.instagram.com/p/xxxx/ atau /reel/xxxx/"
              />
            </div>

            <div>
              <label className="label">Komentar (worker [n] → akun[n])</label>
              <textarea
                value={commentsContent}
                onChange={(e) => handleCommentsChange(e.target.value)}
                placeholder={
                  "[1] komentar dari akun 1\n[3] komentar dari akun 3\n[2] komentar dari akun 2"
                }
              />
              <p style={{ color: "var(--text-dim)", margin: "8px 0 0", fontSize: 13 }}>
                Setiap <code>[n]</code> dikirim worker <code>akunN</code>. Slot duplikat
                (mis. dua baris <code>[2]</code>) = beberapa komentar berurutan dari akun yang sama.
                Link <code>/reel/</code> otomatis disamakan ke <code>/p/</code> agar tampilan
                komentar sama di semua akun. Mode <strong>Paralel queue</strong>: hingga 20 tab
                Chrome, 1 tab per akun (default terlihat, Headless mati). Jeda 30–60 detik antar
                komentar dalam akun yang sama. Kalau <code>akun3</code> belum ada,{" "}
                <code>[3]</code> ditunda. Proxy opsional — atur di menu <strong>Proxy Setup</strong>.
              </p>
            </div>

            <div className="upload-box">
              <label className="label">Upload file .txt</label>
              <input type="file" accept=".txt,text/plain" onChange={handleCommentFileUpload} />
              <p style={{ color: "var(--text-dim)", margin: "10px 0 0", fontSize: 13 }}>
                File akan langsung dimuat ke form di atas. Tidak lagi pakai comments.txt.
              </p>
            </div>

            {commentsPreview ? (
              <div>
                <label className="label">
                  Preview (                  {commentsPreview.active_count || 0} komentar aktif dari{" "}
                  {commentsPreview.count || 0})
                </label>
                <div className="preview-list">
                  {(commentsPreview.assignments?.length
                    ? commentsPreview.assignments.map((item, index) => (
                        <div className="preview-item" key={`${item.account}-${item.slot}-${index}`}>
                          [{item.slot}] → {item.worker || `akun${item.slot}`} · {item.comment}
                        </div>
                      ))
                    : Object.entries(commentsPreview.map || {}).map(([slot, text]) => (
                        <div className="preview-item" key={slot}>
                          [{slot}] {text}
                        </div>
                      )))}
                </div>
                {commentsPreview.deferred_slots?.length ? (
                  <div className="error-box" style={{ marginTop: 12, borderColor: "rgba(255, 193, 7, 0.35)", background: "rgba(255, 193, 7, 0.08)", color: "#ffe6a7" }}>
                    Worker ditunda (belum ada session):{" "}
                    {commentsPreview.deferred_slots.map((n) => `[${n}]→akun${n}`).join(", ")}
                  </div>
                ) : null}
                {commentsPreview.assignment_error ? (
                  <div className="error-box" style={{ marginTop: 12 }}>
                    {commentsPreview.assignment_error}
                  </div>
                ) : null}
              </div>
            ) : null}

            <button
              className="btn btn-glow"
              disabled={loading || !postUrl.trim() || !commentsContent.trim()}
              onClick={() =>
                runJob(() =>
                  api.startMassComment({
                    post_url: postUrl,
                    comments_content: commentsContent,
                    parallel: parallelComments,
                    max_parallel: maxParallelWorkers,
                    headless,
                  })
                )
              }
            >
              Jalankan Mass Komentar
            </button>
          </div>
        )}

        {tab === "mass-report" && (
          <div className="card form-grid">
            <div>
              <label className="label">Username atau URL profil</label>
              <input
                value={ekseTarget}
                onChange={(e) => setEkseTarget(e.target.value)}
                placeholder="dyandika888 atau https://www.instagram.com/dyandika888/"
              />
              <p style={{ color: "var(--text-dim)", margin: "8px 0 0", fontSize: 13 }}>
                Semua akun membuka profil target, klik menu titik 3 (Options) di samping nama,
                lalu klik <strong>Report</strong> → <strong>Report account</strong> →{" "}
                <strong>It&apos;s posting content that shouldn&apos;t be on Instagram</strong> →{" "}
                <strong>False information</strong> → <strong>Close</strong>. Mode paralel: hingga 20 tab
                Chrome sekaligus (1 tab
                per akun).
              </p>
            </div>
            <button
              className="btn btn-glow"
              disabled={loading || !ekseTarget.trim()}
              onClick={() =>
                runJob(() =>
                  api.startMassReport({
                    target: ekseTarget,
                    parallel: parallelEkse,
                    max_parallel: maxParallelEkse,
                    headless,
                  })
                )
              }
            >
              Jalankan Mass Report
            </button>
          </div>
        )}

        {tab === "mass-like" && (
          <div className="card form-grid">
            <div>
              <label className="label">URL postingan target</label>
              <input
                value={postUrl}
                onChange={(e) => setPostUrl(e.target.value)}
                placeholder="https://www.instagram.com/p/xxxx/ atau /reel/xxxx/"
              />
            </div>
            <button
              className="btn btn-glow"
              disabled={loading || !postUrl.trim()}
              onClick={() =>
                runJob(() =>
                  api.startMassLike({
                    post_url: postUrl,
                    headless,
                    parallel: parallelLike,
                    max_parallel: maxParallelLike,
                  })
                )
              }
            >
              Jalankan Mass Like
            </button>
          </div>
        )}

        {tab === "mass-follow" && (
          <div className="card form-grid">
            <div>
              <label className="label">Username atau URL profil</label>
              <input
                value={followTarget}
                onChange={(e) => setFollowTarget(e.target.value)}
                placeholder="dyandika888 atau https://www.instagram.com/dyandika888/"
              />
            </div>
            <button
              className="btn btn-glow"
              disabled={loading || !followTarget.trim()}
              onClick={() =>
                runJob(() =>
                  api.startMassFollow({
                    target: followTarget,
                    headless,
                    parallel: parallelFollow,
                    max_parallel: maxParallelFollow,
                  })
                )
              }
            >
              Jalankan Mass Follow
            </button>
          </div>
        )}

        {tab === "proxy-setup" && (
          <div className="card form-grid">
            <div>
              <h2 style={{ marginTop: 0 }}>Proxy Setup</h2>
              <p style={{ color: "var(--text-dim)", margin: "0 0 16px", fontSize: 13 }}>
                Sumber:{" "}
                <a href="https://free-proxy-list.net/en/#list" target="_blank" rel="noreferrer">
                  free-proxy-list.net
                </a>
                . Validasi: request ke ipinfo.io <strong>dan</strong> Instagram lewat proxy.
                Format proxy selalu <code>http://ip:port</code> (bukan https://). Assign disimpan
                ke <code>proxies/akunN.txt</code>.
              </p>
            </div>

            <div style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "center" }}>
              <button className="btn btn-glow" disabled={proxyLoading} onClick={handleProxyDownload}>
                1. Download Proxy
              </button>
              <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13 }}>
                Cek max
                <input
                  type="number"
                  min={1}
                  max={300}
                  value={checkLimit}
                  onChange={(e) => setCheckLimit(Number(e.target.value) || 80)}
                  style={{ width: 64, padding: "4px 8px" }}
                />
              </label>
              <button className="btn" disabled={proxyLoading} onClick={handleProxyCheck}>
                2. Cek Valid (ipinfo.io)
              </button>
              <button className="btn" disabled={proxyLoading} onClick={() => loadProxyPool().catch((e) => setError(e.message))}>
                Refresh
              </button>
            </div>

            {proxyPool ? (
              <div className="grid-4" style={{ marginTop: 4 }}>
                <div className="card stat-card">
                  <h3>Total</h3>
                  <strong>{proxyPool.total || 0}</strong>
                </div>
                <div className="card stat-card">
                  <h3>Valid</h3>
                  <strong style={{ color: "#7dffb2" }}>{proxyPool.valid_count || 0}</strong>
                </div>
                <div className="card stat-card">
                  <h3>Invalid</h3>
                  <strong style={{ color: "#ff9eb0" }}>{proxyPool.invalid_count || 0}</strong>
                </div>
                <div className="card stat-card">
                  <h3>Assigned</h3>
                  <strong>{proxyPool.assigned_count || 0}</strong>
                </div>
              </div>
            ) : null}

            <div>
              <div style={{ display: "flex", gap: 12, alignItems: "center", marginBottom: 8 }}>
                <label className="label" style={{ margin: 0 }}>
                  Daftar Proxy
                </label>
                <select
                  value={proxyFilter}
                  onChange={(e) => setProxyFilter(e.target.value)}
                  style={{ padding: "6px 10px" }}
                >
                  <option value="all">Semua</option>
                  <option value="valid">Valid saja</option>
                  <option value="invalid">Invalid</option>
                  <option value="unchecked">Belum dicek</option>
                </select>
              </div>
              <div className="preview-list" style={{ maxHeight: 280, overflow: "auto" }}>
                {filteredProxies.length === 0 ? (
                  <p style={{ color: "var(--text-dim)", margin: 0, fontSize: 13 }}>
                    Belum ada data. Klik Download Proxy dulu.
                  </p>
                ) : (
                  filteredProxies.map((item) => (
                    <div className="preview-item" key={item.id}>
                      <strong>#{item.id}</strong> {item.ip}:{item.port} · {item.country_code} ·{" "}
                      {proxyStatusBadge(item.status)}
                      {item.ipinfo?.ip ? (
                        <span style={{ color: "var(--text-dim)" }}>
                          {" "}
                          · ipinfo {item.ipinfo.ip} ({item.ipinfo.country})
                        </span>
                      ) : null}
                      {item.assigned_to ? (
                        <span style={{ color: "#7dffb2" }}> → {item.assigned_to}</span>
                      ) : null}
                      {item.error ? (
                        <span style={{ color: "#ff9eb0", fontSize: 12 }}> · {item.error}</span>
                      ) : null}
                    </div>
                  ))
                )}
              </div>
            </div>

            <div>
              <h3 style={{ margin: "0 0 12px" }}>3. Assign Proxy ke Akun</h3>
              {assignRows.map((row, index) => (
                <div
                  key={`assign-${index}`}
                  style={{ display: "flex", gap: 12, alignItems: "center", marginBottom: 10, flexWrap: "wrap" }}
                >
                  <select
                    value={row.proxyId}
                    onChange={(e) => updateAssignRow(index, "proxyId", e.target.value)}
                    style={{ minWidth: 280, padding: "8px 10px" }}
                  >
                    <option value="">— Pilih proxy valid —</option>
                    {validProxies.map((item) => (
                      <option key={item.id} value={String(item.id)}>
                        #{item.id} {item.ip}:{item.port} ({item.country_code})
                        {item.assigned_to ? ` · dipakai ${item.assigned_to}` : ""}
                      </option>
                    ))}
                  </select>
                  <span style={{ color: "var(--text-dim)" }}>→</span>
                  <select
                    value={row.account}
                    onChange={(e) => updateAssignRow(index, "account", e.target.value)}
                    style={{ minWidth: 140, padding: "8px 10px" }}
                  >
                    <option value="">— Pilih akun —</option>
                    {accountOptions.map((name) => (
                      <option key={name} value={name}>
                        {name}
                      </option>
                    ))}
                  </select>
                  <button className="btn" type="button" onClick={() => removeAssignRow(index)}>
                    Hapus
                  </button>
                </div>
              ))}
              <div style={{ display: "flex", gap: 12, marginTop: 8 }}>
                <button className="btn" type="button" onClick={addAssignRow}>
                  + Tambah baris
                </button>
                <button className="btn btn-glow" disabled={proxyLoading} onClick={handleProxyAssign}>
                  Simpan Assign
                </button>
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
