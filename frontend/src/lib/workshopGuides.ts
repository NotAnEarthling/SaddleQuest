// Wartungsanleitungen je Bauteil-Aufgabe (Werkstatt, Wunsch 28.12.2026:
// „Anleitung wie warte ich die einzelnen Teile“, mit Piktogrammen wie bei IKEA,
// für Haushaltswerkzeug UND Profi-Werkzeug).
//
// Schlüssel = `${kind}_${task}` wie MAINTENANCE_CATALOG in core/constants.py.
// Jeder Schritt hat ein Piktogramm und kurzen Text (Deutsch maßgeblich, dazu
// Englisch; andere Sprachen fallen wie bei t() auf Englisch zurück).
// `kit`: Schritt gilt nur für Haushalts- (`home`) oder Profi-Werkzeug (`pro`),
// ohne Angabe für beide. `lube`: nur für diese Kettenschmierung.
//
// Grenzwerte sind gängige Herstellerangaben (Shimano/SRAM/Kettenhersteller);
// im Zweifel gilt die Anleitung des Herstellers — das steht auch in der App.

import type { PictoMark, PictoName, ToolName } from "../components/WorkshopPicto";
import type { Spot } from "../components/WorkshopScene";
import type { ChainLube } from "../types";

export type GuideLang = "de" | "en";
export type Kit = "home" | "pro";
type L = Record<GuideLang, string>;

export interface GuideStep {
  /** Wo am Rad der Mensch arbeitet (Szene); das Piktogramm zeigt das Detail in der Lupe. */
  at: Spot;
  pic: PictoName;
  mark?: PictoMark;
  kit?: Kit;
  lube?: ChainLube[];
  text: L;
}

export interface GuideTool {
  tool: ToolName;
  kit?: Kit;
  lube?: ChainLube[];
  name: L;
}

export interface WorkshopGuide {
  /** Ungefähre Dauer in Minuten (ohne Trocken-/Wartezeit). */
  minutes: number;
  /** 1 = jeder, 2 = mit etwas Geschick, 3 = lieber Werkstatt beim ersten Mal. */
  level: 1 | 2 | 3;
  tools: GuideTool[];
  steps: GuideStep[];
  /** Wann tauschen (Grenzwerte). */
  replace?: L[];
  /** Wann besser in die Werkstatt. */
  workshop?: L;
}

// ---------------------------------------------------------------- Werkzeug

const T = {
  rag: { tool: "rag", name: { de: "Alter Lappen / Küchenrolle", en: "Old rag / paper towel" } },
  brush: { tool: "brush", kit: "home", name: { de: "Alte Zahnbürste", en: "Old toothbrush" } },
  soap: { tool: "soap", kit: "home", name: { de: "Spülmittel + warmes Wasser", en: "Dish soap + warm water" } },
  bucket: { tool: "bucket", kit: "home", name: { de: "Eimer", en: "Bucket" } },
  degreaser: { tool: "degreaser", kit: "pro", name: { de: "Kettenreiniger / Entfetter", en: "Chain cleaner / degreaser" } },
  oil: { tool: "oil", lube: ["oil"], name: { de: "Kettenöl (Fahrradladen, Baumarkt)", en: "Chain oil (bike shop, DIY store)" } },
  wax: { tool: "wax", lube: ["drip_wax"], name: { de: "Tropfwachs", en: "Drip wax" } },
  waxBlock: { tool: "waxBlock", lube: ["hot_wax"], name: { de: "Kettenwachs (Block/Pellets)", en: "Chain wax (block/pellets)" } },
  pot: {
    tool: "pot",
    lube: ["hot_wax"],
    name: { de: "Alter Topf oder Slow-Cooker (nie mehr für Essen)", en: "Old pot or slow cooker (never again for food)" },
  },
  hook: { tool: "hook", lube: ["hot_wax"], name: { de: "Drahtkleiderbügel als Haken", en: "Wire coat hanger as hook" } },
  linkPliers: { tool: "linkPliers", kit: "pro", name: { de: "Kettenschlosszange", en: "Quick-link pliers" } },
  pliers: { tool: "pliers", kit: "home", name: { de: "Kombizange", en: "Pliers" } },
  spirit: { tool: "spirit", name: { de: "Spiritus oder Isopropanol", en: "Isopropyl alcohol / methylated spirit" } },
  ruler: { tool: "ruler", kit: "home", name: { de: "Zollstock oder Lineal", en: "Folding rule or ruler" } },
  chainGauge: { tool: "chainGauge", kit: "pro", name: { de: "Kettenverschleißlehre", en: "Chain wear gauge" } },
  flashlight: { tool: "flashlight", name: { de: "Handy-Taschenlampe", en: "Phone flashlight" } },
  allen: { tool: "allen", name: { de: "Inbus-Set (Möbel-Schlüssel gehen auch)", en: "Allen key set (furniture keys work too)" } },
  card: { tool: "card", kit: "home", name: { de: "Alte Plastikkarte", en: "Old plastic card" } },
  tireLever: { tool: "tireLever", name: { de: "Reifenheber (Kunststoff)", en: "Plastic tyre lever" } },
  pump: { tool: "pump", name: { de: "Standpumpe mit Manometer", en: "Floor pump with gauge" } },
  screwdriver: { tool: "screwdriver", kit: "home", name: { de: "Kleiner Schraubendreher / Zahnstocher", en: "Small screwdriver / toothpick" } },
  zipTie: { tool: "zipTie", kit: "home", name: { de: "Kabelbinder", en: "Zip tie" } },
  sealant: { tool: "sealant", name: { de: "Tubeless-Dichtmilch", en: "Tubeless sealant" } },
  valveTool: { tool: "valveTool", kit: "pro", name: { de: "Ventileinsatz-Dreher + Einfüllspritze", en: "Valve core tool + sealant injector" } },
  gloves: { tool: "gloves", name: { de: "Einweghandschuhe", en: "Disposable gloves" } },
  cassetteTool: {
    tool: "cassetteTool",
    kit: "pro",
    name: { de: "Kassettenabzieher + Kettenpeitsche", en: "Cassette lockring tool + chain whip" },
  },
  torque: { tool: "torque", kit: "pro", name: { de: "Drehmomentschlüssel (2–25 Nm)", en: "Torque wrench (2–25 Nm)" } },
  cableCutter: { tool: "cableCutter", kit: "pro", name: { de: "Zugschneider", en: "Cable cutter" } },
  bleedKit: { tool: "bleedKit", name: { de: "Entlüftungs-Kit für deine Bremse", en: "Bleed kit for your brake" } },
  bleedBlock: { tool: "bleedBlock", name: { de: "Entlüftungsklotz", en: "Bleed block" } },
  shockPump: { tool: "shockPump", name: { de: "Dämpferpumpe (liegt der Gabel oft bei)", en: "Shock pump (often supplied with the fork)" } },
  notebook: { tool: "notebook", name: { de: "Anleitung des Herstellers", en: "Manufacturer's manual" } },
} satisfies Record<string, GuideTool>;

// ---------------------------------------------------------------- Anleitungen

export const WORKSHOP_GUIDES: Record<string, WorkshopGuide> = {
  chain_lube: {
    minutes: 15,
    level: 1,
    tools: [
      T.rag, T.brush, T.soap, T.bucket, T.degreaser, T.oil, T.wax, T.waxBlock, T.pot, T.hook,
      { ...T.pliers, lube: ["hot_wax"] },
      { ...T.linkPliers, lube: ["hot_wax"] },
      T.spirit,
    ],
    steps: [
      {
        at: "bars",
        pic: "standBike",
        text: {
          de: "Rad an die Wand lehnen oder in den Montageständer. Vorn aufs große Kettenblatt schalten.",
          en: "Lean the bike against a wall or put it in a stand. Shift to the big chainring.",
        },
      },
      {
        at: "chain",
        pic: "chainDirty",
        lube: ["oil", "drip_wax"],
        text: {
          de: "Lappen um die Kette legen, Kurbel rückwärts drehen. So lange, bis kaum noch Schwarz kommt.",
          en: "Wrap a rag round the chain and pedal backwards until hardly any black comes off.",
        },
      },
      {
        at: "chain",
        pic: "chainWash",
        kit: "home",
        lube: ["oil", "drip_wax"],
        text: {
          de: "Sehr dreckig? Warmes Wasser mit Spülmittel, mit der Zahnbürste Kette, Ritzel und Röllchen schrubben. Mit klarem Wasser abspülen.",
          en: "Very dirty? Scrub chain, cogs and jockey wheels with warm soapy water and a toothbrush. Rinse with clean water.",
        },
      },
      {
        at: "chain",
        pic: "chainWash",
        kit: "pro",
        lube: ["oil", "drip_wax"],
        text: {
          de: "Sehr dreckig? Entfetter auftragen, kurz einwirken lassen, mit Bürste oder Kettenreinigungsgerät säubern, abspülen.",
          en: "Very dirty? Apply degreaser, let it work briefly, clean with a brush or chain scrubber, rinse.",
        },
      },
      {
        at: "none",
        pic: "clock",
        lube: ["oil", "drip_wax"],
        text: {
          de: "Kette trocken werden lassen (abwischen, kurz warten). Auf nasse Kette hält nichts.",
          en: "Let the chain dry (wipe it, wait a bit). Nothing sticks to a wet chain.",
        },
      },
      {
        at: "chain",
        pic: "chainDrip",
        lube: ["oil"],
        text: {
          de: "Auf jedes Glied einen Tropfen Öl, von innen auf die Rollen. Kurbel dabei rückwärts drehen. Tipp: am Kettenschloss anfangen.",
          en: "One drop of oil per link, onto the rollers from the inside, while pedalling backwards. Tip: start at the quick link.",
        },
      },
      {
        at: "chain",
        pic: "chainDrip",
        lube: ["drip_wax"],
        text: {
          de: "Flasche gut schütteln. Auf jedes Glied einen Tropfen Wachs, Kurbel rückwärts drehen. Nicht auf eine alte Ölschicht auftragen.",
          en: "Shake the bottle well. One drop of wax per link while pedalling backwards. Don't apply it over old oil.",
        },
      },
      {
        at: "bars",
        pic: "shiftGears",
        lube: ["oil", "drip_wax"],
        text: { de: "Einmal durch alle Gänge schalten, damit es überall hinkommt.", en: "Shift through all gears so it gets everywhere." },
      },
      {
        at: "chain",
        pic: "chainWipe",
        mark: "ok",
        lube: ["oil"],
        text: {
          de: "Nach ein paar Minuten außen gründlich abwischen. Die Kette soll sich fast trocken anfühlen, sonst klebt Staub dran.",
          en: "After a few minutes wipe the outside thoroughly. The chain should feel almost dry, otherwise dust sticks to it.",
        },
      },
      {
        at: "none",
        pic: "dryOvernight",
        lube: ["drip_wax"],
        text: {
          de: "Mehrere Stunden trocknen lassen, am besten über Nacht. Erst dann fahren.",
          en: "Let it dry for several hours, ideally overnight, before riding.",
        },
      },
      {
        at: "chain",
        pic: "quickLink",
        lube: ["hot_wax"],
        text: {
          de: "Kettenschloss öffnen (Kettenschlosszange, oder Kombizange schräg mit Gefühl) und Kette abnehmen.",
          en: "Open the quick link (link pliers, or carefully with normal pliers at an angle) and take the chain off.",
        },
      },
      {
        at: "bench",
        pic: "degrease",
        lube: ["hot_wax"],
        text: {
          de: "Nur beim ersten Mal oder nach Öl: Kette in Spiritus/Isopropanol schwenken, bis kein Öl mehr drin ist. Gut trocknen lassen.",
          en: "First time only, or after oil: swirl the chain in alcohol until no oil is left. Let it dry completely.",
        },
      },
      {
        at: "bench",
        pic: "waxPot",
        mark: "warn",
        lube: ["hot_wax"],
        text: {
          de: "Wachs im alten Topf (Wasserbad) oder Slow-Cooker schmelzen, Temperatur laut Packung. Nie unbeaufsichtigt, kein offenes Feuer.",
          en: "Melt the wax in an old pot (double boiler) or slow cooker at the temperature on the pack. Never unattended, no open flame.",
        },
      },
      {
        at: "none",
        pic: "hangCool",
        lube: ["hot_wax"],
        text: {
          de: "Kette ein paar Minuten ins Wachs, bewegen. Am Kleiderbügel-Haken abtropfen und hart werden lassen.",
          en: "Leave the chain in the wax for a few minutes, move it about. Let it drip and harden on the coat-hanger hook.",
        },
      },
      {
        at: "chain",
        pic: "quickLink",
        mark: "ok",
        lube: ["hot_wax"],
        text: {
          de: "Kette einmal durch die Hände laufen lassen (bricht den Wachsfilm), montieren, Schloss mit Pedaldruck einrasten.",
          en: "Flex the chain through your hands once (breaks the wax film), refit it and snap the quick link shut with pedal pressure.",
        },
      },
      {
        at: "frontBrake",
        pic: "discNoOil",
        mark: "bad",
        text: {
          de: "Kein Öl oder Wachs auf Bremsscheiben oder Felgenflanken! Spritzer sofort mit Spiritus abwischen.",
          en: "No oil or wax on brake rotors or rim braking surfaces! Wipe splashes off with alcohol at once.",
        },
      },
    ],
    replace: [
      {
        de: "Nachlegen, wenn die Kette quietscht, trocken aussieht oder nach einer Regenfahrt.",
        en: "Re-apply when the chain squeaks, looks dry, or after a wet ride.",
      },
    ],
  },

  chain_check: {
    minutes: 5,
    level: 1,
    tools: [T.ruler, T.chainGauge, T.rag, T.pliers, T.linkPliers],
    steps: [
      {
        at: "bars",
        pic: "standBike",
        text: {
          de: "Vorn aufs große Kettenblatt schalten, damit die Kette oben gespannt ist. Kurz abwischen.",
          en: "Shift to the big chainring so the top of the chain is taut. Wipe it quickly.",
        },
      },
      {
        at: "chain",
        pic: "rulerChain",
        kit: "home",
        text: {
          de: "Zollstock an die Kette halten: Mitte eines Bolzens auf die 0. 24 Glieder (12 Zoll) weiter liegt neu genau 30,5 cm.",
          en: "Hold the ruler along the chain: centre of one pin at 0. 24 links (12 inches) further is exactly 30.5 cm on a new chain.",
        },
      },
      {
        at: "chain",
        pic: "rulerChain",
        mark: "bad",
        kit: "home",
        text: {
          de: "Liegt der Bolzen 1,5 mm oder mehr dahinter (bei ca. 30,63 cm), ist die Kette um 0,5 % gelängt: tauschen.",
          en: "If that pin sits 1.5 mm or more beyond (about 30.63 cm), the chain is 0.5 % stretched: replace it.",
        },
      },
      {
        at: "chain",
        pic: "chainGauge",
        kit: "pro",
        text: {
          de: "Lehre einhängen. Rutscht die Nase bei 0,5 ganz hinein, ist die Kette fällig. An 2–3 Stellen messen.",
          en: "Hook the gauge in. If the tip drops fully in at 0.5, the chain is due. Measure at 2–3 places.",
        },
      },
      {
        at: "bench",
        pic: "quickLink",
        text: {
          de: "Neue Kette: gleich viele Glieder wie die alte, passendes Kettenschloss (Laufrichtung beachten).",
          en: "New chain: same number of links as the old one, matching quick link (mind the direction arrow).",
        },
      },
    ],
    replace: [
      { de: "11-, 12- und 13-fach: bei 0,5 % Längung tauschen.", en: "11, 12 and 13-speed: replace at 0.5 % wear." },
      { de: "Bis 10-fach: spätestens bei 0,75 %.", en: "Up to 10-speed: at 0.75 % at the latest." },
      {
        de: "Rechtzeitig tauschen schont Kassette und Kettenblätter, eine Kassette hält so oft 2–3 Ketten.",
        en: "Replacing in time saves cassette and chainrings; a cassette then often lasts 2–3 chains.",
      },
    ],
  },

  brake_pads_check: {
    minutes: 10,
    level: 2,
    tools: [T.flashlight, T.allen, T.pliers, T.card, T.tireLever, T.spirit, T.rag, T.gloves],
    steps: [
      {
        at: "frontBrake",
        pic: "caliperLook",
        text: {
          de: "Scheibenbremse: Mit der Lampe von oben in den Bremssattel schauen. Wie viel Belag ist noch auf jeder Seite?",
          en: "Disc brake: shine the light into the caliper from above. How much pad is left on each side?",
        },
      },
      {
        at: "frontBrake",
        pic: "padRemove",
        text: {
          de: "Genauer: Laufrad raus, Sicherungssplint oder -schraube lösen, Beläge nach oben/unten herausziehen.",
          en: "For a closer look: remove the wheel, undo the retaining pin or bolt, pull the pads out.",
        },
      },
      {
        at: "bench",
        pic: "padCard",
        mark: "bad",
        kit: "home",
        text: {
          de: "Belag kaum noch dicker als eine Plastikkarte (0,8 mm)? Tauschen. Belag + Trägerplatte unter 3 mm: auch tauschen.",
          en: "Pad material hardly thicker than a plastic card (0.8 mm)? Replace. Pad + backing plate under 3 mm: replace too.",
        },
      },
      {
        at: "bench",
        pic: "padCard",
        mark: "bad",
        kit: "pro",
        text: {
          de: "Mit Messschieber: Shimano tauschen ab 0,5 mm Belag, SRAM ab 3 mm Belag + Trägerplatte. Herstellerangabe zählt.",
          en: "With calipers: Shimano replace at 0.5 mm pad, SRAM at 3 mm pad + plate. The manufacturer's figure counts.",
        },
      },
      {
        at: "bench",
        pic: "padsOil",
        mark: "bad",
        text: {
          de: "Beläge mit Öl oder Bremsflüssigkeit dran, glasig glänzend oder ungleich abgefahren: tauschen, nicht reinigen.",
          en: "Pads with oil or brake fluid on them, glazed or worn unevenly: replace, don't clean.",
        },
      },
      {
        at: "frontBrake",
        pic: "discEdge",
        text: {
          de: "Scheibe prüfen: Spürst du am Rand eine deutliche Stufe? Mindestdicke steht auf der Scheibe (meist um 1,5 mm).",
          en: "Check the rotor: can you feel a clear lip at the edge? The minimum thickness is printed on it (usually about 1.5 mm).",
        },
      },
      {
        at: "frontBrake",
        pic: "pistonPush",
        text: {
          de: "Neue Beläge: Kolben mit Reifenheber oder Plastikkarte gerade zurückdrücken. Nie Schraubendreher oder Metall.",
          en: "New pads: push the pistons straight back with a tyre lever or plastic card. Never a screwdriver or metal.",
        },
      },
      {
        at: "frontBrake",
        pic: "spirit",
        text: {
          de: "Beläge einsetzen, Splint sichern. Scheibe mit Spiritus abwischen. Finger weg von der Bremsfläche.",
          en: "Fit the pads, secure the pin. Wipe the rotor with alcohol. Keep fingers off the braking surface.",
        },
      },
      {
        at: "ride",
        pic: "bedIn",
        mark: "warn",
        text: {
          de: "Einbremsen: 10–20 Mal aus ca. 20 km/h kräftig bremsen, nicht blockieren. Erst danach volle Bremskraft.",
          en: "Bed in: brake hard 10–20 times from about 20 km/h without locking up. Full power only after that.",
        },
      },
      {
        at: "frontWheel",
        pic: "rimPad",
        text: {
          de: "Felgenbremse: Sind die Rillen im Belag weg, tauschen. Steinchen und Alusplitter mit dem Zahnstocher herauspulen.",
          en: "Rim brake: replace when the grooves in the pad are gone. Pick out grit and metal bits with a toothpick.",
        },
      },
    ],
    workshop: {
      de: "Bremsen sind Sicherheitsteile. Wenn du unsicher bist oder die Bremse danach schleift oder schwach ist: Werkstatt.",
      en: "Brakes are safety parts. If you're unsure, or the brake rubs or feels weak afterwards: bike shop.",
    },
  },

  tires_check: {
    minutes: 5,
    level: 1,
    tools: [T.pump, T.flashlight, T.screwdriver, T.tireLever],
    steps: [
      {
        at: "valve",
        pic: "pumpGauge",
        text: {
          de: "Luftdruck prüfen. Der erlaubte Bereich steht auf der Reifenflanke, das Felgen-Maximum auf der Felge (wichtig bei Hookless).",
          en: "Check the pressure. The allowed range is on the tyre sidewall, the rim maximum on the rim (important for hookless).",
        },
      },
      {
        at: "frontWheel",
        pic: "wheelSpin",
        text: {
          de: "Rad langsam drehen und die Lauffläche ansehen, mit der Handy-Lampe.",
          en: "Spin the wheel slowly and look at the tread with the phone light.",
        },
      },
      {
        at: "rearWheel",
        pic: "tireShard",
        text: {
          de: "Glassplitter, Steinchen, Dornen vorsichtig mit Zahnstocher oder kleinem Schraubendreher herauspulen.",
          en: "Carefully pick out glass, stones and thorns with a toothpick or small screwdriver.",
        },
      },
      {
        at: "frontWheel",
        pic: "sidewall",
        mark: "bad",
        text: {
          de: "Flanke prüfen: Risse, Beulen, poröses Gummi oder sichtbare Fäden = Reifen tauschen.",
          en: "Check the sidewall: cracks, bulges, perished rubber or visible threads = replace the tyre.",
        },
      },
      {
        at: "rearWheel",
        pic: "tireWear",
        text: {
          de: "Verschleiß: Sind die kleinen Löcher (Verschleißanzeiger) weg, die Mitte flach oder die Stollen rund, tauschen.",
          en: "Wear: if the little holes (wear indicators) are gone, the centre is flat or the knobs are rounded, replace.",
        },
      },
      {
        at: "frontWheel",
        pic: "tireSeat",
        text: {
          de: "Die feine Linie am Reifenrand muss rundum gleich weit über der Felge sitzen.",
          en: "The thin line near the bead must sit evenly above the rim all the way round.",
        },
      },
    ],
    replace: [
      {
        de: "Tauschen bei sichtbarem Gewebe, Beule, Schnitt durchs Gewebe oder porösem Gummi.",
        en: "Replace if the casing shows, there's a bulge, a cut through the casing, or the rubber has perished.",
      },
      { de: "Hinten verschleißt ein Reifen etwa doppelt so schnell wie vorn.", en: "A rear tyre wears roughly twice as fast as a front." },
    ],
  },

  tubeless_service: {
    minutes: 15,
    level: 2,
    tools: [T.sealant, T.pliers, T.valveTool, T.zipTie, T.pump, T.tireLever, T.rag, T.gloves],
    steps: [
      {
        at: "valve",
        pic: "valveDown",
        text: {
          de: "Rad so drehen, dass das Ventil auf 4 oder 8 Uhr steht (die Milch sammelt sich unten). Luft ablassen.",
          en: "Turn the wheel so the valve is at 4 or 8 o'clock (sealant pools at the bottom). Let the air out.",
        },
      },
      {
        at: "valve",
        pic: "valveCore",
        kit: "home",
        text: {
          de: "Ventileinsatz herausdrehen. Viele Ventilkappen haben dafür einen Schlitz, sonst vorsichtig mit der Zange.",
          en: "Unscrew the valve core. Many valve caps have a slot for it, otherwise carefully with pliers.",
        },
      },
      {
        at: "valve",
        pic: "valveCore",
        kit: "pro",
        text: { de: "Ventileinsatz mit dem Ventileinsatz-Dreher herausdrehen.", en: "Remove the valve core with a valve core tool." },
      },
      {
        at: "valve",
        pic: "zipDip",
        kit: "home",
        text: {
          de: "Kabelbinder durchs Ventil stecken und wieder herausziehen. Nass = noch Milch drin. Trocken = nachfüllen.",
          en: "Push a zip tie through the valve and pull it out. Wet = sealant left. Dry = top up.",
        },
      },
      {
        at: "frontWheel",
        pic: "zipDip",
        kit: "pro",
        text: {
          de: "Oder Reifen an einer Stelle abheben und reinschauen. Eingetrocknete Gummiklumpen herausnehmen.",
          en: "Or lift the tyre off in one spot and look inside. Remove dried rubber lumps.",
        },
      },
      {
        at: "valve",
        pic: "sealantIn",
        text: {
          de: "Milch schütteln und einfüllen, grob: Rennrad 20–30 ml, Gravel 40–60 ml, MTB 60–100 ml je Reifen. Menge laut Flasche.",
          en: "Shake and add sealant, roughly: road 20–30 ml, gravel 40–60 ml, MTB 60–100 ml per tyre. See the bottle.",
        },
      },
      {
        at: "valve",
        pic: "pumpGauge",
        text: {
          de: "Ventileinsatz wieder rein, aufpumpen. Verklebten Einsatz vorher mit Wasser abspülen.",
          en: "Refit the valve core and pump up. Rinse a sticky core with water first.",
        },
      },
      {
        at: "frontWheel",
        pic: "shakeSpread",
        mark: "ok",
        text: {
          de: "Rad drehen und kippen, damit sich die Milch verteilt. Kurz fahren. Druck am nächsten Tag prüfen.",
          en: "Spin and tilt the wheel so the sealant spreads. Ride briefly. Check the pressure the next day.",
        },
      },
    ],
    replace: [
      {
        de: "Alle 2–6 Monate nachfüllen, bei Hitze öfter. Plötzlicher Druckverlust: sofort prüfen.",
        en: "Top up every 2–6 months, more often in hot weather. Sudden pressure loss: check at once.",
      },
    ],
  },

  cassette_check: {
    minutes: 10,
    level: 1,
    tools: [T.rag, T.brush, T.flashlight, T.cassetteTool, T.torque],
    steps: [
      {
        at: "cassette",
        pic: "chainWash",
        text: { de: "Kassette sauber machen, damit du die Zähne sehen kannst.", en: "Clean the cassette so you can see the teeth." },
      },
      {
        at: "cassette",
        pic: "cogWear",
        mark: "bad",
        text: {
          de: "Zähne der meistgefahrenen Ritzel ansehen: Spitz wie Haifischflossen oder hakenförmig = verschlissen.",
          en: "Look at the teeth of your most-used cogs: pointed like shark fins or hooked = worn.",
        },
      },
      {
        at: "ride",
        pic: "chainSkip",
        mark: "bad",
        text: {
          de: "Bester Test: Springt eine neue Kette unter Last (Anfahren, bergauf) auf einzelnen Ritzeln, ist die Kassette fällig.",
          en: "Best test: if a new chain skips under load (pulling away, uphill) on some cogs, the cassette is due.",
        },
      },
      {
        at: "bench",
        pic: "cassetteTool",
        kit: "pro",
        text: {
          de: "Tausch: Kettenpeitsche hält, Abzieher löst den Verschlussring gegen den Uhrzeigersinn. Neu: Ring mit dem aufgedruckten Drehmoment (meist 40 Nm).",
          en: "Swap: chain whip holds, lockring tool turns anticlockwise. New one: tighten the lockring to the printed torque (usually 40 Nm).",
        },
      },
    ],
    replace: [
      {
        de: "War die Kette über 0,75 % gelängt, ist die Kassette meist mit verschlissen.",
        en: "If the chain was worn past 0.75 %, the cassette is usually worn too.",
      },
    ],
    workshop: {
      de: "Ohne Kassettenabzieher und Kettenpeitsche (zusammen ca. 15–25 €) geht der Tausch nicht: dann Werkstatt.",
      en: "Without a lockring tool and chain whip (about €15–25 together) you can't swap it: bike shop.",
    },
  },

  chainrings_check: {
    minutes: 5,
    level: 1,
    tools: [T.rag, T.flashlight, T.allen, T.torque],
    steps: [
      {
        at: "crank",
        pic: "cogWear",
        mark: "bad",
        text: {
          de: "Zähne ansehen: Haifischflossen-Form, Haken, verbogene oder abgebrochene Zähne = tauschen.",
          en: "Look at the teeth: shark-fin shape, hooks, bent or broken teeth = replace.",
        },
      },
      {
        at: "ride",
        pic: "chainSkip",
        text: {
          de: "Rutscht oder springt eine neue Kette auf dem Blatt, ist es verschlissen.",
          en: "If a new chain slips or skips on the ring, it's worn.",
        },
      },
      {
        at: "crank",
        pic: "chainringBolts",
        kit: "home",
        text: {
          de: "Kettenblattschrauben mit dem Inbus prüfen: nur nachziehen, wenn locker, mit kurzem Hebel und Gefühl.",
          en: "Check the chainring bolts with an Allen key: only snug them if loose, short end, gentle.",
        },
      },
      {
        at: "crank",
        pic: "torque",
        kit: "pro",
        text: {
          de: "Kettenblattschrauben mit Drehmomentschlüssel auf den Wert des Herstellers (oft 8–12 Nm).",
          en: "Torque the chainring bolts to the manufacturer's value (often 8–12 Nm).",
        },
      },
    ],
    replace: [
      { de: "Kettenblätter halten meist mehrere Ketten und Kassetten.", en: "Chainrings usually outlast several chains and cassettes." },
    ],
  },

  cables_check: {
    minutes: 10,
    level: 1,
    tools: [T.flashlight, T.oil, T.rag, T.allen, T.cableCutter],
    steps: [
      {
        at: "bars",
        pic: "shiftGears",
        text: {
          de: "Durchschalten: Schaltet es träge, springt verzögert oder kommt der Hebel schlecht zurück, reibt oder dehnt sich der Zug.",
          en: "Shift through: if it's sluggish, late or the lever returns poorly, the cable is dragging or stretched.",
        },
      },
      {
        at: "bars",
        pic: "cableFray",
        mark: "bad",
        text: {
          de: "Am Hebel und an der Klemmschraube nach ausgefransten Litzen schauen. Ausgefranst = sofort tauschen, beim Bremszug erst recht.",
          en: "Look for frayed strands at the lever and clamp bolt. Frayed = replace at once, especially brake cables.",
        },
      },
      {
        at: "frame",
        pic: "housingKink",
        mark: "bad",
        text: {
          de: "Außenhüllen auf Knicke, Risse und Rost an den Enden prüfen.",
          en: "Check outer housings for kinks, cracks and rust at the ends.",
        },
      },
      {
        at: "frame",
        pic: "cableOil",
        text: {
          de: "Freiliegende Zugstücke abwischen und einen Hauch Öl auf den Zug.",
          en: "Wipe exposed bits of cable and put a trace of oil on them.",
        },
      },
      {
        at: "bars",
        pic: "barrelAdjust",
        text: {
          de: "Neuer Zug längt sich anfangs: nach ca. 100 km an der Einstellschraube (am Schaltwerk/Hebel) von Hand nachstellen.",
          en: "New cables stretch at first: after about 100 km re-tension them by hand at the barrel adjuster.",
        },
      },
      {
        at: "frame",
        pic: "electric",
        text: {
          de: "Elektronische Schaltung: Akku laden, Stecker fest. Hydraulische Bremse: Leitung auf Knicke und Tropfen prüfen.",
          en: "Electronic shifting: charge the battery, check plugs are seated. Hydraulic brakes: check hoses for kinks and drips.",
        },
      },
    ],
  },

  brake_fluid_service: {
    minutes: 45,
    level: 3,
    tools: [T.bleedKit, T.bleedBlock, T.gloves, T.rag, T.spirit, T.allen, T.notebook],
    steps: [
      {
        at: "bars",
        pic: "leverPull",
        mark: "warn",
        text: {
          de: "Test: Hebel ziehen. Weich, schwammig, wandernder Druckpunkt oder bis zum Lenker = Entlüften nötig. Bis dahin nicht fahren.",
          en: "Test: pull the lever. Soft, spongy, wandering bite or reaching the bar = needs a bleed. Don't ride until then.",
        },
      },
      {
        at: "frontBrake",
        pic: "leak",
        text: {
          de: "Am Sattel und an den Anschlüssen nach Tropfen suchen. Undicht: Werkstatt.",
          en: "Look for drips at the caliper and fittings. Leaking: bike shop.",
        },
      },
      {
        at: "bars",
        pic: "fluidLabel",
        mark: "warn",
        text: {
          de: "Richtige Flüssigkeit: steht auf Hebel oder Sattel. Shimano, Magura, Tektro meist Mineralöl; SRAM, Hayes, Formula meist DOT. Nie mischen.",
          en: "Right fluid: it's printed on the lever or caliper. Shimano, Magura, Tektro usually mineral oil; SRAM, Hayes, Formula usually DOT. Never mix.",
        },
      },
      {
        at: "frontBrake",
        pic: "padRemove",
        text: {
          de: "Handschuhe an. Laufrad und Beläge raus, Entlüftungsklotz in den Sattel. DOT greift Lack an: sofort abwischen.",
          en: "Gloves on. Remove wheel and pads, put the bleed block in the caliper. DOT attacks paint: wipe it off at once.",
        },
      },
      {
        at: "bars",
        pic: "bleed",
        text: {
          de: "Hebel waagerecht. Mit dem Kit frische Flüssigkeit von unten (Sattel) nach oben (Hebel) drücken, bis keine Blasen mehr kommen.",
          en: "Lever level. Use the kit to push fresh fluid from the caliper up to the lever until no more bubbles appear.",
        },
      },
      {
        at: "frontBrake",
        pic: "spirit",
        text: {
          de: "Alles verschließen, sauber abwischen, Beläge rein. Druckpunkt prüfen, dann einbremsen.",
          en: "Close everything, wipe clean, refit pads. Check the lever feel, then bed in.",
        },
      },
    ],
    replace: [
      { de: "Etwa einmal im Jahr, oder sofort bei weichem Druckpunkt.", en: "About once a year, or at once if the lever goes soft." },
    ],
    workshop: {
      de: "Ohne passendes Entlüftungs-Kit geht es nicht. Beim ersten Mal lieber in der Werkstatt machen oder zeigen lassen.",
      en: "It can't be done without the right bleed kit. The first time, better have a shop do it or show you.",
    },
  },

  fork_service: {
    minutes: 15,
    level: 2,
    tools: [T.rag, T.shockPump, T.zipTie, T.flashlight, T.notebook],
    steps: [
      {
        at: "fork",
        pic: "forkWipe",
        text: {
          de: "Nach jeder Fahrt: Standrohre und Dichtungen mit einem weichen Lappen abwischen.",
          en: "After every ride: wipe the stanchions and seals with a soft rag.",
        },
      },
      {
        at: "fork",
        pic: "forkWipe",
        mark: "bad",
        text: {
          de: "Ölfilm, Kratzer oder Riefen auf den Standrohren? Kratzer lassen Öl raus und Dreck rein: Service.",
          en: "Oil film, scratches or scoring on the stanchions? Scratches let oil out and dirt in: service.",
        },
      },
      {
        at: "fork",
        pic: "forkSag",
        text: {
          de: "Negativfederweg (Sag): Kabelbinder ans Standrohr, vorsichtig draufsetzen, absteigen. Der Abstand zeigt den Sag. Luftdruck laut Tabelle auf der Gabel.",
          en: "Sag: zip tie on the stanchion, sit on carefully, get off. The gap shows the sag. Air pressure as per the chart on the fork.",
        },
      },
      {
        at: "headset",
        pic: "frontRock",
        text: {
          de: "Vorderbremse ziehen, Rad vor und zurück schieben. Klackt es in der Gabel, hat sie Spiel: Service.",
          en: "Hold the front brake and rock the bike. Knocking in the fork means play: service.",
        },
      },
      {
        at: "bench",
        pic: "manual",
        kit: "pro",
        text: {
          de: "Kleiner Service (Tauchrohre, Staubdichtungen, Schmieröl) etwa alle 50 Betriebsstunden laut Hersteller-Anleitung.",
          en: "Lower-leg service (seals, foam rings, bath oil) about every 50 hours as per the manufacturer's guide.",
        },
      },
    ],
    replace: [
      {
        de: "Großer Service (Dämpfung, Luftkammer) etwa alle 100–200 Stunden oder einmal im Jahr.",
        en: "Full service (damper, air spring) about every 100–200 hours or once a year.",
      },
    ],
    workshop: {
      de: "Den großen Service macht besser die Werkstatt oder der Hersteller-Service.",
      en: "Leave the full service to a shop or the manufacturer's service centre.",
    },
  },

  bearings_check: {
    minutes: 10,
    level: 1,
    tools: [T.allen, T.torque, T.rag],
    steps: [
      {
        at: "headset",
        pic: "frontRock",
        text: {
          de: "Steuersatz: Vorderbremse ziehen, Hand oben an den Steuersatz, Rad vor und zurück schieben. Klacken = Spiel.",
          en: "Headset: hold the front brake, hand on the top of the headset, rock the bike. Knocking = play.",
        },
      },
      {
        at: "bars",
        pic: "barTurn",
        text: {
          de: "Vorderrad anheben, Lenker langsam drehen. Rau, hakelig oder rastet in der Mitte ein = Lager defekt.",
          en: "Lift the front wheel and turn the bars slowly. Rough, notchy or clicking into the centre = worn bearing.",
        },
      },
      {
        at: "crank",
        pic: "crankWiggle",
        text: {
          de: "Tretlager: Kurbel seitlich zum Rahmen hin und weg ziehen. Spiel? Kette abnehmen und Kurbel drehen: läuft es rau?",
          en: "Bottom bracket: pull the crank sideways towards and away from the frame. Play? Drop the chain and spin: rough?",
        },
      },
      {
        at: "rearWheel",
        pic: "hubWobble",
        text: {
          de: "Naben: Laufrad oben fassen und seitlich wackeln. Spiel? Drehen lassen: rauscht oder knirscht es?",
          en: "Hubs: grab the wheel at the top and wiggle it sideways. Play? Spin it: does it grind or rumble?",
        },
      },
      {
        at: "none",
        pic: "listen",
        text: {
          de: "Knarzen ist oft gar nicht das Lager: zuerst Pedale, Sattelstütze, Steckachsen und Kettenblattschrauben prüfen.",
          en: "Creaks are often not the bearing: first check pedals, seatpost, thru-axles and chainring bolts.",
        },
      },
      {
        at: "headset",
        pic: "boltTurn",
        text: {
          de: "Steuersatz-Spiel: Vorbauklemmung lösen, obere Schraube leicht nachziehen bis das Spiel weg ist, Vorbau ausrichten, Klemmung fest.",
          en: "Headset play: loosen the stem clamp bolts, snug the top cap until the play is gone, align the stem, tighten the clamp.",
        },
      },
      {
        at: "headset",
        pic: "torque",
        kit: "pro",
        text: {
          de: "Vorbauschrauben mit dem aufgedruckten Drehmoment (oft 4–6 Nm), bei Carbon genau einhalten.",
          en: "Torque the stem bolts to the printed value (often 4–6 Nm), exactly so on carbon.",
        },
      },
    ],
    workshop: {
      de: "Lager tauschen braucht Einpresswerkzeug: Werkstatt.",
      en: "Replacing bearings needs press tools: bike shop.",
    },
  },

  bike_inspect: {
    minutes: 60,
    level: 2,
    tools: [T.soap, T.bucket, T.brush, T.rag, T.flashlight, T.allen, T.torque, T.pump, T.oil, T.wax],
    steps: [
      {
        at: "frame",
        pic: "wash",
        text: {
          de: "Rad waschen: Eimer, Spülmittel, Bürste. Kein Hochdruckreiniger auf Lager und Dichtungen.",
          en: "Wash the bike: bucket, soap, brush. No pressure washer on bearings and seals.",
        },
      },
      {
        at: "frame",
        pic: "frameCrack",
        mark: "bad",
        text: {
          de: "Rahmen und Gabel absuchen, vor allem an Steuerrohr, Tretlager und Sattelrohr: Risse, Dellen, Lackrisse = nicht mehr fahren, prüfen lassen.",
          en: "Inspect frame and fork, especially head tube, bottom bracket and seat tube: cracks, dents, paint cracks = stop riding, get it checked.",
        },
      },
      {
        at: "frontWheel",
        pic: "axle",
        text: {
          de: "Steckachsen und Schnellspanner: fest und richtig geschlossen?",
          en: "Thru-axles and quick releases: tight and properly closed?",
        },
      },
      {
        at: "rearWheel",
        pic: "spokeSqueeze",
        text: {
          de: "Speichen paarweise zusammendrücken: alle etwa gleich straff? Rad drehen: eiert es an der Bremse?",
          en: "Squeeze spokes in pairs: all roughly equally tight? Spin the wheel: does it wobble at the brake?",
        },
      },
      {
        at: "cassette",
        pic: "hanger",
        text: {
          de: "Von hinten schauen: Schaltwerk und Schaltauge senkrecht unter der Kassette? Schief = Schaltung springt.",
          en: "Look from behind: derailleur and hanger straight below the cassette? Bent = poor shifting.",
        },
      },
      {
        at: "saddle",
        pic: "seatpost",
        text: {
          de: "Sattelstütze herausziehen, säubern, neu fetten (Carbon: Montagepaste statt Fett), Höhe markieren und wieder rein.",
          en: "Pull the seatpost, clean it, re-grease (carbon: carbon paste instead of grease), mark the height, refit.",
        },
      },
      {
        at: "bars",
        pic: "boltTurn",
        kit: "home",
        text: {
          de: "Wichtige Schrauben prüfen (Vorbau, Lenker, Sattel, Bremssattel): nur auf Festsitz, nicht mit Kraft. Kurzes Ende des Inbus nehmen.",
          en: "Check key bolts (stem, bars, saddle, calipers): just for snugness, no force. Use the short end of the Allen key.",
        },
      },
      {
        at: "bars",
        pic: "torque",
        kit: "pro",
        text: {
          de: "Alle Schrauben mit Drehmomentschlüssel auf den aufgedruckten Wert.",
          en: "Torque every bolt to its printed value.",
        },
      },
      {
        at: "bars",
        pic: "light",
        text: {
          de: "Licht, Reflektoren und Klingel prüfen. Lenkerband oder Griffe noch in Ordnung?",
          en: "Check lights, reflectors and bell. Bar tape or grips still OK?",
        },
      },
      {
        at: "none",
        pic: "notebook",
        mark: "ok",
        text: {
          de: "Dann die einzelnen Teile hier in der Werkstatt durchgehen: Kette, Bremsen, Reifen, Züge, Lager.",
          en: "Then go through the individual parts here in the workshop: chain, brakes, tyres, cables, bearings.",
        },
      },
    ],
    workshop: {
      de: "Ohne Drehmomentschlüssel oder bei Carbon-Teilen ist eine Inspektion in der Werkstatt einmal im Jahr eine gute Idee.",
      en: "Without a torque wrench, or with carbon parts, a yearly shop inspection is a good idea.",
    },
  },

  custom_check: {
    minutes: 10,
    level: 1,
    tools: [T.flashlight, T.rag, T.allen, T.notebook],
    steps: [
      {
        at: "bench",
        pic: "manual",
        text: {
          de: "Anleitung des Herstellers suchen (oft als PDF auf der Hersteller-Seite). Dort stehen Intervalle und Grenzwerte.",
          en: "Find the manufacturer's manual (often a PDF on their site). It lists intervals and limits.",
        },
      },
      {
        at: "frame",
        pic: "eyeCheck",
        text: { de: "Ansehen: Risse, Verschleiß, Rost, Lockeres?", en: "Look: cracks, wear, rust, anything loose?" },
      },
      {
        at: "frame",
        pic: "boltTurn",
        text: { de: "Befestigung prüfen, Funktion testen.", en: "Check the mounting, test that it works." },
      },
      {
        at: "none",
        pic: "notebook",
        text: {
          de: "Was dir auffällt, beim Eintragen als Notiz festhalten. So siehst du später, wie es sich entwickelt.",
          en: "Note anything you spot when you log it. That way you can see later how it develops.",
        },
      },
    ],
  },
};

export function guideFor(kind: string, task: string): WorkshopGuide | null {
  return WORKSHOP_GUIDES[`${kind}_${task}`] ?? null;
}

export function guideLang(lang: string): GuideLang {
  return lang === "de" ? "de" : "en";
}

/** Schritte für Werkzeug-Art und Kettenschmierung (NULL = wie Öl, wie im Server). */
export function visibleSteps(guide: WorkshopGuide, kit: Kit, lube: ChainLube | null | undefined): GuideStep[] {
  const l = lube ?? "oil";
  return guide.steps.filter((s) => (!s.kit || s.kit === kit) && (!s.lube || s.lube.includes(l)));
}

export function visibleTools(guide: WorkshopGuide, kit: Kit, lube: ChainLube | null | undefined): GuideTool[] {
  const l = lube ?? "oil";
  return guide.tools.filter((x) => (!x.kit || x.kit === kit) && (!x.lube || x.lube.includes(l)));
}

/** Hat die Anleitung überhaupt unterschiedliche Schritte/Werkzeuge je Werkzeug-Art? */
export function hasKitChoice(guide: WorkshopGuide): boolean {
  return guide.steps.some((s) => s.kit) || guide.tools.some((x) => x.kit);
}

// ---------------------------------------------------------------- Kurzbeschreibung je Teil
// Ein Absatz auf der Teil-Seite (über der Anleitung): was das Teil tut und was
// man grob tun sollte. Die genauen Intervalle stehen in den Zahlen darüber.

export const PART_INFO: Record<string, L> = {
  chain: {
    de: "Die Kette überträgt deine Kraft aufs Hinterrad. Sauber und geschmiert läuft sie leise und hält lange. Sie längt sich mit der Zeit; wer rechtzeitig tauscht, schont Kassette und Kettenblätter.",
    en: "The chain transfers your power to the rear wheel. Kept clean and lubed it runs quietly and lasts. It stretches over time; replacing it in time saves the cassette and chainrings.",
  },
  brake_pads: {
    de: "Die Beläge drücken beim Bremsen auf Scheibe oder Felge und nutzen sich dabei ab, bei Nässe und Schotter schneller. Regelmäßig nachsehen: Sind sie zu dünn, bremst Metall auf Metall.",
    en: "Pads press on the rotor or rim when braking and wear away, faster in wet and gravel. Check them regularly: when too thin, it's metal on metal.",
  },
  tires: {
    de: "Reifen sind dein einziger Kontakt zur Straße. Richtiger Luftdruck spart Kraft und Pannen. Hinten nutzt sich der Reifen etwa doppelt so schnell ab wie vorn.",
    en: "Tyres are your only contact with the road. The right pressure saves effort and punctures. The rear wears roughly twice as fast as the front.",
  },
  tubeless: {
    de: "Die Dichtmilch im schlauchlosen Reifen verschließt kleine Löcher sofort. Sie trocknet mit der Zeit ein, deshalb alle paar Monate prüfen und nachfüllen.",
    en: "Sealant inside a tubeless tyre plugs small holes instantly. It dries out over time, so check and top it up every few months.",
  },
  cassette: {
    de: "Die Ritzel hinten. Sie verschleißen langsam mit der Kette. Springt eine neue Kette unter Last, ist die Kassette fällig.",
    en: "The rear sprockets. They wear slowly along with the chain. If a new chain skips under load, the cassette is due.",
  },
  chainrings: {
    de: "Die Zahnräder vorn an der Kurbel. Sie halten meist mehrere Ketten und Kassetten lang. Auf spitze oder hakige Zähne achten.",
    en: "The front gears on the crank. They usually outlast several chains and cassettes. Watch for pointed or hooked teeth.",
  },
  cables: {
    de: "Schalt- und Bremszüge übertragen den Hebelweg. Sie dehnen sich, rosten oder fransen aus; dann schaltet es ungenau. Einmal im Jahr prüfen, ausgefranste Züge sofort tauschen.",
    en: "Gear and brake cables transmit lever movement. They stretch, rust or fray, and shifting gets vague. Check yearly, replace frayed cables at once.",
  },
  brake_fluid: {
    de: "Hydraulische Scheibenbremsen arbeiten mit Öl oder DOT-Flüssigkeit. Sie nimmt mit der Zeit Luft oder Wasser auf, der Druckpunkt wird weich. Etwa einmal im Jahr entlüften.",
    en: "Hydraulic disc brakes use mineral oil or DOT fluid. Over time it takes in air or water and the lever goes soft. Bleed about once a year.",
  },
  fork: {
    de: "Die Federgabel schluckt Stöße. Staub und Schmutz an den Dichtungen schaden ihr; nach jeder Fahrt kurz abwischen. Öl und Dichtungen brauchen regelmäßig Service.",
    en: "The suspension fork soaks up bumps. Dirt on the seals harms it; wipe it after every ride. Oil and seals need regular servicing.",
  },
  bearings: {
    de: "Lager im Steuersatz, Tretlager und in den Naben lassen alles leicht drehen. Spiel, Knacken oder raues Laufen zeigen, dass sie Pflege oder Ersatz brauchen.",
    en: "Bearings in the headset, bottom bracket and hubs keep everything turning smoothly. Play, clicking or roughness means they need care or replacing.",
  },
  bike: {
    de: "Einmal im Jahr das ganze Rad gründlich durchsehen: Rahmen, Schrauben, Laufräder, Schaltung, Licht. So fallen kleine Schäden auf, bevor sie teuer werden.",
    en: "Once a year, go over the whole bike: frame, bolts, wheels, gears, lights. Small problems show up before they get expensive.",
  },
  custom: {
    de: "Ein Teil, das du selbst angelegt hast. Intervall und Grenzwerte findest du in der Anleitung des Herstellers.",
    en: "A part you added yourself. See the manufacturer's manual for intervals and limits.",
  },
};

export function partInfo(kind: string, lang: GuideLang): string {
  return (PART_INFO[kind] ?? PART_INFO.custom)[lang];
}
