// Bild-Export ohne externe Library (CSP-sicher): Eine selbst gebaute SVG-Karte
// wird über ein same-origin Blob in ein <img> geladen und auf ein <canvas>
// gezeichnet — der Canvas bleibt „untainted", also lässt sich toBlob() nutzen.
// Danach teilt die Web-Share-API (iOS Safari kann Bilddateien teilen → das
// Teilen-Sheet führt zu Instagram & Co.); wo sie fehlt, fällt es auf Download.

const XML_ESCAPES: Record<string, string> = {
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&apos;",
};

/** Text für den Einbau in SVG/XML sicher machen. */
export function xmlEscape(text: string): string {
  return text.replace(/[&<>"']/g, (c) => XML_ESCAPES[c]);
}

/** SVG-Quelltext → PNG-Blob in (w×h) Pixeln. */
export function svgToPng(svg: string, width: number, height: number): Promise<Blob> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml" }));
    const img = new Image();
    img.onload = () => {
      try {
        const canvas = document.createElement("canvas");
        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext("2d");
        if (!ctx) throw new Error("no 2d context");
        ctx.drawImage(img, 0, 0, width, height);
        URL.revokeObjectURL(url);
        canvas.toBlob(
          (blob) => (blob ? resolve(blob) : reject(new Error("toBlob failed"))),
          "image/png",
        );
      } catch (err) {
        URL.revokeObjectURL(url);
        reject(err);
      }
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("svg load failed"));
    };
    img.src = url;
  });
}

/** Bild teilen (Web-Share-API mit Datei) oder als Download anbieten.
 *  Gibt zurück, ob das native Teilen-Sheet genutzt wurde. */
export async function shareOrDownload(
  blob: Blob,
  filename: string,
  shareTitle: string,
): Promise<boolean> {
  const file = new File([blob], filename, { type: "image/png" });
  const nav = navigator as Navigator & {
    canShare?: (data: { files: File[] }) => boolean;
  };
  if (nav.canShare?.({ files: [file] })) {
    try {
      await navigator.share({ files: [file], title: shareTitle });
      return true;
    } catch {
      // Nutzer hat abgebrochen o. Ä. — kein Fallback-Download aufdrängen.
      return false;
    }
  }
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
  return false;
}
