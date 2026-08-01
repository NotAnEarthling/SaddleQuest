// English. Mirrors the structure of de.ts.

export const en = {
  nav: {
    dashboard: "Mirror",
    quests: "Quests",
    campaign: "Campaign",
    explore: "Explore",
    badges: "Badges",
    analysis: "Analysis",
    record: "Record",
    rides: "Rides",
    profile: "Profile",
    settings: "Settings",
    onboarding: "Assessment",
    logout: "Log out",
    imprint: "Imprint & Privacy",
    menu: "Menu",
    lockedHint: "Once the assessment is done, your whole stable unlocks.",
  },
  common: {
    save: "Save",
    saving: "Saving…",
    weekdayShort: {
      mon: "Mon",
      tue: "Tue",
      wed: "Wed",
      thu: "Thu",
      fri: "Fri",
      sat: "Sat",
      sun: "Sun",
    },
  },
  language: {
    title: "Language",
    hint: "Choose the app's language. Your choice is remembered across restarts.",
  },
  settings: {
    title: "Settings",
    subtitle:
      "Changes here only affect what's ahead — rides you've already logged stay exactly as they were calculated.",
    saved: "Saved.",
    savedForNextRide: "Saved. Applies from your next ride.",
    equipment: {
      title: "Equipment",
      reason:
        "Weight and bike type feed the power model. They're the biggest lever for accuracy — and apply from your next ride on, never retroactively.",
      weight: "Your weight (kg)",
      bikeWeight: "Bike weight (kg)",
      bikeType: "Bike type",
      road: "Road",
      gravel: "Gravel",
      mtb: "MTB",
      submit: "Save equipment",
    },
    availability: {
      title: "Availability",
      reason:
        "Which weekdays can you ride? The “best ride day” suggestion in Quests then only considers your free days.",
      submit: "Save availability",
    },
    calendar: {
      title: "Calendar",
      reason:
        "Connect a calendar via its private ICS address — days with appointments drop out of the “best ride day” suggestion. Read-only, no writing. You'll find the address in your calendar under “Share/Export → secret address in iCal format” (Google) or “Public calendar → webcal link” (Apple/Nextcloud).",
      connected: "A calendar is connected.",
      disconnect: "Disconnect calendar",
      disconnecting: "Disconnecting…",
      label: "ICS address (private/secret)",
      connect: "Connect calendar",
      checking: "Checking…",
      connectedMsg: "Calendar connected.",
      disconnectedMsg: "Calendar disconnected.",
    },
    grading: {
      title: "Classification",
      reason:
        "Sex and birth year count only for fair classification (age grading), never for the power model. A change re-grades you immediately.",
      sex: "Sex",
      male: "male",
      female: "female",
      birthYear: "Birth year",
      submit: "Save classification",
      saved: "Saved. Your classification has been recalculated.",
    },
    account: {
      title: "Account",
      username: "Username",
      email: "Email",
      changeEmail: "Change email",
      emailChanged: "Email changed.",
      currentPassword: "Current password",
      newPassword: "New password (min. 8 characters)",
      changePassword: "Change password",
      passwordChanged: "Password changed.",
      changing: "Changing…",
    },
    appearance: {
      title: "🎨 Appearance",
      reason: "Light or dark — the choice applies to the whole app and persists across restarts.",
    },
    danger: {
      title: "Delete account",
      reason:
        "Deletes your account, all rides and tracks irreversibly. This cannot be undone.",
      submit: "Delete account permanently",
      confirm: "Delete your account and ALL rides irreversibly? This cannot be undone.",
    },
  },
} as const;
