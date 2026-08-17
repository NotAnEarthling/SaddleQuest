import { useEffect, useState } from "react";

// Prüft, ob ein Bild wirklich ladbar ist (für die Full-Body-Referenz). Beliebige
// Größe — anders als der v2-Layer-Probe kein 1024²/Alpha-Zwang; die Referenz ist
// die äußere Präsentation, kein Composite-Layer.
export function useImageAvailable(url: string): boolean {
  const [available, setAvailable] = useState(false);
  useEffect(() => {
    let cancelled = false;
    setAvailable(false);
    const img = new Image();
    img.onload = () => {
      if (!cancelled) setAvailable(true);
    };
    img.onerror = () => {
      if (!cancelled) setAvailable(false);
    };
    img.src = `${url}?sq-probe=1`;
    return () => {
      cancelled = true;
    };
  }, [url]);
  return available;
}
