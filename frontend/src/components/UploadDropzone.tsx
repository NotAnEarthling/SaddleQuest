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
  const inputRef = useRef<HTMLInputElement>(null);
  const [queue, setQueue] = useState<File[]>([]);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [useOsm, setUseOsm] = useState(true);
  const [results, setResults] = useState<UploadResult[]>([]);

  function accept(files: FileList | null) {
    if (!files) return;
    const picked = Array.from(files).filter((file) =>
      ACCEPTED.some((ext) => file.name.toLowerCase().endsWith(ext)),
    );
    const rejected = files.length - picked.length;
    setResults(
      rejected > 0
        ? [{ file: `${rejected} Datei(en)`, error: "Nur GPX, FIT oder TCX." }]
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
    const done: UploadResult[] = [];
    const rides: Ride[] = [];
    for (const file of queue) {
      try {
        rides.push(await api.uploadRide(file, useOsm));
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
        style={{
          border: `2px dashed ${over ? "var(--color-accent)" : "var(--color-neutral-300)"}`,
          background: over ? "var(--color-accent-100)" : "var(--color-neutral-100)",
          borderRadius: 20,
          padding: "28px 24px",
          textAlign: "center",
          cursor: "pointer",
        }}
      >
        <div style={{ fontSize: 28 }} aria-hidden>
          📥
        </div>
        <div style={{ fontFamily: "var(--font-heading)", fontSize: 18, marginTop: 6 }}>
          Fahrten hierher ziehen
        </div>
        <div style={{ fontSize: 14, color: "var(--color-neutral-600)", marginTop: 4 }}>
          {hint ?? "GPX, FIT oder TCX — auch mehrere auf einmal."}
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
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          {queue.map((file) => (
            <div
              key={`${file.name}:${file.size}`}
              style={{
                display: "flex",
                alignItems: "center",
                gap: 10,
                background: "var(--color-neutral-100)",
                borderRadius: 14,
                padding: "10px 14px",
                fontSize: 14,
              }}
            >
              <span style={{ flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis" }}>
                {file.name}
              </span>
              <span style={{ color: "var(--color-neutral-600)" }}>
                {(file.size / 1024).toFixed(0)} KB
              </span>
              <button
                type="button"
                className="btn btn-ghost"
                disabled={busy}
                onClick={() => setQueue((current) => current.filter((f) => f !== file))}
                aria-label={`${file.name} aus der Warteschlange nehmen`}
              >
                ✕
              </button>
            </div>
          ))}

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
            Untergrund über OpenStreetMap erkennen (braucht Internet)
          </label>

          <button
            type="button"
            className="btn btn-primary btn-block"
            onClick={() => void handleImport()}
            disabled={busy}
          >
            {busy
              ? "Importiere…"
              : `${queue.length} ${queue.length === 1 ? "Fahrt" : "Fahrten"} importieren`}
          </button>
        </div>
      )}

      {results.length > 0 && (
        <ul style={{ margin: 0, paddingLeft: 18, fontSize: 14 }}>
          {results.map((result) => (
            <li key={result.file} className={result.error ? "error" : undefined}>
              {result.file}
              {result.error ? ` — ${result.error}` : " — verbucht"}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
