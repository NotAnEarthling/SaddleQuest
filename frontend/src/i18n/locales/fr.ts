// Français. Reflète la structure de de.ts.

export const fr = {
  nav: {
    dashboard: "Miroir",
    quests: "Quêtes",
    campaign: "Campagne",
    explore: "Explorer",
    badges: "Badges",
    analysis: "Analyse",
    record: "Enregistrer",
    rides: "Sorties",
    profile: "Profil",
    settings: "Paramètres",
    onboarding: "Évaluation",
    logout: "Se déconnecter",
    imprint: "Mentions légales & confidentialité",
    menu: "Menu",
    lockedHint: "Après l'évaluation, toute ton écurie se débloque.",
  },
  common: {
    save: "Enregistrer",
    saving: "Enregistrement…",
    weekdayShort: {
      mon: "Lun",
      tue: "Mar",
      wed: "Mer",
      thu: "Jeu",
      fri: "Ven",
      sat: "Sam",
      sun: "Dim",
    },
  },
  language: {
    title: "Langue",
    hint: "Choisis la langue de l'app. Ton choix est conservé après redémarrage.",
  },
  settings: {
    title: "Paramètres",
    subtitle:
      "Ce que tu modifies ici ne vaut que pour la suite — les sorties déjà enregistrées restent telles qu'elles ont été calculées.",
    saved: "Enregistré.",
    savedForNextRide: "Enregistré. S'applique dès ta prochaine sortie.",
    equipment: {
      title: "Équipement",
      reason:
        "Le poids et le type de vélo alimentent le modèle de puissance. C'est le plus grand levier de précision — et cela s'applique dès la prochaine sortie, jamais rétroactivement.",
      weight: "Ton poids (kg)",
      bikeWeight: "Poids du vélo (kg)",
      bikeType: "Type de vélo",
      road: "Route",
      gravel: "Gravel",
      mtb: "VTT",
      submit: "Enregistrer l'équipement",
    },
    availability: {
      title: "Disponibilité",
      reason:
        "Quels jours de la semaine peux-tu rouler ? La suggestion du « meilleur jour pour rouler » dans les Quêtes ne prendra alors en compte que tes jours libres.",
      submit: "Enregistrer la disponibilité",
    },
    calendar: {
      title: "Calendrier",
      reason:
        "Connecte un calendrier via son adresse ICS privée — les jours avec rendez-vous sont retirés de la suggestion du « meilleur jour pour rouler ». Lecture seule, aucune écriture. Tu trouves l'adresse dans ton calendrier sous « Partager/Exporter → adresse secrète au format iCal » (Google) ou « Calendrier public → lien webcal » (Apple/Nextcloud).",
      connected: "Un calendrier est connecté.",
      disconnect: "Déconnecter le calendrier",
      disconnecting: "Déconnexion…",
      label: "Adresse ICS (privée/secrète)",
      connect: "Connecter le calendrier",
      checking: "Vérification…",
      connectedMsg: "Calendrier connecté.",
      disconnectedMsg: "Calendrier déconnecté.",
    },
    grading: {
      title: "Classement",
      reason:
        "Le sexe et l'année de naissance comptent uniquement pour un classement équitable (age grading), jamais pour le modèle de puissance. Une modification te reclasse aussitôt.",
      sex: "Sexe",
      male: "homme",
      female: "femme",
      birthYear: "Année de naissance",
      submit: "Enregistrer le classement",
      saved: "Enregistré. Ton classement a été recalculé.",
    },
    account: {
      title: "Compte",
      username: "Nom d'utilisateur",
      email: "E-mail",
      changeEmail: "Changer l'e-mail",
      emailChanged: "E-mail modifié.",
      currentPassword: "Mot de passe actuel",
      newPassword: "Nouveau mot de passe (min. 8 caractères)",
      changePassword: "Changer le mot de passe",
      passwordChanged: "Mot de passe modifié.",
      changing: "Modification…",
    },
    appearance: {
      title: "🎨 Apparence",
      reason:
        "Clair ou sombre — le choix s'applique à toute l'app et persiste après redémarrage.",
    },
    danger: {
      title: "Supprimer le compte",
      reason:
        "Supprime ton compte, toutes les sorties et tous les tracés de façon irréversible. Cette action est définitive.",
      submit: "Supprimer définitivement le compte",
      confirm:
        "Supprimer ton compte et TOUTES les sorties de façon irréversible ? Cette action est définitive.",
    },
  },
} as const;
