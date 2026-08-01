// Español. Refleja la estructura de de.ts.

export const es = {
  nav: {
    dashboard: "Espejo",
    quests: "Misiones",
    campaign: "Campaña",
    explore: "Explorar",
    badges: "Insignias",
    analysis: "Análisis",
    record: "Grabar",
    rides: "Salidas",
    profile: "Perfil",
    settings: "Ajustes",
    onboarding: "Evaluación",
    logout: "Cerrar sesión",
    imprint: "Aviso legal y privacidad",
    menu: "Menú",
    lockedHint: "Tras la evaluación se desbloquea todo tu establo.",
  },
  common: {
    save: "Guardar",
    saving: "Guardando…",
    weekdayShort: {
      mon: "Lun",
      tue: "Mar",
      wed: "Mié",
      thu: "Jue",
      fri: "Vie",
      sat: "Sáb",
      sun: "Dom",
    },
  },
  language: {
    title: "Idioma",
    hint: "Elige el idioma de la app. Tu elección se conserva tras reiniciar.",
  },
  settings: {
    title: "Ajustes",
    subtitle:
      "Lo que cambies aquí solo afecta a partir de ahora — las salidas ya registradas se mantienen como se calcularon.",
    saved: "Guardado.",
    savedForNextRide: "Guardado. Se aplica a partir de tu próxima salida.",
    equipment: {
      title: "Equipamiento",
      reason:
        "El peso y el tipo de bici alimentan el modelo de potencia. Son la mayor palanca para la precisión — y se aplican desde tu próxima salida, nunca de forma retroactiva.",
      weight: "Tu peso (kg)",
      bikeWeight: "Peso de la bici (kg)",
      bikeType: "Tipo de bici",
      road: "Carretera",
      gravel: "Gravel",
      mtb: "MTB",
      submit: "Guardar equipamiento",
    },
    availability: {
      title: "Disponibilidad",
      reason:
        "¿Qué días de la semana puedes rodar? La sugerencia del “mejor día para rodar” en Misiones solo tendrá en cuenta tus días libres.",
      submit: "Guardar disponibilidad",
    },
    calendar: {
      title: "Calendario",
      reason:
        "Conecta un calendario mediante su dirección ICS privada — los días con citas se excluyen de la sugerencia del “mejor día para rodar”. Solo lectura, sin escritura. Encontrarás la dirección en tu calendario en “Compartir/Exportar → dirección secreta en formato iCal” (Google) o “Calendario público → enlace webcal” (Apple/Nextcloud).",
      connected: "Hay un calendario conectado.",
      disconnect: "Desconectar calendario",
      disconnecting: "Desconectando…",
      label: "Dirección ICS (privada/secreta)",
      connect: "Conectar calendario",
      checking: "Comprobando…",
      connectedMsg: "Calendario conectado.",
      disconnectedMsg: "Calendario desconectado.",
    },
    grading: {
      title: "Clasificación",
      reason:
        "El sexo y el año de nacimiento cuentan solo para una clasificación justa (age grading), nunca para el modelo de potencia. Un cambio te reclasifica de inmediato.",
      sex: "Sexo",
      male: "masculino",
      female: "femenino",
      birthYear: "Año de nacimiento",
      submit: "Guardar clasificación",
      saved: "Guardado. Tu clasificación se ha recalculado.",
    },
    account: {
      title: "Cuenta",
      username: "Nombre de usuario",
      email: "Correo electrónico",
      changeEmail: "Cambiar correo",
      emailChanged: "Correo cambiado.",
      currentPassword: "Contraseña actual",
      newPassword: "Nueva contraseña (mín. 8 caracteres)",
      changePassword: "Cambiar contraseña",
      passwordChanged: "Contraseña cambiada.",
      changing: "Cambiando…",
    },
    appearance: {
      title: "🎨 Apariencia",
      reason:
        "Claro u oscuro — la elección vale para toda la app y se conserva tras reiniciar.",
    },
    danger: {
      title: "Eliminar cuenta",
      reason:
        "Elimina tu cuenta, todas las salidas y trazados de forma irreversible. No se puede deshacer.",
      submit: "Eliminar cuenta definitivamente",
      confirm: "¿Eliminar tu cuenta y TODAS las salidas de forma irreversible? No se puede deshacer.",
    },
  },
} as const;
