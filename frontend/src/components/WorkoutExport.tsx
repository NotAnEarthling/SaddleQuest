// Tagesquest aufs Radgerät (core/workout): FIT-Workout für Radcomputer (Garmin,
// Wahoo, Karoo …), ZWO/MRC/ERG für Indoor-Apps (Zwift, TrainerRoad, Rouvy …). Der Server baut
// die Datei; hier nur Auswahl des Zielbereichs und der Download.
//
// Android-App (Capacitor): Der Link öffnet im System-Browser (der WebView speichert
// keine Downloads), der dann „Öffnen mit …" anbietet — genau wie beim GPX-Export.
// Die iOS-App ist eine eigene WKWebView-Hülle (kein Capacitor) und nimmt den Web-Pfad:
// ios/Sources/SaddleQuest/WebView.swift lädt die Datei und öffnet das Teilen-Menü.
import { useState } from "react";
import * as api from "../api";
import { useI18n } from "../i18n";
import { isNative } from "../lib/geo";
import type { WorkoutExportInfo, WorkoutFormat, WorkoutTarget } from "../types";

export default function WorkoutExport({ info, title }: { info: WorkoutExportInfo; title: string }) {
  const { t, lang } = useI18n();
  const [target, setTarget] = useState<WorkoutTarget>(info.default_target);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const chosen = info.targets.includes(target) ? target : info.default_target;

  const formats: WorkoutFormat[] = info.formats ?? ["fit", "zwo"];
  const [icuConnected, setIcuConnected] = useState(Boolean(info.intervals_connected));
  const [icuOpen, setIcuOpen] = useState(false);
  const [icuKey, setIcuKey] = useState("");
  const [icuMsg, setIcuMsg] = useState<string | null>(null);

  async function icu(action: () => Promise<void>) {
    setBusy(true);
    setErr(null);
    setIcuMsg(null);
    try {
      await action();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function download(format: WorkoutFormat) {
    setBusy(true);
    setErr(null);
    try {
      const native = isNative();
      const { token, filename } = await api.exportWorkout(format, chosen, title, lang);
      const url = api.workoutDownloadUrl(token, native);
      if (native) {
        window.open(url, "_system");
      } else {
        const a = document.createElement("a");
        a.href = url;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        a.remove();
      }
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="sq-quest-swap sq-workout-export">
      <span className="sq-quest-swap-label">
        {t("quests.workout.label", { minutes: info.total_min })}
      </span>
      {info.targets.length > 1 && (
        <span className="sq-workout-targets" role="group" aria-label={t("quests.workout.targetLabel")}>
          {info.targets.map((k) => (
            <button
              key={k}
              type="button"
              className={`btn ${chosen === k ? "btn-primary" : "btn-secondary"}`}
              aria-pressed={chosen === k}
              disabled={busy}
              onClick={() => setTarget(k)}
            >
              {t(`quests.workout.target.${k}`)}
            </button>
          ))}
        </span>
      )}
      {formats.map((f) => (
        <button
          key={f}
          type="button"
          className={`btn ${f === "fit" ? "btn-secondary" : "btn-ghost"}`}
          disabled={busy}
          onClick={() => void download(f)}
        >
          ⬇ {t(`quests.workout.${f}`)}
        </button>
      ))}
      {icuConnected ? (
        <>
          <button
            type="button"
            className="btn btn-secondary"
            disabled={busy}
            onClick={() =>
              void icu(async () => {
                await api.pushWorkoutToIntervals(chosen, title, lang);
                setIcuMsg(t("quests.workout.icu.sent"));
              })
            }
          >
            📅 {t("quests.workout.icu.send")}
          </button>
          <button
            type="button"
            className="btn btn-ghost"
            disabled={busy}
            onClick={() =>
              void icu(async () => {
                await api.disconnectIntervals();
                setIcuConnected(false);
              })
            }
          >
            {t("quests.workout.icu.disconnect")}
          </button>
        </>
      ) : (
        <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => setIcuOpen((o) => !o)}>
          📅 {t("quests.workout.icu.connect")}
        </button>
      )}
      {!icuConnected && icuOpen && (
        <form
          className="sq-workout-icu"
          onSubmit={(e) => {
            e.preventDefault();
            void icu(async () => {
              const res = await api.connectIntervals(icuKey);
              setIcuConnected(res.connected);
              setIcuKey("");
              setIcuOpen(false);
              setIcuMsg(t("quests.workout.icu.connected", { name: res.athlete ?? "" }));
            });
          }}
        >
          <input
            type="password"
            autoComplete="off"
            placeholder={t("quests.workout.icu.keyPlaceholder")}
            value={icuKey}
            onChange={(e) => setIcuKey(e.target.value)}
          />
          <button type="submit" className="btn btn-primary" disabled={busy || icuKey.trim().length < 8}>
            {t("quests.workout.icu.save")}
          </button>
          <div className="sq-quest-swap-hint">
            {t("quests.workout.icu.keyHint")}{" "}
            <a href="https://intervals.icu/settings" target="_blank" rel="noopener noreferrer">
              intervals.icu/settings
            </a>
          </div>
        </form>
      )}
      {icuMsg && <div className="sq-quest-swap-hint">✓ {icuMsg}</div>}
      <div className="sq-quest-swap-hint">
        {t(`quests.workout.hint.${chosen}`)} {t("quests.workout.howto")}
      </div>
      {err && <p className="error">{err}</p>}
    </div>
  );
}
