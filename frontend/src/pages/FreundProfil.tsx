// Freund-Profil (/freunde/:id) — die Profilseite eines Freundes (§20 Schritt 2).
//
// Wie ein Nutzerprofil aufgebaut: Avatar + Name im Kopf, darunter die Werte in
// Kacheln mit Symbolen — gruppiert nach Kategorie. Sichtbar ist immer nur, was
// der Freund freigegeben hat (§3); nicht freigegebene Kategorien fehlen ganz.

import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getFriendStats, type FriendStats } from "../api";
import AchievementCard from "../components/AchievementCard";
import { useT } from "../i18n";
import { achievementGroupLabel, formStufeLabel } from "../labels";
import type { TFunc } from "../i18n";
import type { Achievement } from "../types";
import ReportLink from "../components/ReportLink";

export default function FreundProfil() {
  const t = useT();
  const { id } = useParams<{ id: string }>();
  const [stats, setStats] = useState<FriendStats | null>(null);
  const [error, setError] = useState<string>("");

  useEffect(() => {
    const uid = Number(id);
    if (!Number.isFinite(uid)) {
      setError("404");
      return;
    }
    let alive = true;
    getFriendStats(uid)
      .then((s) => alive && setStats(s))
      .catch((err: Error) => alive && setError(err.message));
    return () => {
      alive = false;
    };
  }, [id]);

  return (
    <section className="card sq-fprofile">
      <Link to="/freunde" className="sq-fprofile-back">
        ‹ {t("friends.back")}
      </Link>

      {error && <p className="reason sq-friend-error">{error}</p>}

      {stats && (
        <>
          <header className="sq-fprofile-head">
            <span className="sq-fprofile-avatar" aria-hidden>
              {stats.name.slice(0, 1).toUpperCase()}
            </span>
            <div className="sq-fprofile-id">
              <span className="sq-fprofile-name">{stats.name}</span>
              {stats.profile && (
                <span className="sq-fprofile-sub">
                  ⭐ {t("friends.sLevel")} {stats.profile.level}
                  {profileForm(t, stats) && <> · {profileForm(t, stats)}</>}
                </span>
              )}
            </div>
          </header>

          <p className="sq-panel-sub">{t("friends.profileHint")}</p>
          <ReportLink what={`Nutzer #${stats.id} „${stats.name}“`} />

          {isEmpty(stats) && <p className="sq-friend-stats">{t("friends.statsEmpty")}</p>}

          {stats.activity && (
            <Section title={t("friends.secActivity")}>
              <Tile icon="🚴" label={t("friends.sWeekKm")} value={stats.activity.week_distance_km.toFixed(1)} />
              <Tile icon="⛰️" label={t("friends.sWeekHm")} value={String(Math.round(stats.activity.week_ascent_m))} />
              <Tile icon="📅" label={t("friends.sWeekRides")} value={String(stats.activity.week_ride_count)} />
              <Tile icon="🔥" label={t("friends.sStreak")} value={t("friends.sStreakDays", { count: stats.activity.streak_days })} />
            </Section>
          )}

          {stats.exploration && (
            <Section title={t("friends.secExploration")}>
              <Tile icon="🗺️" label={t("friends.sAreas")} value={String(stats.exploration.explored_area_count)} />
              <Tile icon="📍" label={t("friends.sPois")} value={String(stats.exploration.discovered_poi_count)} />
            </Section>
          )}

          {stats.badges && stats.badges.length > 0 && (
            <BadgeSection t={t} badges={stats.badges} />
          )}

          {stats.capacity && (
            <Section title={t("friends.secCapacity")}>
              {stats.capacity.ftp_w != null && (
                <Tile icon="⚡" label={t("friends.sFtp")} value={`${Math.round(stats.capacity.ftp_w)} W`} />
              )}
              {stats.capacity.wkg_age_graded != null && (
                <Tile icon="💪" label={t("friends.sWkg")} value={stats.capacity.wkg_age_graded.toFixed(2)} />
              )}
            </Section>
          )}
        </>
      )}
    </section>
  );
}

// Form-Stufe („II") bzw. Entdecker (E-Bike) für die Kopfzeile — null, wenn nichts da.
function profileForm(t: TFunc, stats: FriendStats): string | null {
  const p = stats.profile;
  if (!p) return null;
  const stufe = formStufeLabel(t, p.form_stufe, p.form_division);
  if (stufe) return stufe;
  return p.is_ebike ? t("friends.sExplorer") : null;
}

function isEmpty(stats: FriendStats): boolean {
  return (
    !stats.profile &&
    !stats.activity &&
    !stats.exploration &&
    !stats.badges &&
    !stats.capacity
  );
}

// Die Abzeichen 1:1 wie auf der eigenen Abzeichen-Seite: nach Gruppe, mit den
// identischen Karten (geteilte AchievementCard).
function BadgeSection({ t, badges }: { t: TFunc; badges: Achievement[] }) {
  const groups: string[] = [];
  const byGroup: Record<string, Achievement[]> = {};
  for (const a of badges) {
    if (!byGroup[a.group]) {
      byGroup[a.group] = [];
      groups.push(a.group);
    }
    byGroup[a.group].push(a);
  }
  return (
    <div className="sq-fprofile-section">
      <h3>{t("friends.secBadges")}</h3>
      {groups.map((group) => (
        <div key={group} className="sq-fprofile-badgegroup">
          <div className="sq-fprofile-badgegroup-title">{achievementGroupLabel(t, group)}</div>
          <div className="sq-quest-grid">
            {byGroup[group].map((a) => (
              <AchievementCard key={a.id} a={a} />
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="sq-fprofile-section">
      <h3>{title}</h3>
      <div className="sq-fprofile-tiles">{children}</div>
    </div>
  );
}

function Tile({ icon, label, value }: { icon: string; label: string; value: string }) {
  return (
    <div className="sq-fprofile-tile">
      <span className="sq-fprofile-tile-icon" aria-hidden>
        {icon}
      </span>
      <span className="sq-fprofile-tile-value">{value}</span>
      <span className="sq-fprofile-tile-label">{label}</span>
    </div>
  );
}
