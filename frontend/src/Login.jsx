import { useState } from "react";
import { api, setToken } from "./api";

export default function Login({ onSuccess }) {
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(event) {
    event.preventDefault();
    setLoading(true);
    setError("");
    try {
      const result = await api.login(password);
      setToken(result.token);
      onSuccess();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="login-screen">
      <div className="login-glow" />
      <form className="login-card card" onSubmit={handleSubmit}>
        <div className="brand login-brand">
          Buzzer<span>OS</span>
        </div>
        <p className="login-subtitle">Instagram automation control panel</p>

        <label className="label">Password</label>
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder="Masukkan password dashboard"
          autoFocus
        />

        {error ? <div className="error-box">{error}</div> : null}

        <button className="btn btn-glow" disabled={loading || !password.trim()}>
          {loading ? "Memverifikasi..." : "Login"}
        </button>
      </form>
    </div>
  );
}
