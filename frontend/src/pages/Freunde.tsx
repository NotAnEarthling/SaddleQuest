// Freunde (/freunde) — der erste Community-Baustein (§20 Social-Layer).
//
// Privacy-first (§3): Es gibt KEINE Suche nach Namen. Man teilt seinen eigenen
// Freundes-Code (Text oder QR) — nur wer ihn hat, kann eine Anfrage stellen, und
// Freundschaft ist immer beidseitig gewollt (Anfrage → Bestätigung). Der Code ist
// rotierbar/widerrufbar.
//
// Schritt 2: Jeder Freund ist anklickbar und zeigt seine Statistik — aber nur die
// Kategorien, die ER freigegeben hat. Was ICH zeige, steuere ich unten selbst.

import { useEffect, useState } from "react";
import {
  acceptFriendRequest,
  getFriendCode,
  getFriends,
  getFriendStats,
  getStatsVisibility,
  removeFriendship,
  rotateFriendCode,
  sendFriendRequest,
  setStatsVisibility,
  type FriendsOverview,
  type FriendStats,
  type StatsVisibility,
} from "../api";
import QrCode from "../components/QrCode";
import { useT } from "../i18n";
import { formStufeLabel, tierLabel } from "../labels";
import type { TFunc } from "../i18n";

const EMPTY: FriendsOverview = { friends: [], incoming: [], outgoing: [] };

// Reihenfolge der Sichtbarkeits-Kategorien; „capacity" (Watt) ist die sensible.
const CATEGORIES: { key: string; label: string; sensitive?: boolean }[] = [
  { key: "profile", label: "catProfile" },
  { key: "activity", label: "catActivity" },
  { key: "exploration", label: "catExploration" },
  { key: "badges", label: "catBadges" },
  { key: "capacity", label: "catCapacity", sensitive: true },
];

export default function Freunde() {
  const t = useT();
  const [code, setCode] = useState<string>("");
  const [data, setData] = useState<FriendsOverview>(EMPTY);
  const [vis, setVis] = useState<StatsVisibility | null>(null);
  const [input, setInput] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState<string>("");
  const [error, setError] = useState<string>("");
  const [copied, setCopied] = useState(false);
  // Aufgeklappte Freund-Statistik: user-id → geladene Statistik (oder undefined
  // solange am Laden). openId steuert, welche Karte offen ist.
  const [openId, setOpenId] = useState<number | null>(null);
  const [stats, setStats] = useState<Record<number, FriendStats>>({});

  useEffect(() => {
    let alive = true;
    Promise.all([getFriendCode(), getFriends(), getStatsVisibility()])
      .then(([c, overview, v]) => {
        if (!alive) return;
        setCode(c.code);
        setData(overview);
        setVis(v.visibility);
      })
      .catch((err: Error) => alive && setError(err.message));
    return () => {
      alive = false;
    };
  }, []);

  async function copyCode() {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // Zwischenablage nicht verfügbar (z. B. ohne HTTPS) — dann bleibt der Code
      // sichtbar zum Abtippen, kein Drama.
    }
  }

  async function rotate() {
    if (!window.confirm(t("friends.rotateConfirm"))) return;
    setError("");
    try {
      setCode((await rotateFriendCode()).code);
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function submitAdd(e: React.FormEvent) {
    e.preventDefault();
    const value = input.trim();
    if (!value || busy) return;
    setBusy(true);
    setError("");
    setToast("");
    try {
      const res = await sendFriendRequest(value);
      setInput("");
      setToast(
        res.status === "accepted"
          ? t("friends.toastFriends", { name: res.name })
          : t("friends.toastRequested", { name: res.name }),
      );
      setData(await getFriends());
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function act(fn: () => Promise<FriendsOverview>) {
    setError("");
    try {
      setData(await fn());
    } catch (err) {
      setError((err as Error).message);
    }
  }

  async function toggleStats(userId: number) {
    if (openId === userId) {
      setOpenId(null);
      return;
    }
    setOpenId(userId);
    if (!stats[userId]) {
      try {
        const s = await getFriendStats(userId);
        setStats((prev) => ({ ...prev, [userId]: s }));
      } catch (err) {
        setError((err as Error).message);
        setOpenId(null);
      }
    }
  }

  async function toggleVisibility(key: string) {
    if (!vis) return;
    const next = { ...vis, [key]: !vis[key] };
    setVis(next); // optimistisch
    try {
      const res = await setStatsVisibility({ [key]: next[key] });
      setVis(res.visibility);
    } catch (err) {
      setError((err as Error).message);
      setVis(vis); // zurückrollen
    }
  }

  return (
    <section className="card sq-friends">
      <h2>{t("friends.title")}</h2>

      {/* Der eigene Code + QR zum Teilen. */}
      <div className="sq-panel sq-friend-code">
        <div className="sq-panel-title">{t("friends.codeTitle")}</div>
        <div className="sq-friend-code-row">
          <code className="sq-friend-code-value">{code || "…"}</code>
          <button type="button" className="btn btn-ghost" onClick={() => void copyCode()}>
            {copied ? t("friends.copied") : t("friends.copy")}
          </button>
        </div>
        {code && <QrCode value={code} />}
        <p className="sq-panel-sub">{t("friends.codeHint")}</p>
        <button type="button" className="btn btn-ghost" onClick={() => void rotate()}>
          {t("friends.rotate")}
        </button>
      </div>

      {/* Jemanden per Code hinzufügen. */}
      <form className="sq-panel sq-friend-add" onSubmit={(e) => void submitAdd(e)}>
        <div className="sq-panel-title">{t("friends.addTitle")}</div>
        <div className="sq-friend-add-row">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={t("friends.addPlaceholder")}
            autoCapitalize="characters"
            autoCorrect="off"
            spellCheck={false}
          />
          <button type="submit" className="btn btn-primary" disabled={busy || !input.trim()}>
            {t("friends.addSubmit")}
          </button>
        </div>
      </form>

      {toast && <p className="sq-friend-toast">{toast}</p>}
      {error && <p className="reason sq-friend-error">{error}</p>}

      {/* Eingehende Anfragen (warten auf meine Bestätigung). */}
      {data.incoming.length > 0 && (
        <div className="sq-friend-group">
          <h3>{t("friends.pendingIn")}</h3>
          <ul className="sq-friend-list">
            {data.incoming.map((r) => (
              <li key={r.friendship_id}>
                <span className="sq-friend-name">{r.name}</span>
                <span className="sq-friend-actions">
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => void act(() => acceptFriendRequest(r.friendship_id))}
                  >
                    {t("friends.accept")}
                  </button>
                  <button
                    type="button"
                    className="btn btn-ghost"
                    onClick={() => void act(() => removeFriendship(r.friendship_id))}
                  >
                    {t("friends.reject")}
                  </button>
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Ausgehende Anfragen (warten auf ihre Bestätigung). */}
      {data.outgoing.length > 0 && (
        <div className="sq-friend-group">
          <h3>{t("friends.pendingOut")}</h3>
          <ul className="sq-friend-list">
            {data.outgoing.map((r) => (
              <li key={r.friendship_id}>
                <span className="sq-friend-name">{r.name}</span>
                <span className="sq-friend-actions">
                  <button
                    type="button"
                    className="btn btn-ghost"
                    onClick={() => void act(() => removeFriendship(r.friendship_id))}
                  >
                    {t("friends.withdraw")}
                  </button>
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Bestätigte Freunde — anklickbar für die Statistik. */}
      <div className="sq-friend-group">
        <h3>{t("friends.listTitle")}</h3>
        {data.friends.length === 0 ? (
          <p className="sq-panel-sub">{t("friends.emptyFriends")}</p>
        ) : (
          <ul className="sq-friend-list">
            {data.friends.map((f) => (
              <li key={f.friendship_id} className="sq-friend-item">
                <div className="sq-friend-head">
                  <button
                    type="button"
                    className="sq-friend-name sq-friend-open"
                    aria-expanded={openId === f.id}
                    onClick={() => void toggleStats(f.id)}
                  >
                    <span className="sq-friend-avatar" aria-hidden>
                      {f.name.slice(0, 1).toUpperCase()}
                    </span>
                    {f.name}
                    <span className="sq-friend-chevron" aria-hidden>
                      {openId === f.id ? "▾" : "▸"}
                    </span>
                  </button>
                  <span className="sq-friend-actions">
                    <button
                      type="button"
                      className="btn btn-ghost"
                      onClick={() => {
                        if (window.confirm(t("friends.unfriendConfirm", { name: f.name }))) {
                          void act(() => removeFriendship(f.friendship_id));
                        }
                      }}
                    >
                      {t("friends.remove")}
                    </button>
                  </span>
                </div>
                {openId === f.id && <FriendStatsCard t={t} stats={stats[f.id]} />}
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* Was sehen meine Freunde? — die eigenen Sichtbarkeits-Schalter. */}
      {vis && (
        <div className="sq-panel sq-friend-vis">
          <div className="sq-panel-title">{t("friends.visTitle")}</div>
          <p className="sq-panel-sub">{t("friends.visHint")}</p>
          <ul className="sq-vis-list">
            {CATEGORIES.map((c) => (
              <li key={c.key}>
                <label className="sq-vis-row">
                  <input
                    type="checkbox"
                    checked={!!vis[c.key]}
                    onChange={() => void toggleVisibility(c.key)}
                  />
                  <span>
                    {t(`friends.${c.label}`)}
                    {c.sensitive && <em className="sq-vis-note"> · {t("friends.capacityNote")}</em>}
                  </span>
                </label>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

// Die aufgeklappte Statistik eines Freundes — nur die freigegebenen Kategorien.
function FriendStatsCard({ t, stats }: { t: TFunc; stats: FriendStats | undefined }) {
  if (!stats) return <div className="sq-friend-stats sq-friend-stats-loading">…</div>;
  const nichts =
    !stats.profile && !stats.activity && !stats.exploration && !stats.badges && !stats.capacity;
  if (nichts) return <div className="sq-friend-stats">{t("friends.statsEmpty")}</div>;

  const p = stats.profile;
  const stufe = p ? formStufeLabel(t, p.form_stufe, p.form_division) : null;

  return (
    <div className="sq-friend-stats">
      {p && (
        <div className="sq-stat-block">
          <Stat label={t("friends.sLevel")} value={String(p.level)} />
          {(stufe || p.is_ebike) && (
            <Stat
              label={t("friends.sForm")}
              value={stufe ?? (p.is_ebike ? t("friends.sExplorer") : "—")}
            />
          )}
        </div>
      )}
      {stats.activity && (
        <div className="sq-stat-block">
          <Stat label={t("friends.sWeekKm")} value={stats.activity.week_distance_km.toFixed(1)} />
          <Stat label={t("friends.sWeekHm")} value={String(Math.round(stats.activity.week_ascent_m))} />
          <Stat label={t("friends.sWeekRides")} value={String(stats.activity.week_ride_count)} />
          <Stat
            label={t("friends.sStreak")}
            value={t("friends.sStreakDays", { count: stats.activity.streak_days })}
          />
        </div>
      )}
      {stats.exploration && (
        <div className="sq-stat-block">
          <Stat label={t("friends.sAreas")} value={String(stats.exploration.explored_area_count)} />
          <Stat label={t("friends.sPois")} value={String(stats.exploration.discovered_poi_count)} />
        </div>
      )}
      {stats.badges && (
        <div className="sq-stat-block">
          <Stat label={t("friends.sBadges")} value={String(stats.badges.earned_count)} />
          {stats.badges.best_tier && (
            <Stat label={t("friends.sBestTier")} value={tierLabel(t, stats.badges.best_tier)} />
          )}
        </div>
      )}
      {stats.capacity && (
        <div className="sq-stat-block">
          {stats.capacity.ftp_w != null && (
            <Stat label={t("friends.sFtp")} value={`${Math.round(stats.capacity.ftp_w)} W`} />
          )}
          {stats.capacity.wkg_age_graded != null && (
            <Stat label={t("friends.sWkg")} value={stats.capacity.wkg_age_graded.toFixed(2)} />
          )}
        </div>
      )}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <span className="sq-stat">
      <span className="sq-stat-value">{value}</span>
      <span className="sq-stat-label">{label}</span>
    </span>
  );
}
