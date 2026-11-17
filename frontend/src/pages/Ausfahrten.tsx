// Ausfahrten (/ausfahrten) — geplante gemeinsame Ausfahrten (§20 Schritt 3).
//
// Zwei Sichtbarkeiten (§3, Privacy): öffentlich = über die grobe REGION
// auffindbar, in der man gerade ist (nie über die exakte Position); privat = nur
// eingeladene Freunde. Der Treffpunkt setzt der Organisator selbst (ein
// öffentlicher Ort). Eingeladen werden können nur bestätigte Freunde.

import { useCallback, useEffect, useState } from "react";
import {
  createPlannedRide,
  deletePlannedRide,
  discoverPlannedRides,
  geocode,
  getFriends,
  getMyPlannedRides,
  joinPlannedRide,
  leavePlannedRide,
  type FriendItem,
  type GeoResult,
  type MyPlannedRides,
  type PlannedRide,
  type RideVisibility,
} from "../api";
import { useCurrentLocation } from "../hooks/useCurrentLocation";
import { localeTag, useI18n, useT } from "../i18n";
import type { TFunc } from "../i18n";
import ReportLink from "../components/ReportLink";

const EMPTY: MyPlannedRides = { organizing: [], joined: [], invited: [] };

export default function Ausfahrten() {
  const t = useT();
  const { lang } = useI18n();
  const { coords } = useCurrentLocation();

  const [mine, setMine] = useState<MyPlannedRides>(EMPTY);
  const [nearby, setNearby] = useState<PlannedRide[]>([]);
  const [friends, setFriends] = useState<FriendItem[]>([]);
  const [error, setError] = useState<string>("");
  const [toast, setToast] = useState<string>("");

  const reloadMine = useCallback(async () => {
    setMine(await getMyPlannedRides());
  }, []);

  useEffect(() => {
    let alive = true;
    Promise.all([getMyPlannedRides(), getFriends()])
      .then(([m, f]) => {
        if (!alive) return;
        setMine(m);
        setFriends(f.friends);
      })
      .catch((err: Error) => alive && setError(err.message));
    return () => {
      alive = false;
    };
  }, []);

  // Discovery hängt am Standort — neu laden, sobald ein Fix da ist.
  useEffect(() => {
    if (!coords) return;
    let alive = true;
    discoverPlannedRides(coords.lat, coords.lon)
      .then((r) => alive && setNearby(r))
      .catch(() => alive && setNearby([]));
    return () => {
      alive = false;
    };
  }, [coords]);

  async function refreshDiscovery() {
    if (coords) {
      try {
        setNearby(await discoverPlannedRides(coords.lat, coords.lon));
      } catch {
        /* still lassen */
      }
    }
  }

  async function act(fn: () => Promise<unknown>) {
    setError("");
    try {
      await fn();
      await Promise.all([reloadMine(), refreshDiscovery()]);
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <section className="card sq-rides">
      <h2>{t("plannedRides.title")}</h2>
      {toast && <p className="sq-friend-toast">{toast}</p>}
      {error && <p className="reason sq-friend-error">{error}</p>}

      {/* In der Nähe (öffentliche Discovery). */}
      <div className="sq-friend-group">
        <h3>{t("plannedRides.nearby")}</h3>
        {nearby.length === 0 ? (
          <p className="sq-panel-sub">{t("plannedRides.nearbyEmpty")}</p>
        ) : (
          <div className="sq-ride-list">
            {nearby.map((r) => (
              <RideCard key={r.id} r={r} t={t} lang={lang} onAct={act} />
            ))}
          </div>
        )}
      </div>

      {/* Einladungen. */}
      {mine.invited.length > 0 && (
        <div className="sq-friend-group">
          <h3>{t("plannedRides.invited")}</h3>
          <div className="sq-ride-list">
            {mine.invited.map((r) => (
              <RideCard key={r.id} r={r} t={t} lang={lang} onAct={act} />
            ))}
          </div>
        </div>
      )}

      {/* Meine Ausfahrten (organisiert + zugesagt). */}
      <div className="sq-friend-group">
        <h3>{t("plannedRides.mine")}</h3>
        {mine.organizing.length === 0 && mine.joined.length === 0 ? (
          <p className="sq-panel-sub">{t("plannedRides.noneMine")}</p>
        ) : (
          <div className="sq-ride-list">
            {mine.organizing.map((r) => (
              <RideCard key={r.id} r={r} t={t} lang={lang} onAct={act} />
            ))}
            {mine.joined.map((r) => (
              <RideCard key={r.id} r={r} t={t} lang={lang} onAct={act} />
            ))}
          </div>
        )}
      </div>

      {/* Neue Ausfahrt anlegen. */}
      <CreateRideForm
        t={t}
        friends={friends}
        near={coords}
        onCreated={async () => {
          setToast(t("plannedRides.created"));
          setTimeout(() => setToast(""), 2500);
          await Promise.all([reloadMine(), refreshDiscovery()]);
        }}
        onError={setError}
      />
    </section>
  );
}

// --- Eine Ausfahrt-Karte mit rollenabhängigen Aktionen -----------------------

function RideCard({
  r,
  t,
  lang,
  onAct,
}: {
  r: PlannedRide;
  t: TFunc;
  lang: string;
  onAct: (fn: () => Promise<unknown>) => Promise<void>;
}) {
  const when = formatWhen(r.start_time, lang);
  return (
    <div className="sq-ride-card">
      <div className="sq-ride-head">
        <span className="sq-ride-title">{r.title}</span>
        <span className={`sq-ride-badge ${r.visibility}`}>
          {r.visibility === "public" ? t("plannedRides.publicBadge") : t("plannedRides.privateBadge")}
        </span>
      </div>
      <div className="sq-ride-meta">
        <span>🕒 {when}</span>
        <span>📍 {r.meetup_name}</span>
        {r.distance_km != null && <span>🚴 {r.distance_km} km</span>}
        <span>👥 {t("plannedRides.attendees", { count: r.attendee_count })}</span>
      </div>
      {r.note && <p className="sq-ride-note">{r.note}</p>}
      <div className="sq-ride-actions">
        {r.my_role !== "organizer" && (
          <ReportLink what={`Ausfahrt #${r.id} „${r.title}“ (${r.organizer.name})`} />
        )}
        {r.my_role === "organizer" && (
          <button
            type="button"
            className="btn btn-ghost"
            onClick={() => {
              if (window.confirm(t("plannedRides.delConfirm", { title: r.title }))) {
                void onAct(() => deletePlannedRide(r.id));
              }
            }}
          >
            {t("plannedRides.del")}
          </button>
        )}
        {r.my_role === "none" && (
          <button type="button" className="btn btn-primary" onClick={() => void onAct(() => joinPlannedRide(r.id))}>
            {t("plannedRides.join")}
          </button>
        )}
        {r.my_role === "invited" && (
          <>
            <button type="button" className="btn btn-primary" onClick={() => void onAct(() => joinPlannedRide(r.id))}>
              {t("plannedRides.accept")}
            </button>
            <button type="button" className="btn btn-ghost" onClick={() => void onAct(() => leavePlannedRide(r.id))}>
              {t("plannedRides.decline")}
            </button>
          </>
        )}
        {r.my_role === "joined" && (
          <button type="button" className="btn btn-ghost" onClick={() => void onAct(() => leavePlannedRide(r.id))}>
            {t("plannedRides.leave")}
          </button>
        )}
      </div>
    </div>
  );
}

// --- Formular: neue Ausfahrt -------------------------------------------------

function CreateRideForm({
  t,
  friends,
  near,
  onCreated,
  onError,
}: {
  t: TFunc;
  friends: FriendItem[];
  near: { lat: number; lon: number } | null;
  onCreated: () => Promise<void>;
  onError: (msg: string) => void;
}) {
  const [title, setTitle] = useState("");
  const [note, setNote] = useState("");
  const [when, setWhen] = useState("");
  const [visibility, setVisibility] = useState<RideVisibility>("public");
  const [distance, setDistance] = useState("");
  const [meetupName, setMeetupName] = useState("");
  const [meetup, setMeetup] = useState<{ lat: number; lon: number } | null>(null);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<GeoResult[]>([]);
  const [invited, setInvited] = useState<Set<number>>(new Set());
  const [busy, setBusy] = useState(false);

  async function search() {
    if (!query.trim()) return;
    try {
      setResults(await geocode(query.trim(), near ?? undefined));
    } catch (err) {
      onError((err as Error).message);
    }
  }

  function pick(g: GeoResult) {
    setMeetup({ lat: g.lat, lon: g.lon });
    if (!meetupName.trim()) setMeetupName(g.name);
    setResults([]);
    setQuery("");
  }

  function useHere() {
    if (!near) return;
    setMeetup({ lat: near.lat, lon: near.lon });
    if (!meetupName.trim()) setMeetupName(t("plannedRides.useLocation"));
  }

  function toggleFriend(id: number) {
    setInvited((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  const ready = title.trim() && when && meetupName.trim() && meetup && !busy;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!ready || !meetup) return;
    setBusy(true);
    onError("");
    try {
      await createPlannedRide({
        title: title.trim(),
        note: note.trim() || undefined,
        meetup_lat: meetup.lat,
        meetup_lon: meetup.lon,
        meetup_name: meetupName.trim(),
        start_time: new Date(when).toISOString(),
        visibility,
        distance_km: distance ? Number(distance) : undefined,
        invite_user_ids: visibility === "private" ? [...invited] : [],
      });
      // Formular zurücksetzen.
      setTitle("");
      setNote("");
      setWhen("");
      setDistance("");
      setMeetupName("");
      setMeetup(null);
      setInvited(new Set());
      await onCreated();
    } catch (err) {
      onError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="sq-panel sq-ride-form" onSubmit={(e) => void submit(e)}>
      <div className="sq-panel-title">{t("plannedRides.create")}</div>

      <label className="sq-field">
        <span>{t("plannedRides.fTitle")}</span>
        <input type="text" value={title} maxLength={120} onChange={(e) => setTitle(e.target.value)} />
      </label>

      <label className="sq-field">
        <span>{t("plannedRides.fWhen")}</span>
        <input type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} />
      </label>

      {/* Treffpunkt: Ort suchen oder aktuellen Standort verwenden. */}
      <label className="sq-field">
        <span>{t("plannedRides.fMeetupName")}</span>
        <input
          type="text"
          value={meetupName}
          maxLength={160}
          onChange={(e) => setMeetupName(e.target.value)}
        />
      </label>
      <div className="sq-ride-meetup">
        <div className="sq-ride-search">
          <input
            type="text"
            value={query}
            placeholder={t("plannedRides.searchPlace")}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                void search();
              }
            }}
          />
          <button type="button" className="btn btn-ghost" onClick={() => void search()}>
            {t("plannedRides.search")}
          </button>
          <button type="button" className="btn btn-ghost" disabled={!near} onClick={useHere}>
            {t("plannedRides.useLocation")}
          </button>
        </div>
        {results.length > 0 && (
          <ul className="sq-geo-results">
            {results.map((g, i) => (
              <li key={i}>
                <button type="button" onClick={() => pick(g)}>
                  {g.label}
                </button>
              </li>
            ))}
          </ul>
        )}
        {meetup && <p className="sq-ride-meetup-ok">{t("plannedRides.meetupSet")}</p>}
        <p className="sq-panel-sub">{t("plannedRides.meetupHint")}</p>
      </div>

      <label className="sq-field">
        <span>{t("plannedRides.fDistance")}</span>
        <input
          type="number"
          min={1}
          max={1000}
          value={distance}
          onChange={(e) => setDistance(e.target.value)}
        />
      </label>

      <label className="sq-field">
        <span>{t("plannedRides.fNote")}</span>
        <input type="text" value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} />
      </label>

      {/* Sichtbarkeit. */}
      <fieldset className="sq-ride-vis">
        <legend>{t("plannedRides.fVisibility")}</legend>
        <label className="sq-vis-row">
          <input
            type="radio"
            name="visibility"
            checked={visibility === "public"}
            onChange={() => setVisibility("public")}
          />
          <span>{t("plannedRides.visPublic")}</span>
        </label>
        <label className="sq-vis-row">
          <input
            type="radio"
            name="visibility"
            checked={visibility === "private"}
            onChange={() => setVisibility("private")}
          />
          <span>{t("plannedRides.visPrivate")}</span>
        </label>
      </fieldset>

      {/* Freunde einladen (nur bei privat). */}
      {visibility === "private" && (
        <div className="sq-ride-invite">
          <span className="sq-panel-sub">{t("plannedRides.invite")}</span>
          {friends.length === 0 ? (
            <p className="sq-panel-sub">{t("plannedRides.noFriends")}</p>
          ) : (
            <ul className="sq-vis-list">
              {friends.map((f) => (
                <li key={f.id}>
                  <label className="sq-vis-row">
                    <input
                      type="checkbox"
                      checked={invited.has(f.id)}
                      onChange={() => toggleFriend(f.id)}
                    />
                    <span>{f.name}</span>
                  </label>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      <button type="submit" className="btn btn-primary" disabled={!ready}>
        {t("plannedRides.submit")}
      </button>
    </form>
  );
}

function formatWhen(iso: string, lang: string): string {
  const d = new Date(iso);
  const tag = localeTag(lang);
  const date = d.toLocaleDateString(tag, { weekday: "short", day: "numeric", month: "short" });
  const time = d.toLocaleTimeString(tag, { hour: "2-digit", minute: "2-digit" });
  return `${date} · ${time}`;
}
