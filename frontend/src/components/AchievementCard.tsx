// Eine Abzeichen-Karte (§11) — geteilt zwischen der eigenen Abzeichen-Seite und
// dem Freund-Profil, damit beide EXAKT gleich aussehen. Fünf Stufen je Abzeichen
// (Bronze→Diamant), Stufen-Pips, Wert + Fortschrittsbalken zur nächsten Stufe.

import {
  TIER_COLOR,
  TIER_SEQUENCE,
  tierLabel,
  achievementName,
  achievementDesc,
  achievementUnit,
  campaignField,
} from "../labels";
import { localeTag, useI18n, useT } from "../i18n";
import type { Achievement, CampaignTitle } from "../types";

function fmt(n: number): string {
  return n.toLocaleString("de-DE", { maximumFractionDigits: 0 });
}

export function TierBadge({ tier }: { tier: string | null }) {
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

export function TierPips({ tier }: { tier: string | null }) {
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

export default function AchievementCard({ a }: { a: Achievement }) {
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

// Kampagnen-Titel (§10 Typ 3): anders als die 5-Stufen-Abzeichen oben nicht
// gestuft, sondern STAPELBAR — ein nummerierter Pip je Abschluss (1, 2, 3, …).
// Kein Deckel: jede echte Wiederholung der Kampagne zählt weiter (§3, ehrlich).
export function StackPips({ count }: { count: number }) {
  return (
    <span className="sq-stack-pips" aria-hidden>
      {Array.from({ length: count }, (_, i) => (
        <i key={i} className="sq-stack-pip">
          {i + 1}
        </i>
      ))}
    </span>
  );
}

export function CampaignTitleCard({ title }: { title: CampaignTitle }) {
  const t = useT();
  const { lang } = useI18n();
  const reward = campaignField(t, title.campaign_id, "reward", title.title_reward);
  const name = campaignField(t, title.campaign_id, "title", title.campaign_title);
  return (
    <div className="sq-questcard">
      <div className="sq-questcard-head">
        <span className="sq-questcard-title">👑 {reward}</span>
        <span className="sq-tier-badge" style={{ background: "var(--color-accent-500)" }}>
          {t("badges.stackCount", { count: title.count })}
        </span>
      </div>
      <div style={{ color: "var(--muted)", fontSize: 14, marginTop: 6 }}>{name}</div>

      <div style={{ marginTop: 10 }}>
        <StackPips count={title.count} />
      </div>

      <div style={{ color: "var(--muted)", fontSize: 12, marginTop: 10 }}>
        {t("badges.lastCompleted", {
          date: new Date(title.last_completed_at).toLocaleDateString(localeTag(lang)),
        })}
      </div>
    </div>
  );
}
