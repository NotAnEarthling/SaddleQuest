// Saisonziel und Zeitbudget (core/season_goal, PUT /me/goal, PUT /me/weekly-hours).
//
// Das Saisonziel ist ein Ereignis mit Datum (Rennen, Bergtour, Radreise). Die
// Quests planen rückwärts darauf hin: Erholungswochen, Tapering in den letzten
// zehn Tagen, Tag X. Das Zeitbudget kürzt lockere Einheiten auf die Stunden, die
// pro Woche da sind. Beides ändert nie, OB hart gefahren wird (§3.4).

import { useState } from "react";
import * as api from "../api";
import { useI18n, useT, localeTag } from "../i18n";
import type { GoalKind, SeasonGoal } from "../types";

const KINDS: GoalKind[] = ["race", "climb", "tour"];
const KIND_ICON: Record<GoalKind, string> = { race: "🏁", climb: "⛰️", tour: "🧳" };

export default function ZielKarte({
  goal,
  weeklyHours,
  onChanged,
}: {
  goal: SeasonGoal | null;
  weeklyHours: number | null;
  onChanged: () => Promise<void>;
}) {
  const t = useT();
  const { lang } = useI18n();
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(goal?.name ?? "");
  const [date, setDate] = useState(goal?.date ?? "");
  const [kind, setKind] = useState<GoalKind>(goal?.kind ?? "race");
  const [hours, setHours] = useState(weeklyHours != null ? String(weeklyHours) : "");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setErr(null);
    try {
      await fn();
      await onChanged();
      setEditing(false);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  const dateLabel = goal
    ? new Date(`${goal.date}T12:00:00`).toLocaleDateString(localeTag(lang), {
        day: "numeric",
        month: "long",
        year: "numeric",
      })
    : "";

  return (
    <div className="sq-questcard">
      <div className="sq-questcard-head">
        <span className="sq-questcard-title">🎯 {t("quests.goal.title")}</span>
        {!editing && (
          <button type="button" className="btn btn-ghost" onClick={() => setEditing(true)}>
            {goal ? t("quests.goal.edit") : t("quests.goal.set")}
          </button>
        )}
      </div>

      {!editing && goal && (
        <div style={{ marginTop: 8 }}>
          <div style={{ fontWeight: 700, fontSize: 16 }}>
            {KIND_ICON[goal.kind]} {goal.name}
          </div>
          <div style={{ color: "var(--color-neutral-700)", fontSize: 14, marginTop: 2 }}>
            {dateLabel} ·{" "}
            {goal.days_left === 0
              ? t("quests.goal.today")
              : t("quests.goal.daysLeft", { days: goal.days_left })}
            {goal.phase && ` · ${t(`quests.goal.phase.${goal.phase}`)}`}
          </div>
          {goal.phase && (
            <div className="reason" style={{ marginTop: 6 }}>
              {t(`quests.goal.phaseHint.${goal.phase}`)}
            </div>
          )}
        </div>
      )}
      {!editing && !goal && (
        <div style={{ color: "var(--color-neutral-700)", fontSize: 14, marginTop: 6 }}>
          {t("quests.goal.empty")}
        </div>
      )}
      {!editing && (
        <div style={{ color: "var(--color-neutral-700)", fontSize: 14, marginTop: 8 }}>
          ⏱️{" "}
          {weeklyHours != null
            ? t("quests.goal.hoursSet", { hours: weeklyHours })
            : t("quests.goal.hoursNone")}
        </div>
      )}

      {editing && (
        <form
          className="sq-goal-form"
          onSubmit={(e) => {
            e.preventDefault();
            void run(async () => {
              if (name.trim() && date) await api.setGoal({ name: name.trim(), date, kind });
              const h = hours.trim() === "" ? null : Number(hours.replace(",", "."));
              if (h !== weeklyHours) await api.setWeeklyHours(h);
            });
          }}
        >
          <label>
            {t("quests.goal.name")}
            <input
              className="sq-input"
              value={name}
              maxLength={80}
              placeholder={t("quests.goal.namePlaceholder")}
              onChange={(e) => setName(e.target.value)}
            />
          </label>
          <label>
            {t("quests.goal.date")}
            <input className="sq-input" type="date" value={date} onChange={(e) => setDate(e.target.value)} />
          </label>
          <div className="sq-goal-kinds">
            {KINDS.map((k) => (
              <button
                key={k}
                type="button"
                className={`btn ${kind === k ? "btn-primary" : "btn-secondary"}`}
                onClick={() => setKind(k)}
              >
                {KIND_ICON[k]} {t(`quests.goal.kind.${k}`)}
              </button>
            ))}
          </div>
          <label>
            {t("quests.goal.hours")}
            <input
              className="sq-input"
              inputMode="decimal"
              value={hours}
              placeholder={t("quests.goal.hoursPlaceholder")}
              onChange={(e) => setHours(e.target.value)}
            />
          </label>
          <div className="sq-goal-actions">
            <button type="submit" className="btn btn-primary" disabled={busy}>
              {t("quests.goal.save")}
            </button>
            {goal && (
              <button
                type="button"
                className="btn btn-ghost"
                disabled={busy}
                onClick={() => void run(() => api.deleteGoal())}
              >
                {t("quests.goal.remove")}
              </button>
            )}
            <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => setEditing(false)}>
              {t("quests.goal.cancel")}
            </button>
          </div>
        </form>
      )}
      {err && <p className="error">{err}</p>}
    </div>
  );
}
