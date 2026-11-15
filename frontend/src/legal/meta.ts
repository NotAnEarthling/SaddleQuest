// Stammdaten der Rechtstexte — EINE Stelle für Name, Anschrift, Kontakt und die
// Fassung. Wird von Impressum, Datenschutzerklärung, Nutzungsbedingungen, dem
// Zustimmungs-Fenster und den „Melden"-Links benutzt.
//
// TERMS_VERSION muss zu src/saddlequest/legal.py passen. Bei einer WESENTLICHEN
// Änderung von Nutzungsbedingungen/Datenschutzerklärung beide hochzählen —
// dann stimmen alle Nutzer einmal neu zu (User.consent_required).

export const TERMS_VERSION = "2026-11-16";
//: Lesbares Datum der Fassung („Stand: …").
export const TERMS_DATE_DE = "16. November 2026";

export const PROVIDER = {
  name: "Nils Aditya Engel",
  street: "Kiefernring 3",
  city: "14478 Potsdam",
  country: "Deutschland",
  email: "contact@saddlequest.de",
  site: "saddlequest.de",
} as const;

/** mailto-Link für eine Inhalts-Meldung (DSA Art. 16) mit vorbefülltem Text. */
export function reportMailto(subject: string, body: string): string {
  return `mailto:${PROVIDER.email}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
}
