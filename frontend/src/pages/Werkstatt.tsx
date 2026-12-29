// Werkstatt eines Rads (Konzept 06.12.2026): Verschleißzähler je Bauteil,
// Wartung eintragen, Teil tauschen, Intervalle anpassen, Serviceheft.
//
// Zuerst fürs iPhone gedacht: große Tippflächen, Eintragen in höchstens zwei
// Taps, keine Tabellen. Alle Zahlen rechnet der Server bei jedem Abruf frisch aus
// den Fahrten (core/maintenance.py) — hier wird nichts gezählt.

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import * as api from "../api";
import BikeUmbau from "../components/BikeUmbau";
import WorkshopGuideView from "../components/WorkshopGuideView";
import { PartHero } from "../components/WorkshopScene";
import { useAuth } from "../hooks/useAuth";
import { localeTag, useI18n, useT } from "../i18n";
import { barColor, partName, progressText, taskTitle, usedRemaining } from "../lib/workshop";
import { guideFor, guideLang, partInfo } from "../lib/workshopGuides";
import type {
  ChainLube,
  IntervalMetrics,
  MaintenanceLogResult,
  MaintenanceResult,
  MaintenanceTask,
  Workshop,
  WorkshopComponent,
  WorkshopTask,
} from "../types";

function fehlerText(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

interface Feedback {
  result: MaintenanceLogResult;
  /** Echtes Teil getauscht, das der Umbau kennt → Reiter im Umbau, den der Hinweis öffnet. */
  customize?: string;
}

/** Werkstatt-Teil (core/maintenance) → Umbau-Reiter, in dem man sein Aussehen nachzieht. */
const CUSTOMIZE_GROUP: Record<string, string> = { tires: "wheels" };

export default function Werkstatt() {
  const { bikeId } = useParams();
  const t = useT();
  const { reload } = useAuth();
  const [ws, setWs] = useState<Workshop | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [openId, setOpenId] = useState<number | null>(null);
  const [feedback, setFeedback] = useState<Feedback | null>(null);
  const [setupDismissed, setSetupDismissed] = useState(false);
  const [busy, setBusy] = useState(false);
  // Reiter: Pflege (Wartung) | Umbau (Aussehen des 3D-Rads), in der Adresse (?tab=umbau)
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "umbau" ? "umbau" : "pflege";
  const setTab = (next: "pflege" | "umbau", group?: string) =>
    setParams(next === "umbau" ? { tab: "umbau", ...(group ? { fach: group } : {}) } : {}, { replace: true });

  const load = useCallback(async () => {
    try {
      setWs(await api.getWorkshop(Number(bikeId)));
    } catch (err) {
      setError(fehlerText(err));
    }
  }, [bikeId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function run<T>(fn: () => Promise<T>): Promise<T | undefined> {
    setBusy(true);
    setError(null);
    try {
      const out = await fn();
      await load();
      return out;
    } catch (err) {
      setError(fehlerText(err));
      return undefined;
    } finally {
      setBusy(false);
    }
  }

  async function log(comp: WorkshopComponent, task: MaintenanceTask, result: MaintenanceResult, note?: string, newLabel?: string) {
    const out = await run(() =>
      api.logMaintenance(comp.id, { task, result, note: note || undefined, new_label: newLabel || undefined }),
    );
    if (out) {
      // Echtes Teil getauscht → einmal anbieten, das 3D-Rad nachzuziehen (nie automatisch)
      setFeedback({ result: out, customize: result === "replaced" ? CUSTOMIZE_GROUP[comp.kind] : undefined });
      if (out.new_component_id) setOpenId(out.new_component_id);
      void reload();
    }
  }

  async function undo(eventId: number, componentId?: number) {
    await run(() => api.undoMaintenance(eventId));
    setFeedback(null);
    if (componentId) setOpenId(componentId);
    void reload();
  }

  if (error && !ws) {
    return (
      <div className="sq-panel">
        <p className="error">{error}</p>
        <Link className="btn btn-secondary" to="/dashboard" style={{ alignSelf: "flex-start" }}>
          {t("workshop.back")}
        </Link>
      </div>
    );
  }
  if (!ws) return <p>…</p>;

  const visible = ws.components.filter((c) => !c.hidden);
  const hidden = ws.components.filter((c) => c.hidden);
  // Teil-Seite (Vorlage Video 28.12.2026): ein angetipptes Teil füllt die Seite,
  // „‹ Werkstatt“ führt zurück zur Liste.
  const openComp = tab === "pflege" ? visible.find((c) => c.id === openId) : undefined;
  const openPart = (id: number | null) => {
    setOpenId(id);
    window.scrollTo({ top: 0 });
  };

  if (openComp) {
    return (
      <>
        <button type="button" className="btn btn-ghost" style={{ alignSelf: "flex-start" }} onClick={() => openPart(null)}>
          {t("workshop.card.back")}
        </button>
        {error && <p className="error">{error}</p>}
        {feedback && (
          <FeedbackToast
            feedback={feedback}
            busy={busy}
            onUndo={() => void undo(feedback.result.event_id, openComp.id)}
            onCustomize={(g) => {
              setFeedback(null);
              openPart(null);
              setTab("umbau", g);
            }}
          />
        )}
        <ComponentRow
          comp={openComp}
          chainLube={ws.bike.chain_lube}
          open
          busy={busy}
          onToggle={() => openPart(null)}
          onLog={(task, result, note, label) => void log(openComp, task, result, note, label)}
          onSnooze={(task) => void run(() => api.updateComponent(openComp.id, { snooze_task: task }))}
          onHide={() => {
            openPart(null);
            void run(() => api.updateComponent(openComp.id, { hidden: true }));
          }}
          onUndo={(eventId) => void undo(eventId, openComp.id)}
          onIntervals={(overrides) => void run(() => api.updateComponent(openComp.id, { interval_overrides: overrides }))}
          onResetIntervals={() => void run(() => api.updateComponent(openComp.id, { reset_intervals: true }))}
          onRename={(label) => void run(() => api.updateComponent(openComp.id, { label }))}
        />
      </>
    );
  }

  return (
    <>
      <Link className="btn btn-ghost" to="/dashboard" style={{ alignSelf: "flex-start" }}>
        {t("workshop.back")}
      </Link>

      <section className="sq-panel sq-ws-head">
        <div>
          <h2 style={{ margin: 0 }}>
            🔧 {t("workshop.title")} · {ws.bike.name}
          </h2>
          <div className="reason">
            {t(`settings.equipment.${ws.bike.bike_type}`)}
            {ws.bike.is_ebike ? " · 🔋" : ""} · {t("workshop.totalKm", { km: Math.round(ws.total_km) })}
          </div>
        </div>
        {ws.top_shape ? (
          <span className="sq-ws-seal">✨ {t("workshop.topShape")}</span>
        ) : (
          <span className="sq-ws-due">{t("workshop.dueBadge", { count: ws.due_count })}</span>
        )}
      </section>

      <div className="sq-ws-tabs" role="tablist">
        <button type="button" role="tab" aria-selected={tab === "pflege"} className={tab === "pflege" ? "on" : ""} onClick={() => setTab("pflege")}>
          🔧 {t("workshop.tabCare")}
        </button>
        <button type="button" role="tab" aria-selected={tab === "umbau"} className={tab === "umbau" ? "on" : ""} onClick={() => setTab("umbau")}>
          🎨 {t("workshop.tabCustom")}
        </button>
      </div>

      {tab === "umbau" ? (
        <BikeUmbau bikeId={ws.bike.id} initialGroup={params.get("fach") ?? undefined} />
      ) : (
        <>
        {error && <p className="error">{error}</p>}

        {feedback && (
          <FeedbackToast
            feedback={feedback}
            busy={busy}
            onUndo={() => void undo(feedback.result.event_id)}
            onCustomize={(g) => {
              setFeedback(null);
              setTab("umbau", g);
            }}
          />
        )}

        {ws.setup_pending && !setupDismissed && (
          <SetupWizard
            ws={ws}
            busy={busy}
            onSkip={() => setSetupDismissed(true)}
            onSave={(entries) => void run(() => api.setupWorkshop(ws.bike.id, entries))}
          />
        )}

        <ChainLubePanel
          value={ws.bike.chain_lube}
          options={ws.chain_lubes}
          busy={busy}
          onChange={(lube) => void run(() => api.setChainLube(ws.bike.id, lube))}
        />

        <section className="sq-ws-list">
          {visible.map((comp) => (
            <ComponentRow
              key={comp.id}
              comp={comp}
              chainLube={ws.bike.chain_lube}
              open={false}
              busy={busy}
              onToggle={() => openPart(comp.id)}
              onLog={(task, result, note, label) => void log(comp, task, result, note, label)}
              onSnooze={(task) => void run(() => api.updateComponent(comp.id, { snooze_task: task }))}
              onHide={() => void run(() => api.updateComponent(comp.id, { hidden: true }))}
              onUndo={(eventId) => void undo(eventId, comp.id)}
              onIntervals={(overrides) =>
                void run(() => api.updateComponent(comp.id, { interval_overrides: overrides }))
              }
              onResetIntervals={() => void run(() => api.updateComponent(comp.id, { reset_intervals: true }))}
              onRename={(label) => void run(() => api.updateComponent(comp.id, { label }))}
            />
          ))}
        </section>

        {hidden.length > 0 && (
          <section className="sq-panel">
            <h3 style={{ marginTop: 0 }}>{t("workshop.hiddenTitle")}</h3>
            {hidden.map((comp) => (
              <div key={comp.id} className="sq-ws-hidden-row">
                <span>{partName(t, comp.kind, comp.label, comp.position)}</span>
                <button
                  type="button"
                  className="btn btn-secondary"
                  disabled={busy}
                  onClick={() => void run(() => api.updateComponent(comp.id, { hidden: false }))}
                >
                  {t("workshop.show")}
                </button>
              </div>
            ))}
          </section>
        )}

        <AddCustom busy={busy} onAdd={(label, km) => void run(() => api.addComponent(ws.bike.id, { label, interval_km: km }))} />

        <label className="sq-ws-reminders">
          <input
            type="checkbox"
            checked={ws.reminders_enabled}
            disabled={busy}
            onChange={(e) => {
              const enabled = e.currentTarget.checked;
              void run(() => api.setWorkshopReminders(enabled));
            }}
          />
          <span>
            <strong>{t("workshop.reminders.title")}</strong>
            <br />
            <span className="reason">{t("workshop.reminders.hint")}</span>
          </span>
        </label>

        <p className="reason">
          {t("workshop.weeklyGold", { gold: ws.weekly_gold, cap: ws.weekly_gold_cap })} · {t("workshop.goldRule")}
        </p>
        <p className="reason">{t("workshop.honesty")}</p>
        </>
      )}
    </>
  );
}

function TaskBar({ task }: { task: WorkshopTask }) {
  const pct = Math.min(task.share, 1.3) / 1.3;
  return (
    <div className="sq-ws-bar" aria-hidden="true">
      <div
        className="sq-ws-bar-fill"
        style={{ width: `${Math.max(pct * 100, 2)}%`, background: barColor(task.state) }}
      />
      <div className="sq-ws-bar-mark" style={{ left: `${(1 / 1.3) * 100}%` }} />
    </div>
  );
}

/** Kette mit Öl oder Wachs? Fragt, solange nichts gewählt ist, und verlängert bei
 *  Wachs die Intervalle von Kette, Kassette und Kettenblättern (Server rechnet). */
function ChainLubePanel({
  value,
  options,
  busy,
  onChange,
}: {
  value: ChainLube | null;
  options: ChainLube[];
  busy: boolean;
  onChange: (lube: ChainLube) => void;
}) {
  const t = useT();
  return (
    <section className={`sq-panel sq-ws-lube${value ? "" : " ask"}`}>
      <h3 style={{ marginTop: 0 }}>⛓️ {t(value ? "workshop.lube.title" : "workshop.lube.question")}</h3>
      <div className="sq-ws-chips" role="radiogroup" aria-label={t("workshop.lube.title")}>
        {options.map((o) => (
          <button
            key={o}
            type="button"
            role="radio"
            aria-checked={value === o}
            className={`sq-ws-chip${value === o ? " on" : ""}`}
            disabled={busy}
            onClick={() => value !== o && onChange(o)}
          >
            {t(`workshop.lube.options.${o}`)}
          </button>
        ))}
      </div>
      <p className="reason" style={{ marginBottom: 0 }}>
        {t(value ? `workshop.lube.effect.${value}` : "workshop.lube.intro")}
      </p>
    </section>
  );
}

function ComponentRow({
  comp,
  chainLube,
  open,
  busy,
  onToggle,
  onLog,
  onSnooze,
  onHide,
  onUndo,
  onIntervals,
  onResetIntervals,
  onRename,
}: {
  comp: WorkshopComponent;
  chainLube: ChainLube | null;
  open: boolean;
  busy: boolean;
  onToggle: () => void;
  onLog: (task: MaintenanceTask, result: MaintenanceResult, note?: string, label?: string) => void;
  onSnooze: (task: MaintenanceTask) => void;
  onHide: () => void;
  onUndo: (eventId: number) => void;
  onIntervals: (o: Record<string, IntervalMetrics>) => void;
  onResetIntervals: () => void;
  onRename: (label: string) => void;
}) {
  const { t, lang } = useI18n();
  const worst = [...comp.tasks].sort((a, b) => b.share - a.share)[0];
  const [logTask, setLogTask] = useState<MaintenanceTask | null>(null);
  const [guideTask, setGuideTask] = useState<MaintenanceTask | null>(null);
  const [editing, setEditing] = useState(false);

  const name = partName(t, comp.kind, comp.label, comp.position);

  if (!open) {
    return (
      <button type="button" className="sq-ws-card" onClick={onToggle} aria-label={`${name}: ${t("workshop.card.open")}`}>
        <PartHero kind={comp.kind} position={comp.position} size="small" />
        <span className="sq-ws-card-body">
          <span className="sq-ws-row-title">
            {comp.safety ? "🛡️ " : ""}
            {name}
          </span>
          <BigNumbers task={worst} />
        </span>
        <span className="sq-ws-card-chevron" aria-hidden="true">
          ›
        </span>
      </button>
    );
  }

  return (
    <div className="sq-ws-row open">
      <section className="sq-ws-page-head">
        <h2>
          {comp.safety ? "🛡️ " : ""}
          {name}
        </h2>
        <PartHero kind={comp.kind} position={comp.position} />
        <BigNumbers task={worst} large />
        <p className="sq-ws-part-info">{partInfo(comp.kind, guideLang(lang))}</p>
      </section>

      {(
        <div className="sq-ws-detail">
          {comp.tasks.map((task) => (
            <div key={task.task} className="sq-ws-task">
              <div className="sq-ws-task-head">
                <strong>{taskTitle(t, comp.kind, task.task, comp.position, chainLube)}</strong>
                <span style={{ color: barColor(task.state) }}>
                  {t(`workshop.states.${task.state}`)}
                  {task.snoozed ? ` · ${t("workshop.snoozed")}` : ""}
                </span>
              </div>
              <TaskBar task={task} />
              <div className="reason">{progressText(t, task)}</div>
              {task.effective && task.km_driven > 0 && (
                <div className="reason">
                  {t("workshop.breakdown", {
                    driven: Math.round(task.km_driven),
                    gravel: Math.round(task.km_gravel),
                    rain: Math.round(task.km_rain),
                  })}
                </div>
              )}
              {task.rain_triggered && <div className="sq-ws-hint">🌧️ {t("workshop.rainTriggered")}</div>}
              {comp.safety && (task.state === "due" || task.state === "overdue") && (
                <div className="sq-ws-hint">⚠️ {t("workshop.safetyHint")}</div>
              )}

              {logTask === task.task ? (
                <LogSheet
                  busy={busy}
                  onCancel={() => setLogTask(null)}
                  onSubmit={(result, note, label) => {
                    setLogTask(null);
                    onLog(task.task, result, note, label);
                  }}
                />
              ) : (
                <div className="sq-ws-actions">
                  <button
                    type="button"
                    className="btn btn-primary sq-ws-big"
                    disabled={busy}
                    onClick={() => setLogTask(task.task)}
                  >
                    {t("workshop.log.title")}
                  </button>
                  {guideFor(comp.kind, task.task) && (
                    <button
                      type="button"
                      className="btn btn-secondary"
                      aria-expanded={guideTask === task.task}
                      onClick={() => setGuideTask(guideTask === task.task ? null : task.task)}
                    >
                      📖 {t(guideTask === task.task ? "workshop.guide.close" : "workshop.guide.open")}
                    </button>
                  )}
                  {(task.state === "due" || task.state === "overdue") && !task.snoozed && (
                    <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => onSnooze(task.task)}>
                      {t("workshop.later")}
                    </button>
                  )}
                </div>
              )}
              {guideTask === task.task && guideFor(comp.kind, task.task) && (
                <WorkshopGuideView
                  guide={guideFor(comp.kind, task.task)!}
                  chainLube={chainLube}
                  lubeChoice={comp.kind === "chain" && task.task === "lube"}
                />
              )}
            </div>
          ))}

          {comp.previous_lifetimes_km.length > 0 && (
            <p className="reason">
              {t("workshop.lifetimes", { list: comp.previous_lifetimes_km.map((k) => Math.round(k)).join(", ") })}
            </p>
          )}

          <h4 style={{ margin: "12px 0 4px" }}>{t("workshop.serviceBook")}</h4>
          {comp.events.length === 0 ? (
            <p className="reason">{t("workshop.noEvents")}</p>
          ) : (
            <ul className="sq-ws-events">
              {comp.events.map((ev) => (
                <li key={ev.id}>
                  <span>
                    {new Date(ev.done_at + "Z").toLocaleDateString()} · {taskTitle(t, comp.kind, ev.task, comp.position, chainLube)} ·{" "}
                    {t(`workshop.results.${ev.result}`)}
                    {ev.gold_granted > 0 ? ` · 🪙 ${ev.gold_granted}` : ""}
                    {ev.note ? ` · ${ev.note}` : ""}
                  </span>
                  {ev.undoable && (
                    <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => onUndo(ev.id)}>
                      {t("workshop.log.undo")}
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}

          {editing ? (
            <IntervalForm
              comp={comp}
              chainLube={chainLube}
              busy={busy}
              onCancel={() => setEditing(false)}
              onReset={() => {
                setEditing(false);
                onResetIntervals();
              }}
              onSubmit={(label, overrides) => {
                setEditing(false);
                if (label !== (comp.label ?? "")) onRename(label);
                onIntervals(overrides);
              }}
            />
          ) : (
            <div className="sq-ws-actions">
              <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => setEditing(true)}>
                {t("workshop.interval")}
              </button>
              <button type="button" className="btn btn-ghost" disabled={busy} onClick={onHide}>
                {t("workshop.absent")}
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function LogSheet({
  busy,
  onCancel,
  onSubmit,
}: {
  busy: boolean;
  onCancel: () => void;
  onSubmit: (result: MaintenanceResult, note?: string, label?: string) => void;
}) {
  const t = useT();
  const [note, setNote] = useState("");
  const [label, setLabel] = useState("");
  const [showNote, setShowNote] = useState(false);
  return (
    <div className="sq-ws-sheet">
      <div className="sq-ws-sheet-buttons">
        <button type="button" className="btn btn-primary" disabled={busy} onClick={() => onSubmit("ok", note)}>
          ✓ {t("workshop.log.ok")}
        </button>
        <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => onSubmit("worn_soon", note)}>
          ⏳ {t("workshop.log.wornSoon")}
        </button>
        <button
          type="button"
          className="btn btn-secondary"
          disabled={busy}
          onClick={() => onSubmit("replaced", note, label)}
        >
          🔁 {t("workshop.log.replaced")}
        </button>
      </div>
      {showNote ? (
        <>
          <input
            className="sq-input"
            value={note}
            maxLength={500}
            placeholder={t("workshop.log.note")}
            onChange={(e) => setNote(e.target.value)}
          />
          <input
            className="sq-input"
            value={label}
            maxLength={80}
            placeholder={t("workshop.log.newLabel")}
            onChange={(e) => setLabel(e.target.value)}
          />
        </>
      ) : (
        <button type="button" className="btn btn-ghost" onClick={() => setShowNote(true)}>
          + {t("workshop.log.note")}
        </button>
      )}
      <button type="button" className="btn btn-ghost" disabled={busy} onClick={onCancel}>
        {t("common.cancel")}
      </button>
    </div>
  );
}

function IntervalForm({
  comp,
  chainLube,
  busy,
  onCancel,
  onReset,
  onSubmit,
}: {
  comp: WorkshopComponent;
  chainLube: ChainLube | null;
  busy: boolean;
  onCancel: () => void;
  onReset: () => void;
  onSubmit: (label: string, overrides: Record<string, IntervalMetrics>) => void;
}) {
  const t = useT();

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const overrides: Record<string, IntervalMetrics> = {};
    for (const task of comp.tasks) {
      const metrics: IntervalMetrics = {};
      for (const m of ["km", "hours", "months"] as const) {
        const raw = data.get(`${task.task}.${m}`);
        const val = raw == null || raw === "" ? NaN : Number(raw);
        if (Number.isFinite(val) && val > 0) metrics[m] = val;
      }
      if (Object.keys(metrics).length > 0) overrides[task.task] = metrics;
    }
    onSubmit(String(data.get("label") ?? "").trim(), overrides);
  }

  const metricLabel = { km: t("workshop.intervalKm"), hours: t("workshop.intervalHours"), months: t("workshop.intervalMonths") };

  return (
    <form className="sq-settings sq-ws-interval" onSubmit={handleSubmit}>
      <label>
        <span className="sq-label">{t("workshop.rename")}</span>
        <input className="sq-input" name="label" defaultValue={comp.label ?? ""} maxLength={80} placeholder={partName(t, comp.kind, null, comp.position)} />
      </label>
      {comp.tasks.map((task) => (
        <fieldset key={task.task} className="sq-ws-fieldset">
          <legend>{taskTitle(t, comp.kind, task.task, comp.position, chainLube)}</legend>
          {(["km", "hours", "months"] as const)
            .filter((m) => task.catalog_interval[m] != null || task.interval[m] != null)
            .map((m) => (
              <label key={m}>
                <span className="sq-label">{metricLabel[m]}</span>
                <input
                  className="sq-input"
                  type="number"
                  min="1"
                  step="any"
                  name={`${task.task}.${m}`}
                  defaultValue={comp.interval_overrides?.[task.task]?.[m] ?? task.catalog_interval[m] ?? ""}
                />
              </label>
            ))}
        </fieldset>
      ))}
      <div className="sq-bike-actions">
        <button type="submit" className="btn btn-primary" disabled={busy}>
          {t("common.save")}
        </button>
        <button type="button" className="btn btn-secondary" disabled={busy} onClick={onReset}>
          {t("workshop.resetInterval")}
        </button>
        <button type="button" className="btn btn-ghost" disabled={busy} onClick={onCancel}>
          {t("common.cancel")}
        </button>
      </div>
    </form>
  );
}

type SetupState = "new" | "km" | "unknown" | "absent";

function SetupWizard({
  ws,
  busy,
  onSkip,
  onSave,
}: {
  ws: Workshop;
  busy: boolean;
  onSkip: () => void;
  onSave: (entries: { component_id: number; state: SetupState; km?: number }[]) => void;
}) {
  const t = useT();
  const parts = ws.components.filter((c) => !c.hidden && c.inventory_pending);
  const [choice, setChoice] = useState<Record<number, SetupState>>({});
  const [kms, setKms] = useState<Record<number, string>>({});

  function save() {
    const entries = parts
      .filter((c) => choice[c.id])
      .map((c) => ({
        component_id: c.id,
        state: choice[c.id],
        km: choice[c.id] === "km" ? Number(kms[c.id] || 0) : undefined,
      }));
    onSave(entries);
  }

  return (
    <section className="sq-panel sq-ws-setup">
      <h3 style={{ marginTop: 0 }}>{t("workshop.setup.title")}</h3>
      <p className="reason">{t("workshop.setup.intro")}</p>
      {parts.map((c) => (
        <div key={c.id} className="sq-ws-setup-row">
          <strong>{partName(t, c.kind, c.label, c.position)}</strong>
          <div className="sq-ws-chips">
            {(["new", "km", "unknown", "absent"] as const).map((s) => (
              <button
                key={s}
                type="button"
                className={`sq-ws-chip${choice[c.id] === s ? " on" : ""}`}
                onClick={() => setChoice({ ...choice, [c.id]: s })}
              >
                {t(`workshop.setup.${s}`)}
              </button>
            ))}
          </div>
          {choice[c.id] === "km" && (
            <input
              className="sq-input"
              type="number"
              min="0"
              inputMode="numeric"
              value={kms[c.id] ?? ""}
              placeholder="1200"
              onChange={(e) => setKms({ ...kms, [c.id]: e.target.value })}
            />
          )}
        </div>
      ))}
      <div className="sq-bike-actions">
        <button type="button" className="btn btn-primary" disabled={busy} onClick={save}>
          {t("workshop.setup.save")}
        </button>
        <button type="button" className="btn btn-ghost" onClick={onSkip}>
          {t("workshop.setup.skip")}
        </button>
      </div>
    </section>
  );
}

function AddCustom({ busy, onAdd }: { busy: boolean; onAdd: (label: string, km?: number) => void }) {
  const t = useT();
  const [open, setOpen] = useState(false);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const km = Number(data.get("km"));
    onAdd(String(data.get("label")).trim(), Number.isFinite(km) && km > 0 ? km : undefined);
    setOpen(false);
  }

  if (!open) {
    return (
      <button type="button" className="btn btn-secondary" style={{ alignSelf: "flex-start" }} onClick={() => setOpen(true)}>
        + {t("workshop.addCustom")}
      </button>
    );
  }
  return (
    <form className="sq-settings sq-panel" onSubmit={handleSubmit}>
      <label>
        <span className="sq-label">{t("workshop.customName")}</span>
        <input className="sq-input" name="label" required maxLength={80} />
      </label>
      <label>
        <span className="sq-label">{t("workshop.customKm")}</span>
        <input className="sq-input" name="km" type="number" min="1" defaultValue={1000} />
      </label>
      <div className="sq-bike-actions">
        <button type="submit" className="btn btn-primary" disabled={busy}>
          {t("workshop.add")}
        </button>
        <button type="button" className="btn btn-ghost" onClick={() => setOpen(false)}>
          {t("common.cancel")}
        </button>
      </div>
    </form>
  );
}

function FeedbackToast({
  feedback,
  busy,
  onUndo,
  onCustomize,
}: {
  feedback: Feedback;
  busy: boolean;
  onUndo: () => void;
  onCustomize: (group: string) => void;
}) {
  const t = useT();
  return (
    <div className="sq-ws-toast" role="status">
            <div>
              {feedback.result.gold > 0 ? (
                <strong className="sq-ws-gold">🪙 {t("workshop.log.gold", { gold: feedback.result.gold })}</strong>
              ) : feedback.result.was_due && feedback.result.gold_before_cap > 0 ? (
                <span>{t("workshop.log.capped")}</span>
              ) : (
                <span>{t("workshop.log.noGold")}</span>
              )}
              {feedback.result.replaced_km != null && (
                <div className="reason">{t("workshop.log.replacedKm", { km: feedback.result.replaced_km })}</div>
              )}
              {feedback.customize && (
                <button type="button" className="sq-ws-customize" onClick={() => onCustomize(feedback.customize!)}>
                  🎨 {t("workshop.log.customize")}
                </button>
              )}
            </div>
            <button
              type="button"
              className="btn btn-secondary"
              disabled={busy}
              onClick={onUndo}
            >
              {t("workshop.log.undo")}
            </button>
          </div>
  );
}

/** Große Zahlen „Genutzt | Übrig“ (Liste und Teil-Seite). */
function BigNumbers({ task, large = false }: { task: WorkshopTask; large?: boolean }) {
  const { t, lang } = useI18n();
  const u = usedRemaining(task);
  return (
    <span className={`sq-ws-big-numbers${large ? " large" : ""}`}>
      <span>
        <b>
          {u.value.toLocaleString(localeTag(lang))}
          <small>{t(`workshop.card.unit_${u.unit}`)}</small>
        </b>
        <em>{t("workshop.card.used")}</em>
      </span>
      <span className="sep" aria-hidden="true" />
      <span>
        <b style={{ color: task.state === "ok" ? undefined : barColor(task.state) }}>
          {u.remaining}
          <small>%</small>
        </b>
        <em>
          {t("workshop.card.remaining")}
          {task.state !== "ok" ? ` · ${t(`workshop.states.${task.state}`)}` : ""}
        </em>
      </span>
    </span>
  );
}
