// Einheiten-Umschalter — Chips für metrisch/imperial, analog zum Sprach-Umschalter.
// Die Wahl liegt im UnitsProvider (localStorage) und wirkt sofort.

import { UNIT_SYSTEMS, useUnits } from "../units";
import { useT } from "../i18n";

export default function UnitsSwitcher() {
  const t = useT();
  const { system, setSystem } = useUnits();
  return (
    <div className="sq-langs">
      {UNIT_SYSTEMS.map((u) => (
        <button
          key={u.code}
          type="button"
          className={`sq-lang${u.code === system ? " on" : ""}`}
          aria-pressed={u.code === system}
          onClick={() => setSystem(u.code)}
        >
          {t(u.labelKey)}
        </button>
      ))}
    </div>
  );
}
