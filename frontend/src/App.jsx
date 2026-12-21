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

const PALETTE = ["blue", "red", "amber", "green", "violet"];
const PROGRESS = { todo: 0, doing: 50, done: 100 };
const STATUS_LABEL = { todo: "To-Do", doing: "In progress", done: "Done" };
const NEXT_STATUS = { todo: "doing", doing: "done", done: "todo" };
const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

const pad = (n) => String(n).padStart(2, "0");
const iso = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const parseISO = (s) => {
  const [y, m, d] = s.split("-").map(Number);
  return new Date(y, m - 1, d);
};
const startOfWeek = (d) => {
  const x = new Date(d);
  x.setDate(x.getDate() - ((x.getDay() + 6) % 7)); // Monday first
  x.setHours(0, 0, 0, 0);
  return x;
};
const greeting = () => {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
};
const prettyDate = (s) =>
  s ? parseISO(s).toLocaleDateString(undefined, { day: "numeric", month: "short" }) : "No date";

function TaskModal({ task, defaultDate, onClose, onSave, onDelete }) {
  const [form, setForm] = useState({
    title: task?.title ?? "",
    description: task?.description ?? "",
    due_date: task?.due_date ?? defaultDate ?? "",
    status: task?.status ?? "todo",
  });
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  return (
    <div className="overlay" onClick={onClose}>
      <form
        className="sheet"
        onClick={(e) => e.stopPropagation()}
        onSubmit={(e) => {
          e.preventDefault();
          onSave(form);
        }}
      >
        <h3>{task ? "Edit task" : "New task"}</h3>
        <label>
          Title
          <input value={form.title} onChange={set("title")} maxLength={200} required autoFocus />
        </label>
        <label>
          Description
          <textarea value={form.description} onChange={set("description")} rows={3} maxLength={2000} />
        </label>
        <label>
          Due date
          <input type="date" value={form.due_date} onChange={set("due_date")} />
        </label>
        {task && (
          <label>
            Status
            <select value={form.status} onChange={set("status")}>
              <option value="todo">To-Do</option>
              <option value="doing">In progress</option>
              <option value="done">Done</option>
            </select>
          </label>
        )}
        <div className="actions">
          {task && (
            <button type="button" className="danger" onClick={() => onDelete(task)}>
              Delete task
            </button>
          )}
          <span className="spacer" />
          <button type="button" className="ghost" onClick={onClose}>Cancel</button>
          <button type="submit">Save task</button>
        </div>
      </form>
    </div>
  );
}

export default function App() {
  const [user, setUser] = useState(null);
  const [cfg, setCfg] = useState({ google: false, dev_login: false });
  const [loading, setLoading] = useState(true);
  const [tasks, setTasks] = useState([]);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState(null); // null | "all" | todo | doing | done
  const [selected, setSelected] = useState(iso(new Date()));
  const [weekOffset, setWeekOffset] = useState(0);
  const [modal, setModal] = useState(null); // { task } (task null = new)
  const [menu, setMenu] = useState(false);
  const [weather, setWeather] = useState(null);
  const [chat, setChat] = useState({ input: "", reply: "", busy: false });
  const [token, setToken] = useState("");
  const [error, setError] = useState("");

  const load = () => api("/tasks").then(setTasks).catch((e) => setError(e.message));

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

  if (loading) return <main className="login-page"><p>Loading…</p></main>;

  if (!user)
    return (
      <main className="login-page">
        <div className="phone login">
          <h1>AI To-Do</h1>
          <p className="muted">Plan your day, track progress, and let the agent do the typing.</p>
          {cfg.google && <a className="btn" href="/api/auth/login">Sign in with Google</a>}
          {cfg.dev_login && <a className="btn ghost-btn" href="/api/auth/dev-login">Dev login (local only)</a>}
          {!cfg.google && !cfg.dev_login && (
            <p>No login configured. Set <code>GOOGLE_CLIENT_ID</code> and <code>GOOGLE_CLIENT_SECRET</code>, or <code>DEV_LOGIN=true</code>.</p>
          )}
        </div>
      </main>
    );

  const run = (fn) => async (...a) => {
    setError("");
    try { await fn(...a); } catch (e) { setError(e.message); }
  };

  const save = run(async (form) => {
    const body = {
      title: form.title.trim(),
      description: form.description.trim() || null,
      due_date: form.due_date || null,
    };
    if (modal.task) {
      await api(`/tasks/${modal.task.id}`, { method: "PUT", body: JSON.stringify({ ...body, status: form.status }) });
    } else {
      await api("/tasks", { method: "POST", body: JSON.stringify(body) });
    }
    setModal(null);
    await load();
  });
  const remove = run(async (t) => {
    await api(`/tasks/${t.id}`, { method: "DELETE" });
    setModal(null);
    await load();
  });
  const advance = run(async (t) => {
    await api(`/tasks/${t.id}`, { method: "PUT", body: JSON.stringify({ status: NEXT_STATUS[t.status] }) });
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
    setMenu(false);
  };

  // ---- derived data ----
  const today = iso(new Date());
  const counts = {
    todo: tasks.filter((t) => t.status === "todo").length,
    doing: tasks.filter((t) => t.status === "doing").length,
    done: tasks.filter((t) => t.status === "done").length,
  };
  const monthTasks = tasks.filter((t) => t.due_date?.startsWith(today.slice(0, 7)));
  const headlineCount = monthTasks.length || tasks.length;
  const dueToday = tasks.filter((t) => t.due_date === today && t.status !== "done");
  const upNext = tasks
    .filter((t) => t.status !== "done")
    .sort((a, b) => (a.due_date || "9999").localeCompare(b.due_date || "9999"))
    .slice(0, 6);
  const cards = dueToday.length ? dueToday : upNext;

  const q = query.trim().toLowerCase();
  const listed =
    q || filter
      ? tasks.filter(
          (t) =>
            (!filter || filter === "all" || t.status === filter) &&
            (!q || t.title.toLowerCase().includes(q) || (t.description || "").toLowerCase().includes(q))
        )
      : null;

  const base = startOfWeek(new Date());
  base.setDate(base.getDate() + weekOffset * 7);
  const week = DAYS.map((label, i) => {
    const d = new Date(base);
    d.setDate(base.getDate() + i);
    return { label, num: d.getDate(), key: iso(d) };
  });
  const dayTasks = tasks.filter((t) => t.due_date === selected);
  const firstOpenId = dayTasks.find((t) => t.status !== "done")?.id;

  const firstName = (user.name || user.email.split("@")[0]).split(" ")[0];
  const initial = firstName.charAt(0).toUpperCase();

  return (
    <main className="layout">
      {error && <div className="toast" onClick={() => setError("")}>{error} (tap to dismiss)</div>}

      {/* ---------- Home ---------- */}
      <section className="phone">
        <header className="topbar">
          <button className="round" aria-label="Open menu" onClick={() => setMenu(true)}>
            <span className="burger" />
          </button>
          <div className="avatar" title={user.email}>{initial}</div>
        </header>

        <p className="hello">{greeting()}, {firstName}!</p>
        <h1 className="headline">
          You have <span className="accent">{headlineCount} {headlineCount === 1 ? "task" : "tasks"}</span>{" "}
          {monthTasks.length ? "this month" : "in total"} 👍
        </h1>
        {weather && (
          <p className="weather">Hyderabad {weather.temperature_2m}°C · {WMO[weather.weather_code] ?? "—"}</p>
        )}

        <input
          className="search"
          type="search"
          placeholder="Search a task…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />

        <div className="status-row">
          {[
            ["todo", "To-Do", "📝"],
            ["doing", "Progress", "⏳"],
            ["done", "Done", "✅"],
          ].map(([key, label, icon]) => (
            <button
              key={key}
              className={`status ${key} ${filter === key ? "on" : ""}`}
              onClick={() => setFilter((f) => (f === key ? null : key))}
              aria-pressed={filter === key}
            >
              <span className="circle">{icon}<b>{counts[key]}</b></span>
              {label}
            </button>
          ))}
        </div>

        {listed ? (
          <>
            <div className="section-head">
              <h2>{filter && filter !== "all" ? STATUS_LABEL[filter] : q ? "Search results" : "All tasks"}</h2>
              <button className="link" onClick={() => { setFilter(null); setQuery(""); }}>Clear</button>
            </div>
            <ul className="list">
              {listed.map((t) => (
                <li key={t.id}>
                  <button className="row-btn" onClick={() => setModal({ task: t })}>
                    <span className={`pill ${t.status}`}>{STATUS_LABEL[t.status]}</span>
                    <span className="grow">{t.title}</span>
                    <span className="muted">{prettyDate(t.due_date)}</span>
                  </button>
                </li>
              ))}
              {listed.length === 0 && <li className="muted pad">No matching tasks.</li>}
            </ul>
          </>
        ) : (
          <>
            <div className="section-head">
              <h2>{dueToday.length ? "Today’s tasks" : "Up next"}</h2>
              <button className="link" onClick={() => setFilter("all")}>See all</button>
            </div>
            <div className="cards">
              {cards.map((t, i) => (
                <button key={t.id} className={`card ${PALETTE[i % PALETTE.length]}`} onClick={() => setModal({ task: t })}>
                  <h3>{t.title}</h3>
                  <p className="desc">{t.description || "No description"}</p>
                  <span className="when">{prettyDate(t.due_date)}</span>
                  <span className="prog"><span>Progress</span><b>{PROGRESS[t.status]}%</b></span>
                  <span className="bar"><i style={{ width: `${PROGRESS[t.status]}%` }} /></span>
                </button>
              ))}
              {cards.length === 0 && <p className="muted pad">Nothing planned yet. Tap Add task to start your day.</p>}
            </div>
          </>
        )}
      </section>

      {/* ---------- Schedule ---------- */}
      <section className="phone">
        <header className="topbar">
          <div className="month">
            <button className="round" aria-label="Previous week" onClick={() => setWeekOffset(weekOffset - 1)}>‹</button>
            <span>{parseISO(week[0].key).toLocaleDateString(undefined, { month: "long", year: "numeric" })}</span>
            <button className="round" aria-label="Next week" onClick={() => setWeekOffset(weekOffset + 1)}>›</button>
          </div>
          <button className="add" onClick={() => setModal({ task: null })}>+ Add task</button>
        </header>

        <div className="week">
          {week.map((d) => (
            <button
              key={d.key}
              className={`day ${d.key === selected ? "sel" : ""}`}
              onClick={() => setSelected(d.key)}
              aria-pressed={d.key === selected}
            >
              <span>{d.label}</span>
              <b>{d.num}</b>
              <i className={tasks.some((t) => t.due_date === d.key) ? "has" : ""} />
            </button>
          ))}
        </div>

        <ol className="timeline">
          {dayTasks.map((t, i) => (
            <li key={t.id}>
              <button
                className={`dot ${t.status}`}
                aria-label={`Move to ${STATUS_LABEL[NEXT_STATUS[t.status]]}`}
                title={`Move to ${STATUS_LABEL[NEXT_STATUS[t.status]]}`}
                onClick={() => advance(t)}
              >
                {t.status === "done" ? "✓" : ""}
              </button>
              <button
                className={`tl-card ${t.id === firstOpenId ? "solid" : `tint ${PALETTE[(i + 1) % PALETTE.length]}`}`}
                onClick={() => setModal({ task: t })}
              >
                <span className="tl-head"><strong>{t.title}</strong><span className="chip">{STATUS_LABEL[t.status]}</span></span>
                {t.description && <span className="tl-desc">{t.description}</span>}
              </button>
            </li>
          ))}
          {dayTasks.length === 0 && (
            <li className="empty">
              <p className="muted">Nothing planned for {prettyDate(selected)}.</p>
              <button className="link" onClick={() => setModal({ task: null })}>Add a task for this day</button>
            </li>
          )}
        </ol>
      </section>

      {modal && (
        <TaskModal
          task={modal.task}
          defaultDate={selected}
          onClose={() => setModal(null)}
          onSave={save}
          onDelete={remove}
        />
      )}

      {menu && (
        <div className="overlay" onClick={() => setMenu(false)}>
          <div className="sheet" onClick={(e) => e.stopPropagation()}>
            <h3>Ask the agent</h3>
            <form className="row" onSubmit={ask}>
              <input
                value={chat.input}
                onChange={(e) => setChat({ ...chat, input: e.target.value })}
                placeholder='e.g. "add buy milk and mark Learn Docker done"'
                required
              />
              <button disabled={chat.busy}>{chat.busy ? "Working…" : "Send"}</button>
            </form>
            {chat.reply && <p className="reply">{chat.reply}</p>}

            <h3>API access</h3>
            <button className="ghost" onClick={getToken}>Get API token (Postman, MCP)</button>
            {token && <p><code>{token}</code></p>}

            <div className="actions">
              <span className="muted">{user.email}</span>
              <span className="spacer" />
              <button className="ghost" onClick={() => setMenu(false)}>Close</button>
              <button className="danger" onClick={logout}>Log out</button>
            </div>
          </div>
        </div>
      )}
    </main>
  );
}
