// Freunde (/freunde) — der erste Community-Baustein (§20 Social-Layer).
//
// Privacy-first (§3): Es gibt KEINE Suche nach Namen. Man teilt seinen eigenen
// Freundes-Code (Text oder QR) — nur wer ihn hat, kann eine Anfrage stellen, und
// Freundschaft ist immer beidseitig gewollt (Anfrage → Bestätigung). Der Code ist
// rotierbar/widerrufbar. Fremde Statistiken zeigt die Seite bewusst noch nicht;
// das kommt als eigener Schritt mit abgestufter, opt-in Sichtbarkeit.

import { useEffect, useState } from "react";
import {
  acceptFriendRequest,
  getFriendCode,
  getFriends,
  removeFriendship,
  rotateFriendCode,
  sendFriendRequest,
  type FriendsOverview,
} from "../api";
import QrCode from "../components/QrCode";
import { useT } from "../i18n";

const EMPTY: FriendsOverview = { friends: [], incoming: [], outgoing: [] };

export default function Freunde() {
  const t = useT();
  const [code, setCode] = useState<string>("");
  const [data, setData] = useState<FriendsOverview>(EMPTY);
  const [input, setInput] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState<string>("");
  const [error, setError] = useState<string>("");
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    let alive = true;
    Promise.all([getFriendCode(), getFriends()])
      .then(([c, overview]) => {
        if (!alive) return;
        setCode(c.code);
        setData(overview);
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
      const c = await rotateFriendCode();
      setCode(c.code);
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

      {/* Bestätigte Freunde. */}
      <div className="sq-friend-group">
        <h3>{t("friends.listTitle")}</h3>
        {data.friends.length === 0 ? (
          <p className="sq-panel-sub">{t("friends.emptyFriends")}</p>
        ) : (
          <ul className="sq-friend-list">
            {data.friends.map((f) => (
              <li key={f.friendship_id}>
                <span className="sq-friend-name">
                  <span className="sq-friend-avatar" aria-hidden>
                    {f.name.slice(0, 1).toUpperCase()}
                  </span>
                  {f.name}
                </span>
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
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
