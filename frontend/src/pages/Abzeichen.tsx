// Abzeichen (/abzeichen, §11) — verdiente Erfolge aus echten Fahrdaten.
//
// Fünf Stufen je Abzeichen (Bronze→Diamant); ab Diamant zählt der Wert weiter,
// ohne Aufstieg. Die Werte kommen fertig ausgewertet vom Server
// (/me/achievements); hier nur Gruppierung und Anzeige im Karten-Stil.

import { useEffect, useState } from "react";
import * as api from "../api";
import { achievementGroupLabel } from "../labels";
import AchievementCard, { CampaignTitleCard } from "../components/AchievementCard";
import { useT } from "../i18n";
import type { Achievement, CampaignTitle } from "../types";

export default function Abzeichen() {
  const t = useT();
  const [items, setItems] = useState<Achievement[] | null>(null);
  const [titles, setTitles] = useState<CampaignTitle[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api
      .listAchievements()
      .then((list) => active && setItems(list))
      .catch((err) => active && setError(err instanceof Error ? err.message : String(err)));
    // Kampagnen-Titel separat: eigener Endpunkt, kein Fehler hier soll die
    // eigentlichen Abzeichen blockieren — bleibt einfach leer.
    api
      .listCampaignTitles()
      .then((list) => active && setTitles(list))
      .catch(() => active && setTitles([]));
    return () => {
      active = false;
    };
  }, []);

  async function runBackfill() {
    setBusy(true);
    setMsg(null);
    try {
      const res = await api.backfillWeather();
      setItems(await api.listAchievements());
      setMsg(
        res.updated > 0
          ? t("badges.recalcDone", {
              count: res.updated,
              suffix: res.skipped ? t("badges.recalcSkipped", { count: res.skipped }) : "",
            })
          : t("badges.recalcNone"),
      );
    } catch (err) {
      setMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  if (error) return <p className="error">{error}</p>;
  if (!items) return <p>{t("badges.loading")}</p>;

  // In Gruppen zerlegen, Reihenfolge wie vom Server geliefert.
  const groups: string[] = [];
  const byGroup: Record<string, Achievement[]> = {};
  for (const a of items) {
    if (!byGroup[a.group]) {
      byGroup[a.group] = [];
      groups.push(a.group);
    }
    byGroup[a.group].push(a);
  }

  const earned = items.filter((a) => a.tier !== null).length;

  return (
    <>
      <div>
        <div style={{ fontFamily: "var(--font-heading)", fontSize: 26 }}>{t("badges.title")}</div>
        <div style={{ color: "var(--muted)", marginTop: 4 }}>
          {t("badges.intro", { earned, total: items.length })}
        </div>
        <div className="sq-discover-bar">
          <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => void runBackfill()}>
            {busy ? t("badges.recalcBusy") : t("badges.recalc")}
          </button>
          {msg && <span style={{ color: "var(--muted)", fontSize: 13 }}>{msg}</span>}
        </div>
      </div>

      {titles && titles.length > 0 && (
        <div>
          <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 12 }}>
            {t("badges.campaignTitlesHeading")}
          </div>
          <div className="sq-quest-grid">
            {titles.map((title) => (
              <CampaignTitleCard key={title.campaign_id} title={title} />
            ))}
          </div>
        </div>
      )}

      {groups.map((group) => (
        <div key={group}>
          <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 12 }}>
            {achievementGroupLabel(t, group)}
          </div>
          <div className="sq-quest-grid">
            {byGroup[group].map((a) => (
              <AchievementCard key={a.id} a={a} />
            ))}
          </div>
        </div>
      ))}
    </>
  );
}
