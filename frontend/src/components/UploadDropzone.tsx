// Fahrten-Import: Drag-&-Drop plus Dateiauswahl, mehrere Dateien auf einmal.
//
// Die Warteschlange ist bewusst zweistufig — erst sammeln, dann auf Knopfdruck
// importieren. Ein Upload ist nicht folgenlos: Er veraendert Form, Mana und
// Level. Wer versehentlich die falsche Datei ins Fenster zieht, soll sie wieder
// herausnehmen koennen, bevor etwas verbucht wird.
//
// Hochgeladen wird NACHEINANDER, nicht parallel: Das Parsen samt OSM-Abgleich
// ist die teuerste Operation im Backend, und produktiv laeuft das auf einem
// Raspberry Pi 3 B+ mit 1 GB RAM (CLAUDE.md „Deployment").

import { useRef, useState, type DragEvent } from "react";
import * as api from "../api";
import { useCurrentUser } from "../hooks/useAuth";
import { useT } from "../i18n";
import type { Ride } from "../types";

const ACCEPTED = [".gpx", ".fit", ".tcx"];

interface UploadResult {
  file: string;
  error: string | null;
}

export default function UploadDropzone({
  onUploaded,
  hint,
}: {
  // Wird nach dem Import gerufen — die Seite laedt danach ihre Daten neu.
  onUploaded: (rides: Ride[]) => void | Promise<void>;
  hint?: string;
}) {
  const t = useT();
  const user = useCurrentUser();
  const inputRef = useRef<HTMLInputElement>(null);
  const [queue, setQueue] = useState<File[]>([]);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [useOsm, setUseOsm] = useState(true);
  // Heimtrainer (Zwift & Co.): zählt fürs Training, deckt nichts auf der Karte auf.
  const [indoor, setIndoor] = useState(false);
  const [results, setResults] = useState<UploadResult[]>([]);
  // Belohnungs-Karte der zuletzt importierten Fahrt (§8/§9): XP + Mana-Verbrauch.
  const [reward, setReward] = useState<api.RideReward | null>(null);

  // Der Stall (§13): welches Rad wurde gefahren? Vorbelegt aufs Standard-Rad. Die
  // Wahl gilt für den ganzen Import-Stapel. Nur ein Rad → keine Auswahl nötig.
  const activeBikes = (user.bikes ?? []).filter((b) => !b.archived);
  const defaultBikeId = (activeBikes.find((b) => b.is_default) ?? activeBikes[0])?.id ?? null;
  const [bikeId, setBikeId] = useState<number | null>(defaultBikeId);

  function accept(files: FileList | null) {
    if (!files) return;
    const picked = Array.from(files).filter((file) =>
      ACCEPTED.some((ext) => file.name.toLowerCase().endsWith(ext)),
    );
    const rejected = files.length - picked.length;
    setResults(
      rejected > 0
        ? [{ file: t("upload.rejected", { count: rejected }), error: t("upload.onlyFormats") }]
        : [],
    );
    // Dubletten in der Warteschlange abfangen (zweimal dieselbe Datei gezogen).
    setQueue((current) => {
      const known = new Set(current.map((f) => `${f.name}:${f.size}`));
      return [...current, ...picked.filter((f) => !known.has(`${f.name}:${f.size}`))];
    });
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setOver(false);
    accept(event.dataTransfer.files);
  }

  async function handleImport() {
    setBusy(true);
    setReward(null);
    const done: UploadResult[] = [];
    const rides: Ride[] = [];
    for (const file of queue) {
      try {
        rides.push(await api.uploadRide(file, useOsm && !indoor, bikeId, indoor));
        done.push({ file: file.name, error: null });
      } catch (err) {
        done.push({ file: file.name, error: err instanceof Error ? err.message : String(err) });
      }
    }
    setResults(done);
    // Nur das, was durchging, verlaesst die Warteschlange — Fehlgeschlagenes
    // bleibt stehen, damit der Nutzer es erneut versuchen kann.
    const failed = new Set(done.filter((r) => r.error).map((r) => r.file));
    setQueue((current) => current.filter((f) => failed.has(f.name)));
    setBusy(false);
    // Belohnungs-Karte der zuletzt erfolgreich importierten Fahrt holen (Kür —
    // scheitert das, bleibt die Karte einfach aus).
    if (rides.length > 0) {
      try {
        setReward(await api.getRideReward(rides[rides.length - 1].id));
      } catch {
        setReward(null);
      }
    }
    await onUploaded(rides);
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div
        onDragOver={(event) => {
          event.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={handleDrop}
        onClick={() => inputRef.current?.click()}
        role="button"
        tabIndex={0}
        onKeyDown={(event) => {
          if (event.key === "Enter" || event.key === " ") inputRef.current?.click();
        }}
        className={`sq-drop${over ? " over" : ""}`}
      >
        <div style={{ fontSize: 34 }} aria-hidden>
          ⬆️
        </div>
        <div style={{ fontFamily: "var(--font-heading)", fontSize: 20, marginTop: 8 }}>
          {t("upload.dragHere")}
        </div>
        <div style={{ color: "var(--color-neutral-700)", fontSize: 14, marginTop: 4 }}>
          {hint ?? t("upload.clickToChoose")}
        </div>
        <div style={{ display: "flex", gap: 8, justifyContent: "center", marginTop: 16 }}>
          <span className="sq-fmt">.GPX</span>
          <span className="sq-fmt">.FIT</span>
          <span className="sq-fmt">.TCX</span>
        </div>
        <input
          ref={inputRef}
          type="file"
          multiple
          accept={ACCEPTED.join(",")}
          style={{ display: "none" }}
          onChange={(event) => {
            accept(event.target.files);
            event.target.value = "";
          }}
        />
      </div>

      {queue.length > 0 && (
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <div style={{ fontWeight: 700, fontSize: 15 }}>{t("upload.readyToImport")}</div>
          {queue.map((file) => (
            <div key={`${file.name}:${file.size}`} className="sq-queue-row">
              <span style={{ fontSize: 18 }} aria-hidden>
                📄
              </span>
              <span
                style={{
                  flex: 1,
                  minWidth: 0,
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                  fontSize: 14,
                  fontWeight: 600,
                }}
              >
                {file.name}
              </span>
              <span style={{ fontSize: 13, color: "var(--color-accent-2-700)" }}>
                {(file.size / 1024).toFixed(0)} KB
              </span>
              <button
                type="button"
                className="btn btn-ghost"
                disabled={busy}
                onClick={() => setQueue((current) => current.filter((f) => f !== file))}
                aria-label={t("upload.removeFromQueue", { name: file.name })}
              >
                ✕
              </button>
            </div>
          ))}

          {activeBikes.length > 1 && (
            <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 14 }}>
              <span style={{ color: "var(--color-neutral-700)" }}>{t("upload.bikeLabel")}</span>
              <select
                className="sq-input"
                value={bikeId ?? ""}
                onChange={(event) => setBikeId(Number(event.target.value))}
              >
                {activeBikes.map((bike) => (
                  <option key={bike.id} value={bike.id}>
                    {bike.is_ebike ? "🔋 " : "🚲 "}
                    {bike.name}
                  </option>
                ))}
              </select>
            </label>
          )}

          <label
            style={{
              display: "flex",
              alignItems: "flex-start",
              gap: 8,
              fontSize: 14,
              color: "var(--color-neutral-700)",
            }}
          >
            <input
              type="checkbox"
              checked={indoor}
              onChange={(event) => setIndoor(event.target.checked)}
              style={{ width: "auto", marginTop: 3 }}
            />
            <span>
              {t("upload.indoorLabel")}
              <br />
              <span style={{ fontSize: 12, color: "var(--color-neutral-500)" }}>
                {t("upload.indoorHint")}
              </span>
            </span>
          </label>

          {!indoor && (
            <label
              style={{
                display: "flex",
                alignItems: "center",
                gap: 8,
                fontSize: 14,
                color: "var(--color-neutral-700)",
              }}
            >
              <input
                type="checkbox"
                checked={useOsm}
                onChange={(event) => setUseOsm(event.target.checked)}
                style={{ width: "auto" }}
              />
              {t("upload.osmLabel")}
            </label>
          )}

          <button
            type="button"
            className="btn btn-primary btn-block"
            onClick={() => void handleImport()}
            disabled={busy}
          >
            {busy
              ? t("upload.importing")
              : t("upload.importBtn", {
                  count: queue.length,
                  rides: t(queue.length === 1 ? "common.rides.one" : "common.rides.other"),
                })}
          </button>
        </div>
      )}

      {results.length > 0 && (
        <ul style={{ margin: 0, paddingLeft: 18, fontSize: 14 }}>
          {results.map((result) => (
            <li key={result.file} className={result.error ? "error" : undefined}>
              {result.file}
              {result.error ? ` — ${result.error}` : ` — ${t("upload.booked")}`}
            </li>
          ))}
        </ul>
      )}

      {reward && (
        <div className="sq-reward-card">
          {reward.leveled_up && (
            <div className="sq-reward-levelup">🎉 {t("reward.levelUp", { level: reward.level })}</div>
          )}
          <div className="sq-reward-title">{t("reward.title")}</div>
          <div className="sq-reward-stats">
            <span className="sq-reward-xp">
              +{Math.round(reward.xp_earned)} XP
              {reward.xp_capped ? ` · ${t("reward.capped")}` : ""}
            </span>
            <span className="sq-reward-mana">
              ✦ Mana {Math.round(reward.mana_before * 100)}% → {Math.round(reward.mana_after * 100)}%
              {reward.mana_after < reward.mana_before - 0.001 ? " ▾" : ""}
            </span>
            {reward.effort_score != null && (
              <span className="sq-reward-effort">
                ⚡ {t("reward.effort")}: {Math.round(reward.effort_score)}
              </span>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
