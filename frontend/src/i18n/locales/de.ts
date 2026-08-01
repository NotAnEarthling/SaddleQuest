// Deutsch — die Ausgangssprache. Andere Sprachen spiegeln diese Struktur.
// Interpolation mit {{name}}. Neue Strings hier UND in allen locales/-Dateien.

export const de = {
  nav: {
    dashboard: "Spiegel",
    quests: "Quests",
    campaign: "Kampagne",
    explore: "Entdecken",
    badges: "Abzeichen",
    analysis: "Analyse",
    record: "Aufzeichnen",
    rides: "Fahrten",
    profile: "Profil",
    settings: "Einstellungen",
    onboarding: "Aufnahmeprüfung",
    logout: "Abmelden",
    imprint: "Impressum & Datenschutz",
    menu: "Menü",
    lockedHint: "Nach der Prüfung schaltet sich dein ganzer Sattelhof frei.",
  },
  common: {
    save: "Speichern",
    saving: "Speichere…",
  },
  language: {
    title: "Sprache",
    hint: "Wähle die Sprache der App. Deine Wahl bleibt über den Neustart erhalten.",
  },
  settings: {
    title: "Einstellungen",
    subtitle:
      "Was du hier änderst, wirkt sich nur nach vorne aus — schon verbuchte Fahrten bleiben, wie sie berechnet wurden.",
    appearance: {
      title: "🎨 Darstellung",
      reason:
        "Hell oder dunkel — die Wahl gilt für die ganze App und bleibt über den Neustart erhalten.",
    },
  },
} as const;
