// Profil / Der Stall (/profil).
//
// Nicht in deiner Routen-Liste, aber im Sidebar-Entwurf vorhanden — und die
// einzige Stelle, an der sich ein Konto loeschen laesst. Darum bleibt sie.

import { useCurrentUser, useAuth } from "../hooks/useAuth";
import { useDash } from "../hooks/useDash";

export default function Profil() {
  const user = useCurrentUser();
  const { deleteAccount } = useAuth();
  const { status } = useDash();

  return (
    <section className="card">
      <h2>🎽 Dein Stall</h2>
      <dl className="profil">
        <dt>Name</dt>
        <dd>{user.name}</dd>
        <dt>Nutzername</dt>
        <dd>{user.username ?? "—"}</dd>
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
        Fokus änderst du im Spiegel („Ich will …“). Die Einstellungen von Gewicht und Rad landen in
        einem späteren Ausbau hier — sie sind der größte Hebel fürs Watt-Modell.
      </p>
      <button
        className="linkish danger"
        onClick={() => {
          if (
            window.confirm(
              "Konto und ALLE Fahrten unwiderruflich löschen? Das lässt sich nicht rückgängig machen.",
            )
          ) {
            void deleteAccount();
          }
        }}
      >
        Konto löschen
      </button>
    </section>
  );
}
