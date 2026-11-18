import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./styles.css";

// Nach einem Deploy gibt es die alten, gehashten Chunks nicht mehr. Ein Tab,
// der noch die alte Seite offen hat, scheitert dann beim Nachladen einer Seite
// (App.tsx lädt Seiten per React.lazy). Vite meldet das als vite:preloadError —
// dann einmal neu laden, um die neue index.html samt neuer Chunks zu holen.
// Der Zeitstempel verhindert eine Endlosschleife, falls ein Chunk wirklich fehlt.
window.addEventListener("vite:preloadError", (event) => {
  const KEY = "sq-chunk-reload";
  let last = 0;
  try {
    last = Number(sessionStorage.getItem(KEY) ?? 0);
  } catch {
    /* Speicher gesperrt: dann eben ohne Schutz, Fehler bleibt sichtbar */
  }
  if (Date.now() - last < 10_000) return;
  try {
    sessionStorage.setItem(KEY, String(Date.now()));
  } catch {
    return;
  }
  event.preventDefault();
  window.location.reload();
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
