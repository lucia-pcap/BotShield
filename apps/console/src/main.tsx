import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  ShieldCheck,
  LayoutDashboard,
  Activity,
  ChevronRight,
  ArrowUpRight,
  Search,
  RefreshCw,
  Download,
  X,
  LogOut,
  ArrowLeft,
  ArrowRight,
  SlidersHorizontal,
  LockKeyhole,
  Check,
  Ban,
  ScanLine,
  CircleHelp,
  Database,
  Radio,
} from "lucide-react";
import "./style.css";

type Decision = "allow" | "verify" | "block" | "abstain";
type Event = {
  id: string;
  evaluated_at: string;
  trust_score: number | null;
  decision: Decision;
  explanation: string;
  telemetry: Record<string, unknown>;
};
type Stats = {
  total: number;
  avg_score: number | null;
  allow: number;
  verify: number;
  block: number;
  abstain: number;
};
type Result = { items: Event[]; stats: Stats };
const labels: Record<Decision, string> = {
  allow: "Allowed",
  verify: "Verification",
  block: "Blocked",
  abstain: "No evidence",
};
const icons = {
  allow: Check,
  verify: ScanLine,
  block: Ban,
  abstain: CircleHelp,
};
const format = new Intl.NumberFormat("en-GB");
const date = (s: string) =>
  new Date(s).toLocaleString("en-GB", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
function Badge({ value }: { value: Decision }) {
  const Icon = icons[value];
  return (
    <span className={`badge ${value}`}>
      <Icon size={13} />
      {labels[value]}
    </span>
  );
}
function Score({ value }: { value: number | null }) {
  return (
    <span className="score">
      <span className="score-track">
        <span
          style={{
            width: `${(value ?? 0) * 100}%`,
            background:
              value === null
                ? "#627080"
                : value >= 0.7
                  ? "#b3f46d"
                  : value >= 0.3
                    ? "#ebc56c"
                    : "#ee7c88",
          }}
        />
      </span>
      <b>{value === null ? "—" : `${Math.round(value * 100)}%`}</b>
    </span>
  );
}
function App() {
  const [key, setKey] = useState("");
  const [draft, setDraft] = useState("");
  const [q, setQ] = useState("");
  const [search, setSearch] = useState("");
  const [decision, setDecision] = useState("");
  const [period, setPeriod] = useState("all");
  const [min, setMin] = useState("");
  const [max, setMax] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<Result | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<Event | null>(null);
  const [refresh, setRefresh] = useState(0);
  const [auto, setAuto] = useState(false);
  const [updated, setUpdated] = useState<Date | null>(null);
  const [view, setView] = useState("events");
  const [advanced, setAdvanced] = useState(false);
  const closeRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const t = setTimeout(() => {
      setSearch(q);
      setPage(1);
    }, 350);
    return () => clearTimeout(t);
  }, [q]);
  useEffect(() => {
    if (!auto) return;
    const t = setInterval(() => setRefresh((x) => x + 1), 30000);
    return () => clearInterval(t);
  }, [auto]);
  useEffect(() => {
    if (!selected) return;
    const previous = document.activeElement as HTMLElement;
    closeRef.current?.focus();
    const handler = (e: KeyboardEvent) => {
      if (e.key === "Escape") setSelected(null);
    };
    document.addEventListener("keydown", handler);
    return () => {
      document.removeEventListener("keydown", handler);
      previous?.focus();
    };
  }, [selected]);
  useEffect(() => {
    if (!key) return;
    const controller = new AbortController();
    async function load() {
      setBusy(true);
      setError("");
      try {
        const params = new URLSearchParams({
          page: String(page),
          page_size: "25",
          q: search,
        });
        if (decision) params.set("decision", decision);
        if (period !== "all")
          params.set(
            "start",
            new Date(Date.now() - Number(period) * 3600000).toISOString(),
          );
        if (min) params.set("min_score", String(Number(min) / 100));
        if (max) params.set("max_score", String(Number(max) / 100));
        const res = await fetch(`/api/v1/console/decisions?${params}`, {
          headers: { Authorization: `Bearer ${key}` },
          signal: controller.signal,
          cache: "no-store",
        });
        if (!res.ok) {
          const body = await res.json().catch(() => ({}));
          throw new Error(body.detail || `Query error (${res.status})`);
        }
        setData(await res.json());
        setUpdated(new Date());
      } catch (e) {
        if (!controller.signal.aborted) {
          setError(
            e instanceof Error ? e.message : "Could not connect to the API",
          );
          setData(null);
        }
      } finally {
        if (!controller.signal.aborted) setBusy(false);
      }
    }
    load();
    return () => controller.abort();
  }, [key, search, decision, period, min, max, page, refresh]);
  const reset = () => {
    setQ("");
    setSearch("");
    setDecision("");
    setPeriod("all");
    setMin("");
    setMax("");
    setPage(1);
  };
  const logout = () => {
    setKey("");
    setDraft("");
    setData(null);
    setSelected(null);
    setError("");
    setUpdated(null);
  };
  function exportPage() {
    if (!data) return;
    const blob = new Blob([JSON.stringify(data.items, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `botshield-decisions-page-${page}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }
  const stats = data?.stats;
  const total = stats?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / 25));
  return (
    <div className="shell">
      <aside className="sidebar">
        <a className="brand" href="/console/">
          <span className="brand-icon">
            <ShieldCheck size={25} />
          </span>
          botshield<span className="brand-dot">®</span>
        </a>
        <div className="workspace">
          <span className="workspace-logo">B</span>
          <div>
            BotShield Project<small>Security console</small>
          </div>
          <ChevronRight size={15} />
        </div>
        <span className="nav-label">WORKSPACE</span>
        <nav aria-label="Main navigation">
          <button
            className={view === "overview" ? "active" : ""}
            onClick={() => setView("overview")}
          >
            <LayoutDashboard size={18} />
            Overview
          </button>
          <button
            className={view === "events" ? "active" : ""}
            onClick={() => setView("events")}
          >
            <Activity size={18} />
            Decisions
            <span className="nav-count">
              {stats ? format.format(total) : "—"}
            </span>
          </button>
        </nav>
        {key && (
          <button
            className="mobile-logout"
            aria-label="Sign out"
            onClick={logout}
          >
            <LogOut size={18} />
          </button>
        )}
        <div className="sidebar-note">
          <ShieldCheck size={22} />
          <strong>Every decision, explained.</strong>
          <p>Visibility into the signals that protect your application.</p>
          <span>
            BOTSHIELD CONSOLE <span>v1.0</span>
          </span>
        </div>
        <div className="profile">
          <span className="avatar">BS</span>
          <div>
            Administrator<small>Read-only access</small>
          </div>
          {key && (
            <button
              title="Sign out"
              aria-label="Sign out"
              onClick={logout}
            >
              <LogOut size={17} />
            </button>
          )}
        </div>
      </aside>
      <div className="main">
        <header className="topbar">
          <span>
            Workspace <ChevronRight size={13} />{" "}
            <strong>
              {view === "events" ? "Decisions" : "Overview"}
            </strong>
          </span>
          <span className="environment">
            <i /> PostgreSQL <span>·</span>{" "}
            {key && data ? "Connected" : "Disconnected"}
          </span>
        </header>
        <main>
          <div className="page-heading">
            <div>
              <div className="eyebrow">SECURITY INTELLIGENCE</div>
              <h1>
                {view === "events"
                  ? "Every session counts"
                  : "Your protection at a glance"}
                <span className="title-dot">.</span>
              </h1>
              <p>
                Understand who gets in, what we detect and why each decision
                is made.
              </p>
            </div>
            <div className="heading-symbol">
              <ShieldCheck size={42} />
            </div>
          </div>
          {!key ? (
            <section className="login panel">
              <div className="login-icon">
                <LockKeyhole size={30} />
              </div>
              <div className="eyebrow">CONSOLE ACCESS</div>
              <h2>Decisions start here.</h2>
              <p>
                Enter your admin key to browse the BotShield
                evaluations.
              </p>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  setKey(draft.trim());
                  setDraft("");
                }}
              >
                <label htmlFor="key">Access key</label>
                <input
                  id="key"
                  type="password"
                  autoComplete="off"
                  required
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  placeholder="Enter your console key"
                />
                <button className="primary" type="submit">
                  Connect to BotShield <ArrowUpRight size={17} />
                </button>
              </form>
              <small>
                <LockKeyhole size={12} /> The key stays in memory until you
                sign out or reload.
              </small>
            </section>
          ) : (
            <>
              <div className="toolbar">
                <span className="section-kicker">
                  <span className="live-dot" /> DECISION ACTIVITY
                </span>
                <div>
                  <select
                    aria-label="Period"
                    value={period}
                    onChange={(e) => {
                      setPeriod(e.target.value);
                      setPage(1);
                    }}
                  >
                    <option value="all">All history</option>
                    <option value="24">Last 24 hours</option>
                    <option value="168">Last 7 days</option>
                    <option value="720">Last 30 days</option>
                  </select>
                  <button
                    onClick={() => setRefresh((x) => x + 1)}
                    disabled={busy}
                    title="Refresh"
                    aria-label="Refresh"
                  >
                    <RefreshCw size={16} className={busy ? "spin" : ""} />
                  </button>
                </div>
              </div>
              {error && (
                <div className="error" role="alert">
                  {error}
                  <button onClick={() => setRefresh((x) => x + 1)}>
                    Retry
                  </button>
                  <button onClick={logout}>Change key</button>
                </div>
              )}
              <div className="metrics">
                {[
                  {
                    name: "Evaluations",
                    value: stats ? format.format(total) : "—",
                    note: "Sessions analysed",
                    icon: Activity,
                  },
                  {
                    name: "Allowed sessions",
                    value: stats
                      ? `${total ? Math.round((stats.allow / total) * 100) : 0}%`
                      : "—",
                    note: `${format.format(stats?.allow ?? 0)} allow decisions`,
                    icon: ShieldCheck,
                  },
                  {
                    name: "Blocks detected",
                    value: stats ? format.format(stats.block) : "—",
                    note: "Block decisions",
                    icon: Ban,
                  },
                  {
                    name: "Average trust",
                    value:
                      stats?.avg_score != null
                        ? `${Math.round(stats.avg_score * 100)}%`
                        : "—",
                    note: "Higher = more trust",
                    icon: ScanLine,
                  },
                ].map((m, i) => (
                  <section className={`metric metric-${i}`} key={m.name}>
                    <div>
                      {m.name}
                      <m.icon size={18} />
                    </div>
                    <strong>{m.value}</strong>
                    <span>{m.note}</span>
                  </section>
                ))}
              </div>
              <section className="distribution panel">
                <div>
                  <span className="eyebrow">DECISION MAP</span>
                  <h2>Signals that turn into actions</h2>
                  <p>
                    Distribution of the evaluations for the selected
                    filters.
                  </p>
                </div>
                <div className="distribution-chart">
                  <div className="stack">
                    {(
                      ["allow", "verify", "block", "abstain"] as Decision[]
                    ).map((d) => (
                      <span
                        key={d}
                        className={d}
                        style={{ flex: stats?.[d] ?? 0 }}
                        title={`${labels[d]}: ${stats?.[d] ?? 0}`}
                      />
                    ))}
                  </div>
                  <div className="legend">
                    {(
                      ["allow", "verify", "block", "abstain"] as Decision[]
                    ).map((d) => (
                      <button
                        key={d}
                        onClick={() => {
                          setDecision(decision === d ? "" : d);
                          setPage(1);
                        }}
                      >
                        <i className={d} />
                        {labels[d]}
                        <b>{format.format(stats?.[d] ?? 0)}</b>
                      </button>
                    ))}
                  </div>
                </div>
              </section>
              <section className="events panel">
                <div className="table-heading">
                  <div>
                    <h2>
                      Decision log <span>{format.format(total)}</span>
                    </h2>
                    <p>
                      Explore each evaluation and the reasons behind the
                      result.
                    </p>
                  </div>
                  <button onClick={exportPage} disabled={!data?.items.length}>
                    <Download size={15} />
                    Export page
                  </button>
                </div>
                <div className="filters">
                  <div className="search">
                    <Search size={17} />
                    <input
                      aria-label="Search decisions"
                      placeholder="Search by ID, session or explanation…"
                      value={q}
                      onChange={(e) => setQ(e.target.value)}
                    />
                    {q && (
                      <button
                        onClick={() => setQ("")}
                        aria-label="Clear search"
                      >
                        <X size={14} />
                      </button>
                    )}
                  </div>
                  <select
                    aria-label="Decision"
                    value={decision}
                    onChange={(e) => {
                      setDecision(e.target.value);
                      setPage(1);
                    }}
                  >
                    <option value="">All decisions</option>
                    {Object.entries(labels).map(([v, l]) => (
                      <option key={v} value={v}>
                        {l}
                      </option>
                    ))}
                  </select>
                  <button
                    className={advanced ? "chosen" : ""}
                    onClick={() => setAdvanced(!advanced)}
                  >
                    <SlidersHorizontal size={15} />
                    Filters
                  </button>
                </div>
                {advanced && (
                  <div className="advanced">
                    <label>
                      Minimum trust (%)
                      <input
                        type="number"
                        min="0"
                        max="100"
                        value={min}
                        onChange={(e) => {
                          setMin(e.target.value);
                          setPage(1);
                        }}
                      />
                    </label>
                    <label>
                      Maximum trust (%)
                      <input
                        type="number"
                        min="0"
                        max="100"
                        value={max}
                        onChange={(e) => {
                          setMax(e.target.value);
                          setPage(1);
                        }}
                      />
                    </label>
                    <button onClick={reset}>Reset filters</button>
                  </div>
                )}
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>EVALUATION / SESSION</th>
                        <th>DATE AND TIME</th>
                        <th>TRUST</th>
                        <th>DECISION</th>
                        <th>EXPLANATION</th>
                        <th />
                      </tr>
                    </thead>
                    <tbody>
                      {!error &&
                        data?.items.map((row) => (
                          <tr key={row.id} onClick={() => setSelected(row)}>
                            <td>
                              <button
                                className="row-open"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  setSelected(row);
                                }}
                              >
                                #{row.id}
                              </button>
                              <small className="session">
                                {String(row.telemetry.sid ?? "No session")}
                              </small>
                            </td>
                            <td className="date">{date(row.evaluated_at)}</td>
                            <td>
                              <Score value={row.trust_score} />
                            </td>
                            <td>
                              <Badge value={row.decision} />
                            </td>
                            <td>
                              <span className="explanation">
                                {row.explanation}
                              </span>
                            </td>
                            <td>
                              <ChevronRight size={15} />
                            </td>
                          </tr>
                        ))}
                    </tbody>
                  </table>
                </div>
                {busy && !data && (
                  <div className="empty" role="status">
                    <RefreshCw className="spin" />
                    Loading evaluations…
                  </div>
                )}
                {!busy && !error && data && !data.items.length && (
                  <div className="empty">
                    <Search size={30} />
                    <h3>No evaluations to show</h3>
                    <p>
                      Try other filters or send new sessions from the
                      login.
                    </p>
                    <button onClick={reset}>Clear filters</button>
                  </div>
                )}
                <footer className="table-footer">
                  <span>
                    {total
                      ? `${(page - 1) * 25 + 1}–${Math.min(page * 25, total)} of ${format.format(total)}`
                      : "0"}{" "}
                    evaluations
                  </span>
                  <div>
                    <button
                      disabled={page <= 1 || busy}
                      onClick={() => setPage((p) => p - 1)}
                      aria-label="Previous page"
                    >
                      <ArrowLeft size={15} />
                    </button>
                    <span>
                      Page {page} of {pages}
                    </span>
                    <button
                      disabled={page >= pages || busy}
                      onClick={() => setPage((p) => p + 1)}
                      aria-label="Next page"
                    >
                      <ArrowRight size={15} />
                    </button>
                  </div>
                </footer>
              </section>
              <div className="bottom-note">
                <span>
                  <Database size={13} /> ai_decision_events <span>·</span> Read
                  only
                </span>
                <label>
                  <input
                    type="checkbox"
                    checked={auto}
                    onChange={(e) => setAuto(e.target.checked)}
                  />
                  Refresh every 30 s
                </label>
                <span>
                  <Radio size={13} />
                  {updated
                    ? `Updated at ${updated.toLocaleTimeString("en-GB")}`
                    : "Waiting for data"}
                </span>
              </div>
            </>
          )}
          <footer className="page-footer">
            <span>
              BOTSHIELD <span>/</span> TRUST THROUGH SIGNALS
            </span>
            <span>Observe. Understand. Protect.</span>
          </footer>
        </main>
      </div>
      {selected && (
        <div className="modal-backdrop" onClick={() => setSelected(null)}>
          <section
            className="detail"
            role="dialog"
            aria-modal="true"
            aria-labelledby="detail-title"
            onClick={(e) => e.stopPropagation()}
            onKeyDown={(e) => {
              if (e.key === "Tab") {
                e.preventDefault();
                closeRef.current?.focus();
              }
            }}
          >
            <div className="detail-header">
              <span className="eyebrow">EVALUATION INSPECTION</span>
              <button
                ref={closeRef}
                onClick={() => setSelected(null)}
                aria-label="Close detail"
              >
                <X size={20} />
              </button>
            </div>
            <h2 id="detail-title">Decision #{selected.id}</h2>
            <p>
              {date(selected.evaluated_at)} ·{" "}
              {Intl.DateTimeFormat().resolvedOptions().timeZone}
            </p>
            <div className="detail-summary">
              <Badge value={selected.decision} />
              <Score value={selected.trust_score} />
            </div>
            <h3>Why was this decision made?</h3>
            <div className="reason">{selected.explanation}</div>
            <h3>Session</h3>
            <code className="sid">
              {String(selected.telemetry.sid ?? "No identifier")}
            </code>
            <h3>Telemetry received</h3>
            <pre tabIndex={-1}>
              {JSON.stringify(selected.telemetry, null, 2)}
            </pre>
            <p className="detail-note">
              Trust shows how the session was rated. The explanation
              keeps the engine's original result, including simulated
              evaluations.
            </p>
          </section>
        </div>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
