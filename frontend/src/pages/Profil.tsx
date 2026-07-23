// Profil / Der Stall (/profil) — reine Anschau-Seite.
//
// Alles Änderbare (Ausrüstung, Konto, Löschen) sitzt jetzt in den Einstellungen;
// hier steht nur, was der Stall ist: wer du bist und was du bisher gefahren
// bist. Später wachsen hier Bikes und Kosmetik hinein.

import { Link } from "react-router-dom";
import { useCurrentUser } from "../hooks/useAuth";
import { useDash } from "../hooks/useDash";

export default function Profil() {
  const user = useCurrentUser();
  const { status } = useDash();

  return (
    <section className="card">
      <h2>🎽 Dein Stall</h2>
      <dl className="profil">
        <dt>Benutzername</dt>
        <dd>{user.username ?? user.name}</dd>
        <dt>E-Mail</dt>
        <dd>{user.email ?? "—"}</dd>
        <dt>Gewicht</dt>
        <dd>
          {user.rider_weight_kg} kg (Fahrer) · {user.bike_weight_kg} kg (Rad)
        </dd>
        <dt>Radtyp</dt>
        <dd>{user.bike_type}</dd>
        <dt>Fahrten</dt>
        <dd>{status?.ride_count ?? 0}</dd>
      </dl>
      <p className="reason">
        Fokus änderst du im Spiegel („Ich will …“). Gewicht, Rad, E-Mail und Passwort verwaltest du
        in den <Link to="/einstellungen">Einstellungen</Link>.
      </p>
    </section>
  );
}
