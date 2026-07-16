// TypeScript-Spiegel der Pydantic-Schemata (api/schemas.py).

export interface User {
  id: number;
  name: string;
  rider_weight_kg: number;
  bike_weight_kg: number;
  bike_type: string;
  sex: string;
  birth_year: number;
  // Fokus-Deklaration (§12); wird nach dem Anlegen im Spiegel gewählt.
  focus: string | null;
}

export type NewUser = Omit<User, "id" | "focus">;

export interface Ride {
  id: number;
  name: string | null;
  source_format: string;
  start_time: string;
  duration_s: number;
  distance_m: number;
  best_5min_w: number | null;
  best_20min_w: number | null;
  normalized_power_w: number | null;
  intensity_factor: number | null;
  effort_score: number | null;
  // Selbsteinschätzung „Wie hart war das?" (1–10, §8); null = unbeantwortet.
  rpe: number | null;
  best_20min_hr: number | null;
  // Score-Quelle (§15): "power" = Powermeter, "hr" = Herzfrequenz, "gps" = Schätzung.
  score_source: string | null;
  surface_shares: Record<string, number>;
  // Auto-Skilling (§12): Punkte je Tree aus dieser Fahrt.
  skill_points: Record<string, number>;
  // Neu befahrener Schotter dieser Fahrt [m] (§10 Typ 4); null ohne OSM-Abgleich.
  new_gravel_m: number | null;
}

export interface Status {
  ride_count: number;
  ftp_w: number | null;
  // Schwellen-Herzfrequenz [bpm] (§15); null ohne HF-Aufzeichnung.
  lthr_bpm: number | null;
  wkg_age_graded: number | null;
  form_stufe: string | null;
  // Unterstufe (§6): 3 = III (Einstieg) … 1 = I; Form-XP-Balken 0–1.
  form_division: number | null;
  form_progress: number | null;
  fitness: number | null;
  fatigue: number | null;
  freshness: number | null;
  // Mana als Anteil 0..1 — die einzige Form, in der die Frische sichtbar wird
  // (§9). Bezugsgröße ist die eigene Form, nicht eine feste Skala (§3).
  mana: number | null;
  // Permanente Achse (§5): Level sinkt nie, XP nur durch echtes Fahren.
  level: number;
  total_xp: number;
  xp_into_level: number;
  xp_for_next_level: number;
  // RPE-Kalibrier-Faktor der Coaching-Last (§8); 1,0 = neutral.
  rpe_calibration: number;
  // Auto-Skilling (§12): Gesamt-Skillpunkte je Tree + erklärter Fokus.
  skills: Record<string, number>;
  focus: string | null;
}

export interface DailyQuest {
  quest_type: string;
  title: string;
  narrative: string;
  workout: string;
  duration_min: number | null;
  intervals: [number, number] | null;
  reason: string;
}

export interface WeeklyQuest {
  title: string;
  narrative: string;
  rides_target: number;
  hard_rides_target: number;
  rides_done: number;
  hard_rides_done: number;
}

// Erkundungs-Quest (§10 Typ 4): immer offen, leistungsunabhängig (additiv).
export interface Exploration {
  quest: DailyQuest;
  explored_cell_count: number;
  last_new_gravel_m: number | null;
  completed: boolean;
}

export interface Quests {
  daily: DailyQuest;
  weekly: WeeklyQuest | null;
  exploration: Exploration | null;
}
