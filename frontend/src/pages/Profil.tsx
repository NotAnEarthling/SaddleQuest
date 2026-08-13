// Profil / Der Stall (/profil) — reine Anschau-Seite.
//
// Alles Änderbare (Ausrüstung, Konto, Löschen) sitzt jetzt in den Einstellungen;
// hier steht nur, was der Stall ist: wer du bist und was du bisher gefahren
// bist. Später wachsen hier Bikes und Kosmetik hinein.

import { Link } from "react-router-dom";
import { useCurrentUser } from "../hooks/useAuth";
import { useDash } from "../hooks/useDash";
import { useT } from "../i18n";

export default function Profil() {
  const t = useT();
  const user = useCurrentUser();
  const { status } = useDash();

  return (
    <section className="card">
      <h2>{t("profile.title")}</h2>
      <dl className="profil">
        <dt>{t("profile.username")}</dt>
        <dd>{user.username ?? user.name}</dd>
        <dt>{t("profile.email")}</dt>
        <dd>{user.email ?? "—"}</dd>
        <dt>{t("profile.weight")}</dt>
        <dd>{t("profile.weightValue", { rider: user.rider_weight_kg })}</dd>
        <dt>{t("profile.stall")}</dt>
        <dd>
          {(user.bikes ?? [])
            .filter((b) => !b.archived)
            .map((bike) => (
              <div key={bike.id}>
                {bike.is_ebike ? "🔋 " : "🚲 "}
                {bike.name} · {t(`settings.equipment.${bike.bike_type}`)} · {bike.bike_weight_kg} kg
                {bike.is_default ? ` · ${t("settings.stall.default")}` : ""}
              </div>
            ))}
        </dd>
        <dt>{t("profile.rides")}</dt>
        <dd>{status?.ride_count ?? 0}</dd>
      </dl>
      <p style={{ marginTop: 12, display: "flex", gap: 10, flexWrap: "wrap" }}>
        <Link to="/charakter" className="btn btn-primary">
          🧑 Charakter
        </Link>
        <Link to="/umkleide" className="btn btn-secondary">
          👕 Kleiderschrank
        </Link>
        <Link to="/shop" className="btn btn-secondary">
          🛒 Shop
        </Link>
      </p>
      <p className="reason">
        {t("profile.reasonBefore")} <Link to="/einstellungen">{t("nav.settings")}</Link>
        {t("profile.reasonAfter")}
      </p>
    </section>
  );
}
