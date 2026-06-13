import { useEffect, useMemo, useRef, useState } from "react";
import { api, clearToken, isLoggedIn } from "./api";
import Login from "./Login";
import "./App.css";

const LIVE_UI_REFRESH_MS = 30 * 60 * 1000;

const TABS = [
  { id: "dashboard", label: "Dashboard", icon: "◈" },
  { id: "mass-comment", label: "Mass Komentar", icon: "◉" },
  { id: "mass-like", label: "Mass Like", icon: "♥" },
  { id: "mass-follow", label: "Mass Follow", icon: "↗" },
  { id: "mass-report", label: "Mass Report", icon: "⤴" },
  { id: "account-care", label: "Account Care", icon: "◎" },
  { id: "edit-account", label: "Edit Akun", icon: "✎" },
  { id: "add-account", label: "Add Akun", icon: "+" },
];

function accountStatusBadge(account) {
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

function statusBadge(status) {
  if (status === "completed") return <span className="badge ok">completed</span>;
  if (status === "failed") return <span className="badge fail">failed</span>;
  if (status === "running") return <span className="badge running">running</span>;
  return <span className="badge">{status}</span>;
}

export default function App() {
  const [authenticated, setAuthenticated] = useState(isLoggedIn());
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [tab, setTab] = useState("dashboard");
  const [overview, setOverview] = useState(null);
  const [accounts, setAccounts] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [activeJob, setActiveJob] = useState(null);
  const [headless, setHeadless] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [accountName, setAccountName] = useState("");
  const [accountUsername, setAccountUsername] = useState("");
  const [sessionJson, setSessionJson] = useState("");
  const [accountProxy, setAccountProxy] = useState("");
  const [suggestInfo, setSuggestInfo] = useState(null);
  const [editingAccountName, setEditingAccountName] = useState("");
  const [editProxy, setEditProxy] = useState("");
  const [editAccountUsername, setEditAccountUsername] = useState("");
  const [editAccountDetail, setEditAccountDetail] = useState(null);
  const [liveCheckedAt, setLiveCheckedAt] = useState(null);
  const [liveVerifying, setLiveVerifying] = useState(false);
  const liveVerifyingRef = useRef(false);
  const [apiOnline, setApiOnline] = useState(null);
  const [hasRunningJob, setHasRunningJob] = useState(false);
  const [databaseEnabled, setDatabaseEnabled] = useState(false);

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
  const [careImages, setCareImages] = useState([]);
  const [careImagesInfo, setCareImagesInfo] = useState(null);
  const [commentsContent, setCommentsContent] = useState(
    "[1] sangat bagus\n[2] luar biasa"
  );
  const [parallelComments, setParallelComments] = useState(true);
  const [maxParallelWorkers, setMaxParallelWorkers] = useState(20);
  const [singleAccountComments, setSingleAccountComments] = useState(false);
  const [commentsPreview, setCommentsPreview] = useState(null);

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

  async function checkApiHealth() {
    const health = await api.health();
    setApiOnline(health.online);
    return health.online;
  }

  async function refreshDashboard() {
    if (liveVerifyingRef.current) return;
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
    setDatabaseEnabled(Boolean(overviewData.database_enabled || jobsData.database_enabled));
    await checkApiHealth();
  }

  async function runLiveVerify({ silent = false, force = false } = {}) {
    if (liveVerifying || accounts.length === 0) return;
    if (!force && (botIsBusy || hasRunningJob || isJobBusy(activeJob))) return;
    setLiveVerifying(true);
    if (!silent) {
      setError("");
      setSuccess("");
    }
    try {
      const result = await api.liveVerifyAccounts(headless);
      if (result.live_verify_skipped) {
        if (!silent) {
          setError(result.live_verify_reason || "Cek live ditunda.");
        }
        return;
      }
      setAccounts(result.accounts || []);
      setLiveCheckedAt(result.live_checked_at || null);
      if (!silent) {
        setSuccess("Cek live selesai.");
      }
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

  async function refreshCommentsPreview(
    content = commentsContent,
    singleAccount = singleAccountComments
  ) {
    if (!content.trim()) {
      setCommentsPreview(null);
      return;
    }
    const preview = await api.parseComments(content, singleAccount);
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
      setEditAccountUsername("");
      return;
    }
    const detail = await api.getAccount(name);
    setEditAccountDetail(detail);
    setEditProxy(detail.proxy_raw || "");
    setEditAccountUsername(detail.account_username || "");
  }

  function openEditAccount(name) {
    setEditingAccountName(name);
    setTab("edit-account");
    loadAccountForEdit(name).catch((err) => setError(err.message));
  }

  async function handleUpdateAccount() {
    if (!editingAccountName) return;
    const username = editAccountUsername.trim();
    if (!username) {
      setError("Username akun wajib diisi.");
      return;
    }
    setLoading(true);
    setError("");
    setSuccess("");
    try {
      const result = await api.updateAccount(editingAccountName, {
        account_username: username,
        proxy: editProxy.trim() || null,
        update_proxy: true,
      });
      setEditAccountDetail(result);
      setEditProxy(result.proxy_raw || "");
      setEditAccountUsername(result.account_username || "");
      setSuccess(`Akun '${result.name}' (@${result.account_username}) berhasil diperbarui.`);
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
    liveVerifyingRef.current = liveVerifying;
  }, [liveVerifying]);

  useEffect(() => {
    if (!authenticated) return;
    refreshDashboard().catch((err) => setError(err.message));
    refreshCommentsPreview().catch(() => setCommentsPreview(null));
  }, [authenticated]);

  useEffect(() => {
    if (!authenticated || accounts.length === 0 || liveVerifying) return undefined;
    const needsLive = accounts.some((account) => account.check_mode !== "live");
    if (!needsLive) return undefined;
    const timer = setInterval(() => {
      refreshDashboard().catch(() => {});
    }, 10000);
    return () => clearInterval(timer);
  }, [authenticated, accounts, liveVerifying]);

  useEffect(() => {
    if (!authenticated) return undefined;
    checkApiHealth().catch(() => setApiOnline(false));
    const timer = setInterval(() => {
      checkApiHealth().catch(() => setApiOnline(false));
    }, 15000);
    return () => clearInterval(timer);
  }, [authenticated]);

  useEffect(() => {
    if (!authenticated) return;
    if (tab === "add-account") {
      loadSuggestedAccountName().catch((err) => setError(err.message));
    }
  }, [authenticated, tab]);

  useEffect(() => {
    if (!authenticated || tab !== "account-care") return;
    loadCareImages().catch(() => {
      setCareImages([]);
      setCareImagesInfo(null);
    });
  }, [authenticated, tab]);

  async function loadCareImages() {
    const data = await api.images();
    setCareImages(data.images || []);
    setCareImagesInfo(data);
    return data;
  }

  async function handleDeleteCareImage(image) {
    if (
      !window.confirm(
        `Hapus gambar '${image.name}'?\n\nGambar di atasnya akan otomatis digeser nomornya.`
      )
    ) {
      return;
    }
    setLoading(true);
    setError("");
    setSuccess("");
    try {
      const result = await api.deleteImage(image.name);
      setCareImages(result.images || []);
      setCareImagesInfo(result);
      let message = `Gambar '${result.deleted}' berhasil dihapus.`;
      if (result.renumbered?.length) {
        const shifts = result.renumbered.map((item) => `${item.from} → ${item.to}`).join(", ");
        message += ` Renumber: ${shifts}.`;
      }
      setSuccess(message);
      await refreshDashboard();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleCareImageUpload(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    setLoading(true);
    setError("");
    setSuccess("");
    try {
      const result = await api.uploadImage(file);
      setCareImages(result.images || []);
      setCareImagesInfo(result);
      const uploaded = result.uploaded?.name || "gambar baru";
      setSuccess(`Upload berhasil disimpan sebagai '${uploaded}'.`);
      await refreshDashboard();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
      event.target.value = "";
    }
  }

  useEffect(() => {
    if (!authenticated) return undefined;
    const timer = setInterval(() => {
      refreshDashboard().catch(() => {});
    }, LIVE_UI_REFRESH_MS);
    return () => clearInterval(timer);
  }, [authenticated]);

  useEffect(() => {
    if (!authenticated || tab !== "edit-account") return;
    if (!editingAccountName && accounts.length > 0) {
      setEditingAccountName(accounts[0].name);
    }
  }, [authenticated, tab, accounts.length, editingAccountName]);

  useEffect(() => {
    if (!authenticated || tab !== "edit-account" || !editingAccountName) return;
    loadAccountForEdit(editingAccountName).catch((err) => setError(err.message));
  }, [authenticated, tab, editingAccountName]);

  useEffect(() => {
    if (!authenticated) return;
    refreshCommentsPreview(commentsContent, singleAccountComments).catch(() =>
      setCommentsPreview(null)
    );
  }, [singleAccountComments]);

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
    const username = accountUsername.trim();
    const session = sessionJson.trim();
    if (!name || name === "menghitung...") {
      setError("Nama akun belum siap. Tunggu sebentar atau refresh halaman.");
      return;
    }
    if (!username) {
      setError("Username akun wajib diisi.");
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
        account_username: username,
        session_json: session,
        proxy: accountProxy.trim() || null,
      });
      const status = result.session_valid ? "valid" : "perlu dicek";
      setSuccess(
        `Akun '${result.name}' (@${result.account_username}) berhasil ditambahkan (user_id: ${result.user_id || "-"}, status cookie: ${status}).`
      );
      setSessionJson("");
      setAccountProxy("");
      setAccountUsername("");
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

  async function handleDeleteJob(job) {
    if (job.status === "running" || job.status === "queued") {
      setError("Job masih berjalan. Tunggu selesai dulu.");
      return;
    }
    if (
      !window.confirm(
        `Hapus log job "${job.name}" (${job.id})?\n\nTindakan ini tidak bisa dibatalkan.`
      )
    ) {
      return;
    }
    setLoading(true);
    setError("");
    setSuccess("");
    try {
      await api.deleteJob(job.id);
      if (activeJob?.id === job.id) {
        setActiveJob(null);
      }
      setSuccess(`Log job '${job.name}' berhasil dihapus.`);
      await refreshDashboard();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleClearAllLogs() {
    if (botIsBusy) {
      setError("Ada job yang masih berjalan. Tunggu selesai dulu.");
      return;
    }
    if (
      !window.confirm(
        "Hapus semua log job?\n\nLog di memori dan PostgreSQL akan dihapus permanen."
      )
    ) {
      return;
    }
    setLoading(true);
    setError("");
    setSuccess("");
    try {
      const result = await api.clearJobs();
      setActiveJob(null);
      const total = (result.cleared_memory || 0) + (result.cleared_database || 0);
      setSuccess(`Semua log berhasil dihapus (${total} entri).`);
      await refreshDashboard();
    } catch (err) {
      setError(err.message);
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
    if (!window.confirm(`Hapus akun '${name}'? Akun di bawahnya akan otomatis digeser nomornya.`)) return;
    setLoading(true);
    setError("");
    setSuccess("");
    try {
      const result = await api.deleteAccount(name);
      let message = `Akun '${result.deleted}' berhasil dihapus.`;
      if (result.renumbered?.length) {
        const shifts = result.renumbered
          .map((item) => `${item.from} → ${item.to}`)
          .join(", ");
        message += ` Renumber: ${shifts}.`;
      }
      setSuccess(message);
      if (editingAccountName === name) {
        setEditingAccountName("");
        setEditAccountDetail(null);
      }
      await refreshDashboard();
      if (tab === "add-account") {
        await loadSuggestedAccountName();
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
              Empas <span>Guard</span>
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
            {tab === "mass-comment" ? (
              <label className="toggle-row">
                <input
                  type="checkbox"
                  checked={singleAccountComments}
                  onChange={(e) => setSingleAccountComments(e.target.checked)}
                />
                Satu akun (akun1)
              </label>
            ) : null}
            {tab !== "dashboard" ? (
              <label className="toggle-row">
                <input
                  type="checkbox"
                  checked={headless}
                  onChange={(e) => setHeadless(e.target.checked)}
                />
                Headless browser
              </label>
            ) : null}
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
                <h3>PostgreSQL</h3>
                <strong className={databaseEnabled ? "api-status-online" : "api-status-offline"}>
                  {databaseEnabled ? "AKTIF" : "OFF"}
                </strong>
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

            <div className="card">
                <div className="panel-header">
                  <h2 style={{ margin: 0 }}>Job Terbaru</h2>
                  <button
                    className="btn btn-danger-text"
                    disabled={loading || jobs.length === 0 || botIsBusy}
                    onClick={handleClearAllLogs}
                    title={botIsBusy ? "Tunggu job selesai" : "Hapus semua log"}
                  >
                    Hapus Semua Log
                  </button>
                </div>
                <div className="job-list">
                  {jobs.length === 0 ? (
                    <p style={{ color: "var(--text-dim)" }}>Belum ada job.</p>
                  ) : (
                    jobs.map((job) => (
                      <div className="job-item" key={job.id}>
                        <div>
                          <strong>{job.name}</strong>
                          <div style={{ marginTop: 6 }}>{statusBadge(job.status)}</div>
                        </div>
                        <div className="job-item-actions">
                          <button onClick={() => setActiveJob(job)}>Lihat log</button>
                          <button
                            className="btn-danger-text"
                            disabled={loading || job.status === "running" || job.status === "queued"}
                            onClick={() => handleDeleteJob(job)}
                            title={
                              job.status === "running" || job.status === "queued"
                                ? "Tunggu job selesai"
                                : "Hapus log job ini"
                            }
                          >
                            Hapus
                          </button>
                        </div>
                      </div>
                    ))
                  )}
                </div>
            </div>

            <div className="card" style={{ marginTop: 16 }}>
              <div className="panel-header">
                <h2 style={{ marginTop: 0, marginBottom: 0 }}>Log Job</h2>
                {activeJob ? (
                  <button
                    className="btn btn-danger-text"
                    disabled={
                      loading ||
                      activeJob.status === "running" ||
                      activeJob.status === "queued"
                    }
                    onClick={() => handleDeleteJob(activeJob)}
                  >
                    Hapus Log Ini
                  </button>
                ) : null}
              </div>
              {activeJob ? (
                <>
                  <p style={{ color: "var(--text-dim)" }}>
                    {activeJob.name} · {activeJob.id} · {activeJob.status}
                  </p>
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
              <label className="label">Username akun</label>
              <input
                value={accountUsername}
                onChange={(e) => setAccountUsername(e.target.value)}
                placeholder="contoh: lotanarun"
              />
              <p style={{ color: "var(--text-dim)", margin: "8px 0 0", fontSize: 13 }}>
                Penanda manual untuk mengenali session ini (bukan nama file <code>akunN</code>).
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
                !accountUsername.trim() ||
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
                  onClick={() => runLiveVerify({ force: true })}
                  disabled={loading || liveVerifying || accounts.length === 0 || botIsBusy}
                  title={botIsBusy ? "Ditunda — bot sedang berjalan" : ""}
                >
                  {liveVerifying ? "Mengecek..." : botIsBusy ? "Bot aktif" : "Cek Live"}
                </button>
              </div>
              <p style={{ color: "var(--text-dim)", fontSize: 13, marginTop: 0 }}>
                Status <strong>valid</strong> = dicek real-time lewat browser ke beranda, inbox,
                dan halaman postingan. Cek live otomatis berjalan tiap 30 menit.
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
                      <th>Username akun</th>
                      <th>User ID</th>
                      <th>Proxy</th>
                      <th>Status</th>
                      <th></th>
                    </tr>
                  </thead>
                  <tbody>
                    {accounts.map((account) => (
                      <tr key={account.name}>
                        <td>{account.slot}</td>
                        <td>{account.name}</td>
                        <td>{account.account_username ? `@${account.account_username}` : "-"}</td>
                        <td>{account.user_id || "-"}</td>
                        <td>{account.proxy}</td>
                        <td>{accountStatusBadge(account)}</td>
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
                    onClick={() => runLiveVerify({ force: true })}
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
                          {account.account_username ? `@${account.account_username}` : account.name} ·{" "}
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
                      <strong>Username akun:</strong>{" "}
                      {editAccountDetail.account_username
                        ? `@${editAccountDetail.account_username}`
                        : "-"}
                    </p>
                    <p>
                      <strong>User ID:</strong> {editAccountDetail.user_id || "-"}
                    </p>
                    <p style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                      <strong>Status session:</strong>
                      {editingAccountLive ? (
                        accountStatusBadge(editingAccountLive)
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
                  <label className="label">Username akun</label>
                  <input
                    value={editAccountUsername}
                    onChange={(e) => setEditAccountUsername(e.target.value)}
                    placeholder="contoh: lotanarun"
                  />
                  <p style={{ color: "var(--text-dim)", margin: "8px 0 0", fontSize: 13 }}>
                    Penanda manual untuk mengenali session ini saat status invalid.
                  </p>
                </div>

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
                  disabled={loading || !editingAccountName || !editAccountUsername.trim()}
                  onClick={handleUpdateAccount}
                >
                  Simpan Perubahan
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

            <div>
              <div className="image-grid-toolbar">
                <div>
                  <label className="label" style={{ marginBottom: 4 }}>
                    Gambar di image-source ({careImages.length || 0})
                  </label>
                  <p style={{ color: "var(--text-dim)", margin: 0, fontSize: 13 }}>
                    Upload otomatis dinamai{" "}
                    <code>{careImagesInfo?.suggested_name || "images1.jpg"}</code>
                    {careImagesInfo?.existing_numbers?.length
                      ? ` · sudah ada: ${careImagesInfo.existing_numbers.map((n) => `images${n}`).join(", ")}`
                      : ""}
                  </p>
                </div>
                <label className="btn btn-glow image-upload-btn">
                  Upload Gambar
                  <input
                    type="file"
                    accept=".jpg,.jpeg,.png,.webp,.gif,image/jpeg,image/png,image/webp,image/gif"
                    onChange={handleCareImageUpload}
                    disabled={loading}
                    hidden
                  />
                </label>
              </div>
              <p style={{ color: "var(--text-dim)", margin: "0 0 12px", fontSize: 13 }}>
                Account Care memilih gambar secara acak dari folder ini per akun.
                {careImagesInfo?.folder ? (
                  <>
                    {" "}
                    Folder: <code>{careImagesInfo.folder}</code>
                  </>
                ) : null}
              </p>
              {careImages.length === 0 ? (
                <div className="image-grid-empty">
                  {careImagesInfo?.error ||
                    "Belum ada gambar. Upload file .jpg / .png / .webp / .gif."}
                </div>
              ) : (
                <div className="image-grid">
                  {careImages.map((image) => (
                    <figure className="image-grid-item" key={image.name}>
                      <button
                        type="button"
                        className="image-grid-delete"
                        onClick={() => handleDeleteCareImage(image)}
                        disabled={loading || !image.managed}
                        title={
                          image.managed
                            ? `Hapus ${image.name}`
                            : "Hanya file imagesN yang bisa dihapus lewat sistem"
                        }
                        aria-label={`Hapus ${image.name}`}
                      >
                        🗑
                      </button>
                      <img
                        src={image.url}
                        alt={image.name}
                        loading="lazy"
                        onError={(event) => {
                          event.currentTarget.style.opacity = "0.35";
                        }}
                      />
                      <figcaption title={image.name}>{image.name}</figcaption>
                    </figure>
                  ))}
                </div>
              )}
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
                placeholder="https://www.instagram.com/p/xxxx/"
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
                (mis. dua baris <code>[2]</code>) = beberapa komentar berurutan dari akun yang sama
                dengan jeda 30–60 detik antar komentar/akun. Urutan eksekusi mengikuti nomor slot.
                Kalau <code>akun3</code> belum ada, <code>[3]</code> ditunda.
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
                  Preview ({commentsPreview.active_count || 0} komentar aktif dari{" "}
                  {commentsPreview.count || 0})
                  {commentsPreview.single_account ? " — mode satu akun" : ""}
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
                    single_account: singleAccountComments,
                    headless,
                    parallel: parallelComments,
                    max_parallel: maxParallelWorkers,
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
                Semua akun membuka profil target, klik menu titik 3 (Options), lalu{" "}
                <strong>Report</strong> → <strong>Report account</strong> →{" "}
                <strong>It&apos;s posting content that shouldn&apos;t be on Instagram</strong> →{" "}
                <strong>False information</strong> → <strong>Close</strong>. Mode paralel: hingga
                20 tab Chrome sekaligus.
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
                placeholder="https://www.instagram.com/p/xxxx/"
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
      </main>
    </div>
  );
}
