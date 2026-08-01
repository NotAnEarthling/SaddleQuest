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
    weekdayShort: {
      mon: "Mo",
      tue: "Di",
      wed: "Mi",
      thu: "Do",
      fri: "Fr",
      sat: "Sa",
      sun: "So",
    },
  },
  language: {
    title: "Sprache",
    hint: "Wähle die Sprache der App. Deine Wahl bleibt über den Neustart erhalten.",
  },
  settings: {
    title: "Einstellungen",
    subtitle:
      "Was du hier änderst, wirkt sich nur nach vorne aus — schon verbuchte Fahrten bleiben, wie sie berechnet wurden.",
    saved: "Gespeichert.",
    savedForNextRide: "Gespeichert. Gilt ab deiner nächsten Fahrt.",
    equipment: {
      title: "Ausrüstung",
      reason:
        "Gewicht und Radtyp stecken im Watt-Modell. Sie sind der größte Hebel für die Genauigkeit — und wirken erst ab der nächsten Fahrt, nie rückwirkend.",
      weight: "Dein Gewicht (kg)",
      bikeWeight: "Radgewicht (kg)",
      bikeType: "Radtyp",
      road: "Rennrad",
      gravel: "Gravel",
      mtb: "MTB",
      submit: "Ausrüstung speichern",
    },
    availability: {
      title: "Verfügbarkeit",
      reason:
        "An welchen Wochentagen kannst du fahren? Der „bester Fahrtag“-Vorschlag in den Quests berücksichtigt dann nur deine freien Tage.",
      submit: "Verfügbarkeit speichern",
    },
    calendar: {
      title: "Kalender",
      reason:
        "Verbinde einen Kalender über seine private ICS-Adresse — Tage mit Terminen fallen dann aus dem „bester Fahrtag“-Vorschlag. Nur-Lese-Zugriff, kein Schreiben. Die Adresse findest du in deinem Kalender unter „Freigeben/Exportieren → geheime Adresse im iCal-Format“ (Google) bzw. „Öffentlicher Kalender → webcal-Link“ (Apple/Nextcloud).",
      connected: "Ein Kalender ist verbunden.",
      disconnect: "Kalender trennen",
      disconnecting: "Trenne…",
      label: "ICS-Adresse (privat/geheim)",
      connect: "Kalender verbinden",
      checking: "Prüfe…",
      connectedMsg: "Kalender verbunden.",
      disconnectedMsg: "Kalender getrennt.",
    },
    grading: {
      title: "Einstufung",
      reason:
        "Geschlecht und Geburtsjahr zählen ausschließlich für die faire Einstufung (Age-Grading), nie fürs Watt-Modell. Eine Änderung stuft dich sofort neu ein.",
      sex: "Geschlecht",
      male: "männlich",
      female: "weiblich",
      birthYear: "Geburtsjahr",
      submit: "Einstufung speichern",
      saved: "Gespeichert. Deine Einstufung ist neu berechnet.",
    },
    account: {
      title: "Konto",
      username: "Benutzername",
      email: "E-Mail",
      changeEmail: "E-Mail ändern",
      emailChanged: "E-Mail geändert.",
      currentPassword: "Aktuelles Passwort",
      newPassword: "Neues Passwort (mind. 8 Zeichen)",
      changePassword: "Passwort ändern",
      passwordChanged: "Passwort geändert.",
      changing: "Ändere…",
    },
    appearance: {
      title: "🎨 Darstellung",
      reason:
        "Hell oder dunkel — die Wahl gilt für die ganze App und bleibt über den Neustart erhalten.",
    },
    danger: {
      title: "Konto löschen",
      reason:
        "Löscht Konto, alle Fahrten und Tracks unwiderruflich. Das lässt sich nicht rückgängig machen.",
      submit: "Konto endgültig löschen",
      confirm:
        "Konto und ALLE Fahrten unwiderruflich löschen? Das lässt sich nicht rückgängig machen.",
    },
  },
} as const;
