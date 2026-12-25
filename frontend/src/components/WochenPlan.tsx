// Wochenvorschau mit Soll/Ist (core/week_plan.py, GET /me/quests/today → week).
//
// Oben drei Ringe: Fahrzeit (Ist von Soll), Ausfahrten, harte Einheiten. Darunter
// die sieben Tage: vergangene mit dem, was geplant war und was gefahren wurde,
// heute die Tages-Quest, danach die Vorschau. Die Vorschau rechnet der Server bei
// jedem Abruf aus den echten Fahrten neu (§9 „um die echte Fahrt herum planen").
// Darum gibt es kein „verpasst": ein vergangener Tag ohne Fahrt ist einfach leer.

import { useI18n, useT, localeTag } from "../i18n";
import { QUEST_ICONS, questText } from "../labels";
import type { WeekPlan, WeekDay } from "../types";

function minLabel(min: number): string {
  const h = Math.floor(min / 60);
  const m = Math.round(min % 60);
  if (h === 0) return `${m} min`;
  return m === 0 ? `${h} h` : `${h} h ${m}`;
}

function Ring({
  done,
  target,
  color,
  label,
  value,
  sub,
}: {
  done: number;
  target: number;
  color: string;
  label: string;
  value: string;
  sub: string;
}) {
  const r = 26;
  const c = 2 * Math.PI * r;
  const share = target > 0 ? Math.min(1, done / target) : done > 0 ? 1 : 0;
  return (
    <div className="sq-weekplan-ring">
      <svg width="64" height="64" viewBox="0 0 64 64" aria-hidden="true">
        <circle cx="32" cy="32" r={r} fill="none" stroke="var(--color-neutral-200)" strokeWidth="7" />
        <circle
          cx="32"
          cy="32"
          r={r}
          fill="none"
          stroke={color}
          strokeWidth="7"
          strokeLinecap="round"
          strokeDasharray={`${share * c} ${c}`}
          transform="rotate(-90 32 32)"
        />
      </svg>
      <div className="sq-weekplan-ring-value">{value}</div>
      <div className="sq-weekplan-ring-sub">{sub}</div>
      <div className="sq-weekplan-ring-label">{label}</div>
    </div>
  );
}

function DayRow({ day, lang }: { day: WeekDay; lang: string }) {
  const t = useT();
  const date = new Date(`${day.day}T12:00:00`);
  const weekday = date.toLocaleDateString(localeTag(lang), { weekday: "short" });
  const dom = date.getDate();
  const q = day.quest;
  const isRest = !q || q.quest_type === "recovery";
  const ridden = day.ridden_min > 0;

  let title: string;
  if (q) {
    title = `${QUEST_ICONS[q.quest_type] ?? "•"} ${questText(t, q.title_key, q.params, q.title)}`;
  } else if (day.status === "past") {
    title = ridden ? t("quests.plan.freeRide") : "–";
  } else {
    title = `${QUEST_ICONS.recovery} ${t("quests.plan.restDay")}`;
  }

  return (
    <div className={`sq-weekplan-day sq-weekplan-day--${day.status}`}>
      <div className="sq-weekplan-date">
        <span>{weekday}</span>
        <b>{dom}</b>
      </div>
      <div className="sq-weekplan-body">
        <div className="sq-weekplan-title">
          {title}
          {day.status === "today" && <span className="sq-weekplan-tag">{t("quests.plan.today")}</span>}
        </div>
        {q && !isRest && day.status !== "past" && day.planned_min > 0 && (
          <div className="sq-weekplan-meta">
            {t("quests.plan.planned")} {minLabel(day.planned_min)}
          </div>
        )}
        {ridden && (
          <div className="sq-weekplan-ridden">
            ✓ {t("quests.plan.ridden")} {minLabel(day.ridden_min)}
            {day.ridden_hard ? ` · ${t("quests.plan.hard")}` : ""}
          </div>
        )}
      </div>
    </div>
  );
}

export default function WochenPlan({ week }: { week: WeekPlan }) {
  const t = useT();
  const { lang } = useI18n();
  return (
    <div>
      <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 4 }}>{t("quests.week.title")}</div>
      <div className="reason" style={{ marginBottom: 12 }}>
        {t("quests.plan.previewHint")}
      </div>
      <div className="sq-questcard">
        <div className="sq-weekplan-rings">
          <Ring
            done={week.ridden_min}
            target={week.planned_min}
            color="var(--color-accent-2-500)"
            label={t("quests.plan.ringTime")}
            value={minLabel(week.ridden_min)}
            sub={`/ ${minLabel(week.planned_min)}`}
          />
          <Ring
            done={week.rides_done}
            target={week.rides_target}
            color="var(--color-warning, #f2a541)"
            label={t("quests.week.rides")}
            value={String(week.rides_done)}
            sub={`/ ${week.rides_target}`}
          />
          {week.hard_target > 0 && (
            <Ring
              done={week.hard_done}
              target={week.hard_target}
              color="var(--color-accent)"
              label={t("quests.week.bosses")}
              value={String(week.hard_done)}
              sub={`/ ${week.hard_target}`}
            />
          )}
        </div>
        <div className="sq-weekplan-days">
          {week.days.map((d) => (
            <DayRow key={d.day} day={d} lang={lang} />
          ))}
        </div>
      </div>
    </div>
  );
}
