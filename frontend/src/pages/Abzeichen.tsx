// Abzeichen (/abzeichen, §11) — verdiente Erfolge aus echten Fahrdaten.
//
// Fünf Stufen je Abzeichen (Bronze→Diamant); ab Diamant zählt der Wert weiter,
// ohne Aufstieg. Die Werte kommen fertig ausgewertet vom Server
// (/me/achievements); hier nur Gruppierung und Anzeige im Karten-Stil.

import { useEffect, useState } from "react";
import * as api from "../api";
import {
  TIER_COLOR,
  TIER_SEQUENCE,
  tierLabel,
  achievementName,
  achievementDesc,
  achievementGroupLabel,
  achievementUnit,
} from "../labels";
import { useT } from "../i18n";
import type { Achievement } from "../types";

function fmt(n: number): string {
  return n.toLocaleString("de-DE", { maximumFractionDigits: 0 });
}

function TierBadge({ tier }: { tier: string | null }) {
  const t = useT();
  if (!tier) {
    return <span className="sq-tier-badge none">{t("badges.notYet")}</span>;
  }
  return (
    <span className="sq-tier-badge" style={{ background: TIER_COLOR[tier] }}>
      {tierLabel(t, tier)}
    </span>
  );
}

function TierPips({ tier }: { tier: string | null }) {
  const t = useT();
  const reached = tier ? TIER_SEQUENCE.indexOf(tier as (typeof TIER_SEQUENCE)[number]) : -1;
  return (
    <span className="sq-tier-pips" aria-hidden>
      {TIER_SEQUENCE.map((k, i) => (
        <i
          key={k}
          className="sq-tier-pip"
          title={tierLabel(t, k)}
          style={{
            background: i <= reached ? TIER_COLOR[k] : "transparent",
            borderColor: TIER_COLOR[k],
          }}
        />
      ))}
    </span>
  );
}

function AchievementCard({ a }: { a: Achievement }) {
  const t = useT();
  const reached = a.tier ? TIER_SEQUENCE.indexOf(a.tier as (typeof TIER_SEQUENCE)[number]) : -1;
  const nextTierKey = a.next_threshold !== null ? TIER_SEQUENCE[reached + 1] : null;
  const barColor = a.tier ? TIER_COLOR[a.tier] : "var(--color-neutral-500)";

  return (
    <div className="sq-questcard">
      <div className="sq-questcard-head">
        <span className="sq-questcard-title">{achievementName(t, a.id)}</span>
        <TierBadge tier={a.tier} />
      </div>
      <div style={{ color: "var(--muted)", fontSize: 14, marginTop: 6 }}>
        {achievementDesc(t, a.id)}
      </div>

      <div style={{ display: "flex", alignItems: "baseline", gap: 8, marginTop: 10 }}>
        <span style={{ fontFamily: "var(--font-heading)", fontSize: 22 }}>{fmt(a.value)}</span>
        <span style={{ color: "var(--muted)", fontSize: 13 }}>{achievementUnit(t, a.unit)}</span>
        <span style={{ marginLeft: "auto" }}>
          <TierPips tier={a.tier} />
        </span>
      </div>

      <div className="sq-bar-track" style={{ height: 9, marginTop: 10 }}>
        <div
          className="sq-bar-fill"
          style={{ width: `${Math.round(a.progress * 100)}%`, background: barColor }}
        />
      </div>
      <div style={{ color: "var(--muted)", fontSize: 12, marginTop: 6 }}>
        {nextTierKey
          ? t("badges.nextTier", {
              tier: tierLabel(t, nextTierKey),
              value: fmt(a.next_threshold as number),
              unit: achievementUnit(t, a.unit),
            })
          : t("badges.topReached")}
      </div>
    </div>
  );
}

export default function Abzeichen() {
  const t = useT();
  const [items, setItems] = useState<Achievement[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api
      .listAchievements()
      .then((list) => active && setItems(list))
      .catch((err) => active && setError(err instanceof Error ? err.message : String(err)));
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
