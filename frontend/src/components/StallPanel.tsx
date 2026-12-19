// Der Stall auf dem Spiegel (§13): die Räder des Nutzers, direkt unter dem
// Charakter. Das gewählte (Standard-)Rad ist das, welches die MirrorFigure zeigt
// — ein Rad antippen macht es zum aktiven Rad, und die Figur nimmt es. Beim
// Fahrt-Upload ist dasselbe Rad vorausgewählt (eine Wahrheit: „mein aktuelles Rad").
//
// Anlegen/Bearbeiten/Entfernen sitzt hier gleich mit, damit der Stall an einem
// Ort lebt statt verteilt über Spiegel und Einstellungen.

import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import * as api from "../api";
import { useAuth, useCurrentUser } from "../hooks/useAuth";
import { useDash } from "../hooks/useDash";
import { useT } from "../i18n";
import type { Bike, BikeInput } from "../types";

function fehlerText(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

export default function StallPanel() {
  const user = useCurrentUser();
  const { reload } = useAuth();
  const { refresh } = useDash();
  const t = useT();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [editId, setEditId] = useState<number | null>(null);
  const [adding, setAdding] = useState(false);

  // Archivierte Räder bleiben in user.bikes (für alte Fahrten) — hier ausblenden.
  const bikes = (user.bikes ?? []).filter((b) => !b.archived);

  // Werkstatt-Ampel je Rad (Konzept 06.12.2026): „2 fällig" bzw. still, wenn
  // alles im Rahmen ist. Fehler sind hier kein Drama — dann fehlt nur die Zahl.
  const [dueByBike, setDueByBike] = useState<Record<number, number>>({});
  const bikeKey = bikes.map((b) => b.id).join(",");
  useEffect(() => {
    let active = true;
    api
      .getWorkshopDue()
      .then((d) => {
        if (!active) return;
        const map: Record<number, number> = {};
        for (const row of d.per_bike) map[row.bike_id] = row.due;
        setDueByBike(map);
      })
      .catch(() => {
        /* Ampel ist Beiwerk */
      });
    return () => {
      active = false;
    };
  }, [bikeKey]);

  async function afterChange() {
    // reload() frischt den User (inkl. Räder) → die MirrorFigure nimmt das neue
    // Standard-Rad; refresh() aktualisiert den restlichen Spiegel.
    await reload();
    await refresh();
  }

  async function select(bike: Bike) {
    if (bike.is_default || busy) return;
    setBusy(true);
    setError(null);
    try {
      await api.updateBike(bike.id, {
        name: bike.name,
        bike_type: bike.bike_type,
        bike_weight_kg: bike.bike_weight_kg,
        is_ebike: bike.is_ebike,
        is_default: true,
      });
      await afterChange();
    } catch (err) {
      setError(fehlerText(err));
    } finally {
      setBusy(false);
    }
  }

  async function saveBike(bikeId: number | null, form: BikeInput) {
    setBusy(true);
    setError(null);
    try {
      if (bikeId == null) await api.createBike(form);
      else await api.updateBike(bikeId, form);
      await afterChange();
      setEditId(null);
      setAdding(false);
    } catch (err) {
      setError(fehlerText(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove(bike: Bike) {
    if (!window.confirm(t("settings.stall.removeConfirm", { name: bike.name }))) return;
    setBusy(true);
    setError(null);
    try {
      await api.deleteBike(bike.id);
      await afterChange();
    } catch (err) {
      setError(fehlerText(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="sq-stall-panel">
      <h3 className="sq-stall-title">🚲 {t("settings.stall.title")}</h3>

      <div className="sq-stall-list">
        {bikes.map((bike) =>
          editId === bike.id ? (
            <BikeForm
              key={bike.id}
              bike={bike}
              busy={busy}
              onCancel={() => setEditId(null)}
              onSubmit={(f) => void saveBike(bike.id, f)}
            />
          ) : (
            <div
              key={bike.id}
              className={`sq-bike-chip${bike.is_default ? " on" : ""}`}
              role="button"
              tabIndex={0}
              aria-pressed={bike.is_default}
              onClick={() => void select(bike)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  void select(bike);
                }
              }}
            >
              <div className="sq-bike-chip-main">
                <span>
                  {bike.is_ebike ? "🔋 " : "🚲 "}
                  <strong>{bike.name}</strong>
                  {bike.is_default && <span className="sq-badge">{t("settings.stall.default")}</span>}
                </span>
                <span className="reason">
                  {t(`settings.equipment.${bike.bike_type}`)} · {bike.bike_weight_kg} kg
                </span>
              </div>
              <div className="sq-bike-chip-actions">
                <Link
                  to={`/werkstatt/${bike.id}`}
                  className={`btn btn-secondary sq-ws-ampel${dueByBike[bike.id] ? " due" : ""}`}
                  onClick={(e) => e.stopPropagation()}
                >
                  🔧{" "}
                  {dueByBike[bike.id]
                    ? t("workshop.dueBadge", { count: dueByBike[bike.id] })
                    : t("workshop.open")}
                </Link>
                <button
                  type="button"
                  className="btn btn-secondary"
                  disabled={busy}
                  onClick={(e) => {
                    e.stopPropagation();
                    setEditId(bike.id);
                  }}
                >
                  {t("common.edit")}
                </button>
                {bikes.length > 1 && (
                  <button
                    type="button"
                    className="btn btn-secondary"
                    disabled={busy}
                    onClick={(e) => {
                      e.stopPropagation();
                      void remove(bike);
                    }}
                  >
                    {t("settings.stall.remove")}
                  </button>
                )}
              </div>
            </div>
          ),
        )}
      </div>

      {adding ? (
        <BikeForm
          busy={busy}
          onCancel={() => setAdding(false)}
          onSubmit={(f) => void saveBike(null, f)}
        />
      ) : (
        <button
          type="button"
          className="btn btn-primary"
          style={{ alignSelf: "flex-start" }}
          disabled={busy}
          onClick={() => setAdding(true)}
        >
          + {t("settings.stall.add")}
        </button>
      )}

      {error && <p className="error">{error}</p>}
    </section>
  );
}

// Ein Rad anlegen/ändern. `bike` gesetzt = Bearbeiten, sonst Neu. is_default bleibt
// beim Bearbeiten erhalten (die Standard-Rolle wechselt man übers Antippen).
function BikeForm({
  bike,
  busy,
  onCancel,
  onSubmit,
}: {
  bike?: Bike;
  busy: boolean;
  onCancel: () => void;
  onSubmit: (form: BikeInput) => void;
}) {
  const t = useT();

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    onSubmit({
      name: String(data.get("name")).trim(),
      bike_type: String(data.get("bike_type")),
      bike_weight_kg: Number(data.get("bike_weight_kg")),
      is_ebike: data.get("is_ebike") === "on",
      is_default: bike?.is_default ?? false,
    });
  }

  return (
    <form className="sq-settings sq-bike-form" onSubmit={handleSubmit}>
      <label>
        <span className="sq-label">{t("settings.stall.name")}</span>
        <input
          className="sq-input"
          name="name"
          defaultValue={bike?.name ?? ""}
          placeholder={t("settings.stall.namePlaceholder")}
          required
          maxLength={80}
        />
      </label>
      <label>
        <span className="sq-label">{t("settings.equipment.bikeType")}</span>
        <select className="sq-input" name="bike_type" defaultValue={bike?.bike_type ?? "road"}>
          <option value="road">{t("settings.equipment.road")}</option>
          <option value="gravel">{t("settings.equipment.gravel")}</option>
          <option value="mtb">{t("settings.equipment.mtb")}</option>
        </select>
      </label>
      <label>
        <span className="sq-label">{t("settings.equipment.bikeWeight")}</span>
        <input
          className="sq-input"
          name="bike_weight_kg"
          type="number"
          step="0.1"
          min="3"
          max="50"
          defaultValue={bike?.bike_weight_kg ?? 10}
          required
        />
      </label>
      <label className="sq-checkline">
        <input type="checkbox" name="is_ebike" defaultChecked={bike?.is_ebike ?? false} />
        <span>🔋 {t("settings.equipment.ebike")}</span>
      </label>
      <p className="reason" style={{ marginTop: -4 }}>{t("settings.equipment.ebikeHint")}</p>
      <div className="sq-bike-actions">
        <button type="submit" className="btn btn-primary" disabled={busy}>
          {busy ? t("common.saving") : t("common.save")}
        </button>
        <button type="button" className="btn btn-secondary" disabled={busy} onClick={onCancel}>
          {t("common.cancel")}
        </button>
      </div>
    </form>
  );
}
