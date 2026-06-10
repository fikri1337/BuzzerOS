const TOKEN_KEY = "buzzeros_token";

function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token) {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken() {
  localStorage.removeItem(TOKEN_KEY);
}

export function isLoggedIn() {
  return Boolean(getToken());
}

function formatApiError(data, status) {
  const detail = data?.detail;
  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (typeof item === "string") return item;
        const field = Array.isArray(item.loc) ? item.loc.slice(1).join(".") : "";
        return field ? `${field}: ${item.msg}` : item.msg;
      })
      .join(" · ");
  }
  if (status === 422) {
    return "Data tidak valid. Pastikan nama akun otomatis sudah terisi dan session JSON benar.";
  }
  if (status === 500) {
    return "Server error. Coba restart API atau periksa format session.";
  }
  return data?.message || "Request gagal";
}

async function request(path, options = {}) {
  const headers = {
    "Content-Type": "application/json",
    ...(options.headers || {}),
  };

  const token = getToken();
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  let response;
  try {
    response = await fetch(path, {
      ...options,
      headers,
    });
  } catch {
    throw new Error("Tidak bisa hubungi server. Pastikan API jalan di port 8000.");
  }

  const data = await response.json().catch(() => ({}));
  if (response.status === 401) {
    clearToken();
    throw new Error(formatApiError(data, response.status) || "Session habis. Login ulang.");
  }
  if (!response.ok) {
    throw new Error(formatApiError(data, response.status));
  }
  return data;
}

export const api = {
  health: async () => {
    try {
      const response = await fetch("/api/health");
      if (!response.ok) {
        return { online: false };
      }
      const data = await response.json();
      return {
        online: data.status === "ok",
        status: data.status,
        service: data.service,
      };
    } catch {
      return { online: false };
    }
  },
  login: (password) =>
    request("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ password }),
    }),
  logout: () =>
    request("/api/auth/logout", {
      method: "POST",
    }),
  me: () => request("/api/auth/me"),
  overview: () => request("/api/overview"),
  accounts: () => request("/api/accounts"),
  liveVerifyAccounts: (headless = false) =>
    request("/api/accounts/live-verify", {
      method: "POST",
      body: JSON.stringify({ headless }),
    }),
  suggestAccountName: () => request("/api/accounts/suggest-name"),
  getAccount: (name) => request(`/api/accounts/${encodeURIComponent(name)}`),
  updateAccount: (name, payload) =>
    request(`/api/accounts/${encodeURIComponent(name)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  addAccount: (payload) =>
    request("/api/accounts", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteAccount: (name) =>
    request(`/api/accounts/${encodeURIComponent(name)}`, {
      method: "DELETE",
    }),
  parseComments: (content) =>
    request("/api/comments/parse", {
      method: "POST",
      body: JSON.stringify({ content }),
    }),
  images: () => request("/api/images"),
  jobs: () => request("/api/jobs"),
  job: (id) => request(`/api/jobs/${id}`),
  systemMetrics: () => request("/api/system/metrics"),
  startAccountCare: (payload) =>
    request("/api/jobs/account-care", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  startMassComment: (payload) =>
    request("/api/jobs/mass-comment", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  startMassLike: (payload) =>
    request("/api/jobs/mass-like", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  startMassFollow: (payload) =>
    request("/api/jobs/mass-follow", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  startMassReport: (payload) =>
    request("/api/jobs/mass-report", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  proxyPool: () => request("/api/proxy-setup/pool"),
  proxyDownload: () =>
    request("/api/proxy-setup/download", {
      method: "POST",
    }),
  proxyCheck: (payload) =>
    request("/api/proxy-setup/check", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  proxyAssign: (payload) =>
    request("/api/proxy-setup/assign", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
