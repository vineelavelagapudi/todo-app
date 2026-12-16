import { useEffect, useState } from "react";

const api = async (path, opts = {}) => {
  const r = await fetch(`/api${path}`, {
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  if (r.status === 401) throw new Error("401");
  if (!r.ok) {
    let msg = r.statusText;
    try {
      const j = await r.json();
      msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch {}
    throw new Error(msg);
  }
  return r.status === 204 ? null : r.json();
};

// Open-Meteo WMO weather codes (subset)
const WMO = {
  0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog", 48: "Fog",
  51: "Drizzle", 53: "Drizzle", 55: "Drizzle", 61: "Rain", 63: "Rain", 65: "Heavy rain",
  80: "Showers", 81: "Showers", 82: "Heavy showers", 95: "Thunderstorm",
};

export default function App() {
  const [user, setUser] = useState(null);
  const [cfg, setCfg] = useState({ google: false, dev_login: false });
  const [loading, setLoading] = useState(true);
  const [tasks, setTasks] = useState([]);
  const [filter, setFilter] = useState("");
  const [title, setTitle] = useState("");
  const [weather, setWeather] = useState(null);
  const [chat, setChat] = useState({ input: "", reply: "", busy: false });
  const [token, setToken] = useState("");
  const [error, setError] = useState("");

  const load = (f = filter) =>
    api(`/tasks${f ? `?status=${f}` : ""}`).then(setTasks).catch((e) => setError(e.message));

  useEffect(() => {
    api("/auth/config").then(setCfg).catch(() => {});
    api("/auth/me").then(setUser).catch(() => {}).finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (user) {
      load();
      api("/weather").then(setWeather).catch(() => {});
    }
  }, [user]);

  if (loading) return <main><p>Loading…</p></main>;

  if (!user)
    return (
      <main>
        <h1>AI To-Do</h1>
        <div className="card login">
          {cfg.google && <a className="btn" href="/api/auth/login">Sign in with Google</a>}
          {cfg.dev_login && <a className="btn" href="/api/auth/dev-login">Dev login (local only)</a>}
          {!cfg.google && !cfg.dev_login && (
            <p>No login configured. Set <code>GOOGLE_CLIENT_ID</code> / <code>GOOGLE_CLIENT_SECRET</code> or <code>DEV_LOGIN=true</code>.</p>
          )}
        </div>
      </main>
    );

  const run = (fn) => async (...a) => {
    setError("");
    try { await fn(...a); } catch (e) { setError(e.message); }
  };

  const add = run(async (e) => {
    e.preventDefault();
    await api("/tasks", { method: "POST", body: JSON.stringify({ title }) });
    setTitle("");
    await load();
  });
  const update = run(async (t, patch) => {
    await api(`/tasks/${t.id}`, { method: "PUT", body: JSON.stringify(patch) });
    await load();
  });
  const rename = (t) => {
    const next = window.prompt("Edit task", t.title);
    if (next && next.trim() && next !== t.title) update(t, { title: next.trim() });
  };
  const remove = run(async (t) => {
    await api(`/tasks/${t.id}`, { method: "DELETE" });
    await load();
  });
  const ask = run(async (e) => {
    e.preventDefault();
    setChat((c) => ({ ...c, busy: true }));
    try {
      const r = await api("/agent/chat", { method: "POST", body: JSON.stringify({ message: chat.input }) });
      setChat({ input: "", reply: r.reply, busy: false });
      await load();
    } catch (err) {
      setChat((c) => ({ ...c, busy: false }));
      throw err;
    }
  });
  const getToken = run(async () => setToken((await api("/auth/token", { method: "POST" })).token));
  const logout = async () => {
    await api("/auth/logout", { method: "POST" });
    setUser(null);
    setTasks([]);
  };

  return (
    <main>
      <header>
        <div>
          <h1>To-Do</h1>
          <small>
            {user.email}
            {weather && ` · Hyderabad ${weather.temperature_2m}°C, ${WMO[weather.weather_code] ?? "—"}, wind ${weather.wind_speed_10m} km/h`}
          </small>
        </div>
        <button className="ghost" onClick={logout}>Log out</button>
      </header>

      {error && <p className="error">{error}</p>}

      <div className="card">
        <form className="row" onSubmit={add}>
          <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="New task" required maxLength={200} />
          <button>Add</button>
        </form>
        <p>
          Filter:{" "}
          <select value={filter} onChange={(e) => { setFilter(e.target.value); load(e.target.value); }}>
            <option value="">all</option><option>todo</option><option>doing</option><option>done</option>
          </select>
        </p>
        <ul>
          {tasks.map((t) => (
            <li key={t.id}>
              <select value={t.status} onChange={(e) => update(t, { status: e.target.value })}>
                <option>todo</option><option>doing</option><option>done</option>
              </select>
              <span className={`title ${t.status === "done" ? "done" : ""}`}>{t.title}</span>
              <button className="ghost" onClick={() => rename(t)}>Edit</button>
              <button className="danger" onClick={() => remove(t)}>✕</button>
            </li>
          ))}
          {tasks.length === 0 && <li><small>No tasks yet.</small></li>}
        </ul>
      </div>

      <div className="card">
        <h3>Ask the agent</h3>
        <form className="row" onSubmit={ask}>
          <input value={chat.input} onChange={(e) => setChat({ ...chat, input: e.target.value })}
                 placeholder='e.g. "add buy milk and mark Learn Docker done"' required />
          <button disabled={chat.busy}>{chat.busy ? "…" : "Send"}</button>
        </form>
        {chat.reply && <p>{chat.reply}</p>}
      </div>

      <div className="card">
        <button className="ghost" onClick={getToken}>Get API token (Postman / MCP)</button>
        {token && <p><code>{token}</code></p>}
      </div>
    </main>
  );
}
