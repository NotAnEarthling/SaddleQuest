// Rendert einen QR-Code als Bild — komplett lokal, ohne Fremd-Dienst.
//
// Bewusst clientseitig (§3, Privacy): Ein externer QR-Dienst (api.qrserver.com &
// Co.) bekäme den Freundes-Code zu sehen. Die `qrcode`-Bibliothek erzeugt das
// Bild im Browser; nichts verlässt das Gerät.

import { useEffect, useState } from "react";
import QRCode from "qrcode";

export default function QrCode({ value, size = 176 }: { value: string; size?: number }) {
  const [dataUrl, setDataUrl] = useState<string>("");

  useEffect(() => {
    let cancelled = false;
    QRCode.toDataURL(value, { width: size, margin: 1, errorCorrectionLevel: "M" })
      .then((url) => {
        if (!cancelled) setDataUrl(url);
      })
      .catch(() => {
        if (!cancelled) setDataUrl("");
      });
    return () => {
      cancelled = true;
    };
  }, [value, size]);

  if (!dataUrl) return null;
  return <img src={dataUrl} width={size} height={size} alt="" className="sq-qr" />;
}
