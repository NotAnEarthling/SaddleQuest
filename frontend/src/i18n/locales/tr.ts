// Türkçe. de.ts yapısını yansıtır.

export const tr = {
  nav: {
    dashboard: "Ayna",
    quests: "Görevler",
    campaign: "Kampanya",
    explore: "Keşfet",
    badges: "Rozetler",
    analysis: "Analiz",
    record: "Kaydet",
    rides: "Sürüşler",
    profile: "Profil",
    settings: "Ayarlar",
    onboarding: "Değerlendirme",
    logout: "Çıkış",
    imprint: "Künye ve gizlilik",
    menu: "Menü",
    lockedHint: "Değerlendirmeden sonra tüm ahırın açılır.",
  },
  common: {
    save: "Kaydet",
    saving: "Kaydediliyor…",
    weekdayShort: {
      mon: "Pzt",
      tue: "Sal",
      wed: "Çar",
      thu: "Per",
      fri: "Cum",
      sat: "Cmt",
      sun: "Paz",
    },
  },
  language: {
    title: "Dil",
    hint: "Uygulamanın dilini seç. Seçimin yeniden başlatmada korunur.",
  },
  settings: {
    title: "Ayarlar",
    subtitle:
      "Buradaki değişiklikler yalnızca bundan sonrası için geçerlidir — halihazırda kaydedilen sürüşler hesaplandıkları gibi kalır.",
    saved: "Kaydedildi.",
    savedForNextRide: "Kaydedildi. Bir sonraki sürüşünden itibaren geçerli.",
    equipment: {
      title: "Ekipman",
      reason:
        "Ağırlık ve bisiklet türü güç modelini besler. Doğruluk için en büyük kaldıraçtır — ve bir sonraki sürüşten itibaren geçerlidir, asla geriye dönük değil.",
      weight: "Ağırlığın (kg)",
      bikeWeight: "Bisiklet ağırlığı (kg)",
      bikeType: "Bisiklet türü",
      road: "Yol",
      gravel: "Gravel",
      mtb: "MTB",
      submit: "Ekipmanı kaydet",
    },
    availability: {
      title: "Uygunluk",
      reason:
        "Haftanın hangi günleri sürebilirsin? Görevlerdeki “en iyi sürüş günü” önerisi yalnızca boş günlerini dikkate alır.",
      submit: "Uygunluğu kaydet",
    },
    calendar: {
      title: "Takvim",
      reason:
        "Bir takvimi özel ICS adresi üzerinden bağla — randevulu günler “en iyi sürüş günü” önerisinden çıkarılır. Salt okunur, yazma yok. Adresi takviminde “Paylaş/Dışa aktar → iCal biçiminde gizli adres” (Google) ya da “Herkese açık takvim → webcal bağlantısı” (Apple/Nextcloud) altında bulursun.",
      connected: "Bir takvim bağlı.",
      disconnect: "Takvimi kaldır",
      disconnecting: "Kaldırılıyor…",
      label: "ICS adresi (özel/gizli)",
      connect: "Takvimi bağla",
      checking: "Kontrol ediliyor…",
      connectedMsg: "Takvim bağlandı.",
      disconnectedMsg: "Takvim kaldırıldı.",
    },
    grading: {
      title: "Sınıflandırma",
      reason:
        "Cinsiyet ve doğum yılı yalnızca adil sınıflandırma (yaş dengelemesi) için sayılır, asla güç modeli için değil. Bir değişiklik seni hemen yeniden sınıflandırır.",
      sex: "Cinsiyet",
      male: "erkek",
      female: "kadın",
      birthYear: "Doğum yılı",
      submit: "Sınıflandırmayı kaydet",
      saved: "Kaydedildi. Sınıflandırman yeniden hesaplandı.",
    },
    account: {
      title: "Hesap",
      username: "Kullanıcı adı",
      email: "E-posta",
      changeEmail: "E-postayı değiştir",
      emailChanged: "E-posta değiştirildi.",
      currentPassword: "Mevcut parola",
      newPassword: "Yeni parola (en az 8 karakter)",
      changePassword: "Parolayı değiştir",
      passwordChanged: "Parola değiştirildi.",
      changing: "Değiştiriliyor…",
    },
    appearance: {
      title: "🎨 Görünüm",
      reason:
        "Açık ya da koyu — seçim tüm uygulama için geçerlidir ve yeniden başlatmada korunur.",
    },
    danger: {
      title: "Hesabı sil",
      reason:
        "Hesabını, tüm sürüşleri ve rotaları geri dönülmez biçimde siler. Bu işlem geri alınamaz.",
      submit: "Hesabı kalıcı olarak sil",
      confirm: "Hesabını ve TÜM sürüşleri geri dönülmez biçimde silmek istiyor musun? Bu işlem geri alınamaz.",
    },
  },
} as const;
