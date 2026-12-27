// Tagesquest aufs Radgerät (core/workout): FIT-Workout für Radcomputer (Garmin,
// Wahoo, Karoo, Bryton …) und ZWO für Indoor-Apps (Zwift & Co.). Der Server baut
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
import type { WorkoutExportInfo, WorkoutTarget } from "../types";

export default function WorkoutExport({ info, title }: { info: WorkoutExportInfo; title: string }) {
  const { t, lang } = useI18n();
  const [target, setTarget] = useState<WorkoutTarget>(info.default_target);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const chosen = info.targets.includes(target) ? target : info.default_target;

  async function download(format: "fit" | "zwo") {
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
      <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => void download("fit")}>
        ⬇ {t("quests.workout.fit")}
      </button>
      <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => void download("zwo")}>
        ⬇ {t("quests.workout.zwo")}
      </button>
      <div className="sq-quest-swap-hint">
        {t(`quests.workout.hint.${chosen}`)} {t("quests.workout.howto")}
      </div>
      {err && <p className="error">{err}</p>}
    </div>
  );
}
