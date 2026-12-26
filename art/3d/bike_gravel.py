# Rad-Baukasten für den 3D-Karten-Avatar (components/CharacterRig3D.tsx) — reproduzierbar aus
# Code gebaut, damit das Asset reviewbar bleibt und sich mit anderen Maßen jederzeit neu
# erzeugen lässt (statt einer .blend als einziger Quelle). Der Dateiname ist historisch:
# Das Skript baut alle Rahmen-Familien (FAMILIES: gravel · road · mtb) aus demselben Code,
# build(family="road") usw.; Standard bleibt "gravel".
#
# Ausführen in Blender (Blender-MCP oder Scripting-Tab):
#   p = r"C:\Users\enils\Desktop\Fahrrad RPG\art\3d\bike_gravel.py"
#   exec(compile(open(p, encoding="utf-8").read(), p, "exec"), {"__name__": "__main__"})
# Ein zweiter Lauf ersetzt die Collection SQ_Bike_<Familie> komplett (idempotent); es liegt
# immer nur ein Rad in der Szene, weil alle Familien dieselben Objektnamen tragen.
# Läuft auch headless mit dem PyPI-Paket `bpy` (Python 3.11): bpy.ops.wm.read_factory_settings
# (use_empty=True), dann dieses Skript und export_glb.export_bike().
#
# Koordinaten: Meter, +X = Fahrtrichtung, +Z = oben, +Y = links → Antriebsseite (rechts) = -Y.
# Ursprung = Boden unter dem Tretlager. Der glTF-Export dreht auf Y-up, +X bleibt vorn.
#
# Look (Neubau 18.11.2026, Nutzerwunsch „echt aussehendes Gravelbike, Premium-Schaltung,
# Cockpit … wie Canyon/Cube, ohne Branding“): Carbon-Rahmen mit geformten (nicht runden)
# Rohren, abgesenkten Sitzstreben, konischem Steuerrohr und voll integrierter Leitungs-
# führung; Carbon-Gabel; elektronische Funk-2×12-Gruppe (46/33, 10–36) mit Schaltwerk,
# Umwerfer, Akkus und echter Kette; Hydraulik-Flatmount-Bremsen; Drop-Bar mit Flare,
# Lenkerband, ergonomischen Griffen und Out-Front-Computer; 40-mm-Gravelreifen mit
# Stollenprofil und Tanwall-Flanke. Kein Logo, kein Schriftzug. Cyan (--color-accent-2)
# nur noch als eloxierte Kleinteile — die leuchtenden Neon-Streifen sind raus.
# SQ_Paint ist der Rahmenlack — den färbt die App später je Stall-Rad um.
#
# Gravel: Rahmengeometrie (G), Drehpunkte und alle Anker sind gegenüber dem Vorgänger UNVERÄNDERT:
# Stand-/Fahr-/Schiebe-Posen der Figur (avatar_pose.py, avatar_anim.py) sind auf diese
# Punkte gebacken und passen ohne neuen Export der Figur weiter.
#
# Bewegliche Teile sind eigene Objekte mit Drehpunkt auf ihrer Achse. Ruhelage: alle
# Rotationen 0, rechte Kurbel waagrecht nach vorn.
#   SQ_Bike (Wurzel) ─ SQ_Frame · SQ_Chain · SQ_Wheel_R (dreht um Y)
#                    ─ SQ_Steer (Gabel + Vorbau, Lenkachse) ─ SQ_Wheel_F (dreht um Y)
#                    ─ SQ_Crank (dreht um Y) ─ SQ_Pedal_L/R (gegenläufig → bleiben waagrecht)
# Ankerpunkte für den Fahrer (Empties → benannte Nodes im glTF):
#   SQ_Anchor_Saddle · SQ_Anchor_Pedal_L/R · SQ_Anchor_BB · SQ_Anchor_Grip_L/R_<lenker>
# Rennrad/MTB haben dieselben Namen, aber andere Lagen (Geometrie): die Posen der Figur sind
# bisher nur auf das Gravel gebacken — vor dem Einsatz in der App je Familie neu backen.
#
# Baukasten für den Rad-Editor: Für jeden Slot in VARIANTS liegen ALLE Varianten im selben
# glTF, benannt SQ_V_<slot>_<variante>[_<teil>]; die App blendet je Slot genau eine ein
# (show_variants() macht dasselbe in Blender). Varianten hängen am beweglichen Teil, mit dem
# sie sich bewegen (Lenker an SQ_Steer, Bremsscheiben an den Laufrädern). Die Griff-Anker
# gehören zur Lenker-Variante, weil jede Lenkerform die Hände woanders hinsetzt.
# Rein kosmetisch (docs/charakter.md §0): die Wahl ändert nie Physik/Wertung — die hängt am
# Stall-Radtyp (core/constants.py BikeType), nicht am Aussehen.
#
# Budget (Handy/Karte): Standard-Ausstattung ≈ 30k Dreiecke; Ausgabe von build().
# Oberflächen (25.12.2026): prozedurale Normal-Maps (Carbon-Köper, Lenkerband, Reifenprofil,
# Sattelbezug; surfaces()) und gebackene Umgebungsverdeckung als Vertex-Farbe SQ_AO (bake_ao(),
# Cycles, ~10 s). build(ao=False) überspringt das Backen fürs schnelle Arbeiten in Blender;
# show_ao() zeigt die AO in der Blender-Vorschau (vor dem Export wieder aus).

import json
import math

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

TAU = 2 * math.pi
CHAIN_PITCH = 0.0127  # ½ Zoll

# ---------------------------------------------------------------- Rahmen-Familien
# Der Baukasten baut jede Familie aus DEMSELBEN Code — nur die Zahlen unten unterscheiden sich.
# Familie = Stall-Radtyp (core/constants.py BikeType: road · gravel · mtb), d. h. die Physik
# hängt daran, das Aussehen (VARIANTS) nicht. Alle Werte Größe M, typische Herstellerwerte
# ohne Vorbild eines bestimmten Modells, alles in Metern/Grad.
#   wheel_r = 0,311 (622er Felge, Radius) + 1,95 × halbe Reifenbreite (Reifen leicht oval).
# Abgeleitet und in build() ausgegeben (Plausibilitäts-Check): Gabel-Einbaulänge, Vorlauf, Nachlauf.

FAMILIES = {
    "gravel": {
        "label": "Gravel",
        "G": {
            "wheel_r": 0.350,         # 700×40c: 622-mm-Felge + 2×40 mm Reifen ≈ 702 mm Ø
            "bb_drop": 0.070,
            "chainstay": 0.425,
            "wheelbase": 1.040,
            "stack": 0.580,
            "reach": 0.385,
            "head_angle": 71.0,
            "head_len": 0.150,
            "seat_angle": 73.5,
            "seat_len": 0.520,        # Sitzrohr, Mitte Tretlager → Oberkante
            "saddle_h": 0.710,        # Tretlager → Sattel-Oberkante entlang der Sitzrohrachse
            "crank": 0.1725,
            "spacer": 0.035,
            "stem": 0.090,
            "stem_angle": -6.0,
            "rear_hub_half": 0.071,   # 142 mm Steckachse
            "front_hub_half": 0.050,  # 100 mm
        },
        "tire_w": 0.040,
        "rings": (46, 33),
        "cassette": (36, 32, 28, 24, 21, 19, 17, 15, 13, 12, 11, 10),
        "chain_cog": 7,               # 15er — gerade Kettenlinie
        "rd": ((0.004, -0.066), (0.030, -0.142)),   # Schaltwerksrollen oben/unten relativ zur Achse (x, z)
        "fork": "rigid",
        "fork_mounts": True,          # Cargo-Ösen an der Gabel
        "seat_bottle": True,          # zweiter Flaschenhalter am Sitzrohr
        "default": {"bar": "drop", "brake": "disc", "wheel": "deep", "tire": "gravel"},
    },
    "road": {
        "label": "Rennrad",
        # Endurance-Race-Geometrie: kürzer, steiler, tiefer als Gravel; 28 mm Reifen.
        "G": {
            "wheel_r": 0.3385,        # 700×28c
            "bb_drop": 0.072,
            "chainstay": 0.410,
            "wheelbase": 0.995,
            "stack": 0.560,
            "reach": 0.390,
            "head_angle": 73.0,
            "head_len": 0.140,
            "seat_angle": 73.5,
            "seat_len": 0.510,
            "saddle_h": 0.710,
            "crank": 0.1725,
            "spacer": 0.020,
            "stem": 0.100,
            "stem_angle": -6.0,
            "rear_hub_half": 0.071,
            "front_hub_half": 0.050,
        },
        "tire_w": 0.028,
        "rings": (50, 34),
        "cassette": (34, 30, 27, 24, 21, 19, 17, 15, 14, 13, 12, 11),
        "chain_cog": 7,
        "rd": ((0.004, -0.064), (0.028, -0.132)),
        "fork": "rigid",
        "fork_mounts": False,
        "seat_bottle": True,
        "default": {"bar": "drop", "brake": "disc", "wheel": "deep", "tire": "slick"},
    },
    "mtb": {
        "label": "MTB Hardtail",
        # 29er-Trail-Hardtail: flacher Lenkwinkel, langer Reach, kurzer Vorbau, 120-mm-Federgabel,
        # 1×12 mit großer Kassette, 2,3"-Reifen, abfallendes Oberrohr.
        "G": {
            "wheel_r": 0.368,         # 29×2,3" (≈ 58 mm)
            "bb_drop": 0.058,
            "chainstay": 0.435,
            "wheelbase": 1.165,
            "stack": 0.620,
            "reach": 0.440,
            "head_angle": 66.5,
            "head_len": 0.100,
            "seat_angle": 75.5,
            "seat_len": 0.430,
            "saddle_h": 0.710,
            "crank": 0.170,
            "spacer": 0.015,
            "stem": 0.050,
            "stem_angle": 0.0,
            "rear_hub_half": 0.071,
            "front_hub_half": 0.050,
        },
        "tire_w": 0.058,
        "rings": (32,),
        "cassette": (51, 45, 39, 33, 28, 24, 21, 18, 16, 14, 12, 10),
        "chain_cog": 7,               # 18er
        "rd": ((-0.010, -0.122), (0.022, -0.198)),  # langer Käfig unter der 51er-Kassette
        "fork": "suspension",
        "fork_mounts": False,
        "seat_bottle": False,         # kurzes Sitzrohr: nur ein Halter am Unterrohr
        "default": {"bar": "riser", "brake": "disc", "wheel": "shallow", "tire": "knobby"},
    },
}
FAMILY = "gravel"

# Aktive Familie — die Bau-Funktionen lesen diese Modul-Werte (use_family setzt sie).
G = {}
F = {}
RINGS = ()
CASSETTE = ()
CHAIN_COG = 0
TIRE_W = 0.0
COG_Z0, COG_STEP = -0.0235, 0.00395                           # Y-Lage des größten Ritzels, Abstand
PULLEY_T = 11

VARIANTS = {
    "bar": ("drop", "flat", "riser", "bullhorn"),
    "brake": ("disc", "rim"),
}
VARIANTS["wheel"] = ("deep", "shallow", "classic")   # Carbon-Hochprofil · Alu-Flachprofil · Kastenfelge
VARIANTS["tire"] = ("slick", "gravel", "knobby")
DEFAULT = {}


def use_family(name):
    """Setzt Geometrie, Antrieb und Standard-Ausstattung der Familie als Modul-Werte."""
    global G, F, RINGS, CASSETTE, CHAIN_COG, TIRE_W, DEFAULT, CHAIN_Y
    F = FAMILIES[name]
    G = dict(F["G"])
    RINGS, CASSETTE, CHAIN_COG = F["rings"], F["cassette"], F["chain_cog"]
    TIRE_W = F["tire_w"]
    DEFAULT = dict(F["default"])
    CHAIN_Y = 0.0   # Y-Lage der Kette — use_family() setzt sie
    return F


PIVOTS = {}  # Objektname → Welt-Drehpunkt (Ruhelage), für die Eltern-relative Platzierung


# ---------------------------------------------------------------- Materialien

def _lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _hex(h):
    h = h.lstrip("#")
    return tuple(_lin(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4))


def _socket(node, *names):
    # Über Identifier statt Anzeigename — robust gegen eine lokalisierte Blender-Oberfläche.
    return next((s for s in node.inputs if s.identifier in names or s.name in names), None)


def material(name, color, metallic=0.0, roughness=0.5, emission=0.0, coat=0.0, coat_roughness=0.05):
    """Principled-Material. coat > 0 → Klarlack (glTF KHR_materials_clearcoat, three.js liest es)."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    if not getattr(mat, "use_nodes", True):
        mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    rgb = _hex(color)
    _socket(bsdf, "Base Color").default_value = (*rgb, 1.0)
    _socket(bsdf, "Metallic").default_value = metallic
    _socket(bsdf, "Roughness").default_value = roughness
    em = _socket(bsdf, "Emission Color", "Emission")
    if em is not None:
        em.default_value = (*rgb, 1.0) if emission else (0.0, 0.0, 0.0, 1.0)
    st = _socket(bsdf, "Emission Strength")
    if st is not None:
        st.default_value = emission
    # Klarlack nur, wo gewollt: jedes Material mit KHR_materials_clearcoat wird in three.js
    # zum teureren MeshPhysicalMaterial.
    cw = _socket(bsdf, "Coat Weight", "Clearcoat")
    if cw is not None:
        cw.default_value = coat
    cr = _socket(bsdf, "Coat Roughness", "Clearcoat Roughness")
    if cr is not None and coat > 0:
        cr.default_value = coat_roughness
    mat.use_backface_culling = True   # glTF doubleSided = false: halbiert die Pixelarbeit
    mat.diffuse_color = (*rgb, 1.0)
    return mat


# Zwei Looks desselben Modells (gleiche Geometrie, Anker, Varianten):
#   "real" → bike/gravel.glb       Salbei-Metallic, Tanwall, dezente Felgengrafik (Standard in der App)
#   "neon" → bike/gravel_neon.glb  mattschwarz mit leuchtenden Cyan-Streifen auf Rahmen, Gabel und
#                                  Felgen, schwarze Reifen — der bisherige SaddleQuest-Look
# Umschalten: STYLE setzen bzw. build(style="neon"), danach export_glb.export_bike(m, "gravel_neon").
STYLES = ("real", "neon")
STYLE = "real"


def materials(style="real"):
    M = {
        # Rahmen/Gabel: Metallic-Lack „Salbei“ unter Klarlack — Rahmenfarbe der Stall-Räder
        "paint": material("SQ_Paint", "#5d6b5a", 0.45, 0.42, coat=1.0, coat_roughness=0.06),
        "carbon": material("SQ_Carbon", "#16171a", 0.15, 0.32, coat=0.6, coat_roughness=0.12),
        "black": material("SQ_Black", "#16171b", 0.45, 0.42),          # eloxiert/lackierte Anbauteile
        "rubber": material("SQ_Rubber", "#151515", 0.0, 0.88),
        "tire": material("SQ_Tire", "#1e1e1f", 0.0, 0.70),             # Lauffläche (eigene Normal-Map)
        "tan": material("SQ_Tanwall", "#a8845a", 0.0, 0.80),            # Gumwall-Reifenflanke
        "tape": material("SQ_Tape", "#1b1c1f", 0.0, 0.78),
        "hood": material("SQ_Hood", "#1e1f22", 0.0, 0.70),
        "leather": material("SQ_Saddle", "#1a1b1d", 0.0, 0.55),
        "alloy": material("SQ_Alloy", "#b4b9c0", 1.0, 0.34),            # poliertes Alu/Stahl
        "metal": material("SQ_Metal", "#6a6e76", 0.9, 0.40),            # Kette, Schrauben
        "accent": material("SQ_Accent", "#1aa9d6", 0.85, 0.30),        # Cyan-eloxierte Kleinteile
        "decal": material("SQ_Decal", "#4d5259", 0.3, 0.40),           # dezente Felgen-Grafik
        "screen": material("SQ_Screen", "#0e1724", 0.0, 0.12, emission=0.35),
        "neon": material("SQ_Neon", "#34d9ff", 0.0, 0.40, emission=2.5),  # Status-LEDs
        "bottle": material("SQ_Bottle", "#3b4048", 0.0, 0.45),
        "stanchion": material("SQ_Stanchion", "#2b2c31", 0.85, 0.16),  # beschichtete Federgabel-Standrohre
    }
    if style == "neon":
        M["paint"] = material("SQ_Paint", "#1b1d22", 0.35, 0.38, coat=0.5, coat_roughness=0.25)
        M["tan"] = M["tire"]            # schwarze Reifenflanke
        M["decal"] = M["neon"]          # Felgen-Bögen leuchten
    return M


# ---------------------------------------------------------------- Oberflächen (Normal-Maps)
# Feine Struktur, die als Geometrie zu teuer wäre: Carbon-Köperbindung, Lenkerband-Wicklung,
# Reifenprofil/-flanke und Sattelbezug. Alles prozedural aus Code (numpy) erzeugt, kachelbar,
# als Normal-Map ins GLB gepackt (glTF normalTexture + KHR_texture_transform für die Kachelung).
# Die UVs dafür schreiben loft()/lathe() in Metern (UV_QUANT), der Sattel eigene (build_saddle).

TEX = 256  # px je Kachel (Normal-Maps)
TEX_R = 128  # px je Kachel der Rauheits-Karten (weiches Rauschen braucht weniger, spart ~0,25 MB je Rad)


def _noise(n, scale, seed):
    """Kachelbare Rausch-Fläche (FFT-gefiltert), Werte ≈ −1…1; scale = Strukturgröße in px."""
    rng = np.random.default_rng(seed)
    f = np.fft.fft2(rng.standard_normal((n, n)))
    k = np.fft.fftfreq(n)[:, None] ** 2 + np.fft.fftfreq(n)[None, :] ** 2
    out = np.real(np.fft.ifft2(f * np.exp(-k * (scale * math.pi) ** 2)))
    return out / (np.abs(out).max() or 1.0)


def _grid(n):
    y, x = np.mgrid[0:n, 0:n] / n   # Zeile = V (unten → oben, wie Blender-Bildpixel), Spalte = U
    return x, y


def _smooth(e0, e1, v):
    t = np.clip((v - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def height_carbon(n):
    """2/2-Köper: 4 Faserbündel je Kachel und Richtung, jedes über zwei, unter zwei Bündel."""
    x, y = _grid(n)
    k = 4
    i, j = np.floor(x * k), np.floor(y * k)
    fx, fy = x * k % 1, y * k % 1
    warp_up = ((i + j) % 4) < 2                      # Kette oben, sonst Schuss
    bulge_w = np.sin(np.pi * fx) ** 0.6              # Bündel quer gewölbt
    bulge_f = np.sin(np.pi * fy) ** 0.6
    h = np.where(warp_up, 0.6 + 0.4 * bulge_w * np.sin(np.pi * fy) ** 0.3,
                 0.6 + 0.4 * bulge_f * np.sin(np.pi * fx) ** 0.3)
    fiber = np.where(warp_up, np.sin(fx * k * 2 * np.pi * 6), np.sin(fy * k * 2 * np.pi * 6))  # Einzelfasern
    return h + 0.04 * fiber


def height_tape(n):
    """Lenkerband: Kachel = halbe Windung längs (U) × ganzer Umfang (V); Wicklung schräg mit
    Überlappungskante, darin Perforation und feine Prägung."""
    x, y = _grid(n)
    phase = (2 * x + y) % 1.0                        # 2 Windungen je Kachel-Länge, 1 je Umfang
    h = 0.75 * phase ** 0.7                          # Band läuft unter dem nächsten Wickel aus …
    h = h * (1 - _smooth(0.94, 1.0, phase))          # … und endet an einer weichen Kante
    # Perforation: Punktraster in Bandmitte (in Bandkoordinaten)
    along = (x * 2 - y) * 6 % 1.0
    holes = _smooth(0.12, 0.05, np.hypot(along - 0.5, (phase * 3 % 1.0) - 0.5))
    h -= 0.25 * holes * _smooth(0.15, 0.25, phase) * _smooth(0.85, 0.75, phase)
    return h + 0.05 * _noise(n, 2.0, 7)


def height_tire(n, knobby):
    """Reifen: V = einmal ums Profil (0 = Lauffläche Mitte, 0,25/0,75 Flanken, 0,5 Felge),
    U = 1 cm längs der Lauffläche. Lauffläche: Stollenblöcke mit Lamellen; Flanke: Karkassen-Rippen."""
    x, y = _grid(n)
    d = np.minimum(y, 1 - y)                          # 0 Mitte der Lauffläche … 0,5 Felge
    tread = _smooth(0.20, 0.15, d)
    if knobby:
        cell_u, cell_v = x * 1 % 1.0, (d / 0.05) % 1.0
        block = _smooth(0.42, 0.34, np.maximum(abs(cell_u - 0.5), abs(cell_v - 0.5)))
    else:  # Gravel: feine Rauten, quer versetzt
        row = np.floor(d / 0.035)
        cell_u, cell_v = (x * 2 + 0.5 * row) % 1.0, (d / 0.035) % 1.0
        block = _smooth(0.45, 0.30, abs(cell_u - 0.5) + abs(cell_v - 0.5))
    sipe = _smooth(0.04, 0.0, abs((x * 4) % 1.0 - 0.5)) * block   # Lamelle quer durch den Block
    casing = 0.18 * np.sin(x * 2 * np.pi * 8) * _smooth(0.22, 0.28, d) * _smooth(0.46, 0.40, d)
    bead = 0.3 * _smooth(0.43, 0.45, d) * _smooth(0.49, 0.47, d)
    grain = 0.06 * _noise(n, 1.2, 11)
    return tread * (0.9 * block - 0.35 * sipe) + casing + bead + grain


def height_saddle(n):
    """Sattelbezug: V = 0…1 quer über das Polster, U = 4 cm längs. Narbung, Ziernaht an
    beiden Rändern, leichte Steppung der Mitte."""
    x, y = _grid(n)
    grain = 0.10 * _noise(n, 0.9, 3) + 0.06 * _noise(n, 2.5, 5)
    stitch = np.zeros_like(x)
    for v0 in (0.04, 0.96):
        line = _smooth(0.012, 0.0, abs(y - v0))
        dash = _smooth(0.30, 0.20, abs((x * 8) % 1.0 - 0.5))      # 8 Stiche je 4 cm
        stitch += line * (0.6 * dash - 0.4)                        # Naht leicht eingezogen
    return grain + stitch


def normal_image(name, height, strength):
    """Höhenfeld → Tangentenraum-Normal-Map (OpenGL/glTF: +Y = V aufwärts) als gepacktes Bild."""
    n = height.shape[0]
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 0.5 * strength
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 0.5 * strength
    nrm = np.dstack((-dx, -dy, np.ones_like(dx)))
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    rgba = np.dstack((nrm * 0.5 + 0.5, np.ones((n, n))))
    img = bpy.data.images.get(name)
    if img is not None:
        bpy.data.images.remove(img)
    img = bpy.data.images.new(name, n, n, alpha=False)
    img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(rgba.astype(np.float32).ravel())
    img.pack()
    return img


def attach_normal(mat, img, tile_u, tile_v, strength=1.0):
    """Normal-Map über die UVs (Kachel tile_u × tile_v Meter bzw. UV-Einheiten) einhängen."""
    nt = mat.node_tree
    for nd in [nd for nd in nt.nodes if nd.name.startswith("SQ_N_")]:
        nt.nodes.remove(nd)
    bsdf = next(nd for nd in nt.nodes if nd.type == "BSDF_PRINCIPLED")
    uv = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0 / tile_u, 1.0 / tile_v, 1.0)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.extension = "REPEAT"
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = strength
    for nd, nm_ in ((uv, "UV"), (mp, "Map"), (tex, "Tex"), (nm, "Normal")):
        nd.name = "SQ_N_" + nm_
    nt.links.new(uv.outputs["UV"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], _socket(bsdf, "Normal"))


# Rauheits-Karten: kein Teil glänzt überall gleich. Jede Karte trägt die ECHTE Rauheit im
# G-Kanal (glTF metallicRoughnessTexture, roughnessFactor = 1); der Mittelwert bleibt beim
# Grundwert des Materials, die Karte verteilt nur um ihn herum. B = 1, die Metallizität bleibt
# als metallicFactor am Material: lib/gfx3d.ts setEnvironment entscheidet nach ihm, ob ein
# Material volle Umgebungs-Spiegelung bekommt (stünde sie in der Karte, wäre metalness = 1
# und Gummi/Lack glänzten wie Chrom).

def _remap(v, lo, hi):
    """Feld (beliebiger Bereich) linear auf lo…hi strecken."""
    v0, v1 = float(v.min()), float(v.max())
    return lo + (hi - lo) * (v - v0) / ((v1 - v0) or 1.0)


def rough_paint(n):
    """Lack: Orangenhaut (fein) + Wolken (Polierspuren, Handschmutz)."""
    return 0.55 * _noise(n, 1.5, 21) + _noise(n, 18.0, 22)


def rough_brushed(n):
    """Gebürstetes/gedrehtes Metall: feine Riefen längs U (Rohr-/Drehrichtung) + Flecken."""
    rng = np.random.default_rng(32)
    lines = np.fft.ifft(np.fft.fft(rng.standard_normal(n)) * np.exp(-(np.fft.fftfreq(n) * 3) ** 2)).real
    streak = np.tile(lines[:, None], (1, n))                          # Zeile = V: Riefe läuft längs U
    return 0.7 * streak / (np.abs(streak).max() or 1.0) + 0.6 * _noise(n, 14.0, 33)


def rough_rubber(n):
    """Gummi/Leder: matt mit glatter abgegriffenen Stellen."""
    return _noise(n, 3.0, 41) + 0.8 * _noise(n, 20.0, 42)


def rough_carbon(n):
    """Carbon-Köper: Faserbündel oben glänzender als die Kreuzungen unter dem Lack."""
    return height_carbon(n) + 0.3 * _noise(n, 10.0, 51)


def rough_tire(n, knobby):
    """Reifen: Profilblöcke oben abgefahren (glatter), Rillen und Flanke matt."""
    return -height_tire(n, knobby) + 0.4 * _noise(n, 8.0, 61)


def rough_image(name, field, lo, hi):
    """Rauheitsfeld → glTF-Metallic-Roughness-Bild (R = 1, G = Rauheit lo…hi, B = 1)."""
    n = field.shape[0]
    g = _remap(field, lo, hi)
    rgba = np.dstack((np.ones((n, n)), g, np.ones((n, n)), np.ones((n, n))))
    img = bpy.data.images.get(name)
    if img is not None:
        bpy.data.images.remove(img)
    img = bpy.data.images.new(name, n, n, alpha=False)
    img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(rgba.astype(np.float32).ravel())
    img.pack()
    return img


def attach_rough(mat, img, tile_u, tile_v):
    """Rauheits-Karte über die UVs (Kachel tile_u × tile_v) einhängen."""
    nt = mat.node_tree
    for nd in [nd for nd in nt.nodes if nd.name.startswith("SQ_R_")]:
        nt.nodes.remove(nd)
    bsdf = next(nd for nd in nt.nodes if nd.type == "BSDF_PRINCIPLED")
    uv = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0 / tile_u, 1.0 / tile_v, 1.0)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.extension = "REPEAT"
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    for nd, nm_ in ((uv, "UV"), (mp, "Map"), (tex, "Tex"), (sep, "Sep")):
        nd.name = "SQ_R_" + nm_
    nt.links.new(uv.outputs["UV"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], _socket(bsdf, "Roughness"))


def _base(mat, socket):
    bsdf = next(nd for nd in mat.node_tree.nodes if nd.type == "BSDF_PRINCIPLED")
    return _socket(bsdf, socket).default_value


def tire_profile_len():
    """Umfang des Reifenquerschnitts (circle() in build_wheel_variants) — V-Kachel der Reifen-Map."""
    prof = circle(0.0, TIRE_W / 2, 14)
    return sum(math.hypot(prof[(j + 1) % 14][0] - prof[j][0], prof[(j + 1) % 14][1] - prof[j][1]) for j in range(14))


def surfaces(M):
    """Erzeugt die Oberflächen-Maps und hängt sie an die Materialien (Familie bestimmt Reifen)."""
    knobby = DEFAULT.get("tire") == "knobby"
    carbon = normal_image("SQ_N_Carbon", height_carbon(128), 3.0)
    attach_normal(M["carbon"], carbon, 0.01, 0.01, 0.6)
    attach_normal(M["tape"], normal_image("SQ_N_Tape", height_tape(TEX), 6.0), 0.04, 0.08, 1.0)
    tire = normal_image("SQ_N_Tire", height_tire(TEX, knobby), 10.0)
    for key in ("tire", "tan"):
        attach_normal(M[key], tire, 0.01, tire_profile_len(), 1.6)
    attach_normal(M["leather"], normal_image("SQ_N_Saddle", height_saddle(TEX), 5.0), 0.04, 1.0, 0.8)

    # Rauheit: (Feld, ± um den Grundwert, Kachel U × V in Metern). Spanne nach Augenmaß im
    # Reel-Sinn „hier ölig, dort stumpf“: Lack/Metall eng, Gummi/Leder weiter.
    rough = {
        "paint": (rough_paint(TEX_R), 0.10, 0.12, 0.12),
        "black": (rough_paint(TEX_R), 0.12, 0.10, 0.10),
        "carbon": (rough_carbon(128), 0.10, 0.01, 0.01),
        "alloy": (rough_brushed(TEX_R), 0.14, 0.08, 0.06),
        "metal": (rough_brushed(TEX_R), 0.14, 0.06, 0.04),
        "stanchion": (rough_brushed(TEX_R), 0.08, 0.10, 0.06),
        "rubber": (rough_rubber(TEX_R), 0.10, 0.06, 0.06),
        "hood": (rough_rubber(TEX_R), 0.12, 0.06, 0.06),
        "tape": (rough_rubber(TEX_R), 0.10, 0.08, 0.08),
        "leather": (rough_rubber(TEX_R), 0.14, 0.08, 1.0),
        "tire": (rough_tire(TEX, knobby), 0.14, 0.01, tire_profile_len()),
    }
    if M["tan"] is not M["tire"]:
        rough["tan"] = (rough_rubber(TEX), 0.10, 0.03, tire_profile_len())
    done = set()
    for key, (field, spread, tu, tv) in rough.items():
        mat = M[key]
        if mat.name in done:
            continue
        done.add(mat.name)
        r0 = _base(mat, "Roughness")
        img = rough_image("SQ_R_" + mat.name[3:], field, max(0.04, r0 - spread), min(1.0, r0 + spread))
        attach_rough(mat, img, tu, tv)


def neon_stripe(part, pts, ab, u0, u1, where, mat, width=0.005, t=0.0012):
    """Leuchtstreifen auf einem loft()-Rohr: ab(u) → Halbachsen (seitlich, Normale) des Rohrs.
    where = +1/-1: auf der linken/rechten Flanke; "top": auf der Normalen-Seite (oben)."""
    path = resample(pts, 0.01)
    L = [0.0]
    for a, b in zip(path, path[1:]):
        L.append(L[-1] + (b - a).length)
    sub = [p for p, s in zip(path, L) if u0 <= s / L[-1] <= u1]

    def sec(u, _s):
        a, b = ab(_lerp(u0, u1, u))
        if where == "top":
            cx, cy, hx, hy = 0.0, b + t / 2, width / 2, t / 2
        else:
            cx, cy, hx, hy = where * (a + t / 2), 0.0, t / 2, width / 2
        return [(cx - hx, cy - hy), (cx + hx, cy - hy), (cx + hx, cy + hy), (cx - hx, cy + hy)]
    loft(part, sub, sec, mat)


# ---------------------------------------------------------------- Geometrie-Helfer

class Part:
    """Ein Mesh-Objekt im Aufbau: Geometrie in Weltkoordinaten rein, lokal um `pivot` gespeichert."""

    def __init__(self, name, pivot):
        self.name = name
        self.pivot = Vector(pivot)
        self.bm = bmesh.new()
        self.mats = []

    def local(self, p):
        return Vector(p) - self.pivot

    def index(self, mat):
        if mat not in self.mats:
            self.mats.append(mat)
        return self.mats.index(mat)

    def tag(self, faces, mat):
        idx = self.index(mat)
        for f in faces:
            f.material_index = idx

    def uv(self, face, coords):
        """UV je Ecke (gleiche Reihenfolge wie die Eckpunkte der Fläche). Einheiten: siehe
        loft()/lathe() — die Kachelung der Oberflächen-Texturen (SURFACES) rechnet damit."""
        layer = self.bm.loops.layers.uv.verify()
        for loop, c in zip(face.loops, coords):
            loop[layer].uv = c


def Y(p, y):
    return Vector((p[0], y, p[2]))


def _faces(verts):
    return {f for v in verts for f in v.link_faces}


def _lerp(a, b, t):
    return a + (b - a) * t


def tube(part, p1, p2, r1, r2=None, mat=None, segs=12, caps=True):
    a, b = part.local(p1), part.local(p2)
    d = b - a
    rot = Vector((0.0, 0.0, 1.0)).rotation_difference(d.normalized()).to_matrix().to_4x4()
    ret = bmesh.ops.create_cone(
        part.bm, cap_ends=caps, cap_tris=False, segments=segs,
        radius1=r1, radius2=r1 if r2 is None else r2, depth=d.length,
        matrix=Matrix.Translation((a + b) / 2) @ rot,
    )
    part.tag(_faces(ret["verts"]), mat)


def box(part, center, size, mat, rot=None):
    m = Matrix.Translation(part.local(center)) @ (rot or Matrix.Identity(4)) @ Matrix.Diagonal((*size, 1.0))
    ret = bmesh.ops.create_cube(part.bm, size=1.0, matrix=m)
    part.tag(_faces(ret["verts"]), mat)


def rbox(part, center, size, mat, rot=None, r=None, segs=2):
    """Quader mit gerundeten Kanten (Gussteile, Akkus, Sättel der Bremse …)."""
    m = Matrix.Translation(part.local(center)) @ (rot or Matrix.Identity(4)) @ Matrix.Diagonal((*size, 1.0))
    ret = bmesh.ops.create_cube(part.bm, size=1.0, matrix=m)
    verts = ret["verts"]
    part.tag(_faces(verts), mat)
    edges = list({e for v in verts for e in v.link_edges})
    bmesh.ops.bevel(part.bm, geom=verts + edges, offset=r if r is not None else min(size) * 0.32,
                    segments=segs, affect="EDGES", profile=0.5, clamp_overlap=True,
                    material=part.index(mat))


def rot_to(d, up=(0.0, 0.0, 1.0)):
    """Rotation, die lokal +Z auf d dreht."""
    return Vector(up).rotation_difference(Vector(d).normalized()).to_matrix().to_4x4()


def frame_rot(x_axis, y_axis=(0.0, 1.0, 0.0)):
    """Rotation mit lokal X → x_axis, Y ≈ y_axis (orthonormalisiert)."""
    x = Vector(x_axis).normalized()
    z = x.cross(Vector(y_axis)).normalized()
    y = z.cross(x)
    return Matrix((x, y, z)).transposed().to_4x4()


def superellipse(n, a, b, p=2.0, phase=0.0):
    """Querschnitt (n Punkte): Halbachsen a (seitlich) / b; p = 2 Ellipse, größer = eckiger."""
    pts = []
    for k in range(n):
        t = TAU * k / n + phase
        c, s = math.cos(t), math.sin(t)
        pts.append((a * math.copysign(abs(c) ** (2 / p), c), b * math.copysign(abs(s) ** (2 / p), s)))
    return pts


def taper(a0, b0, a1, b1, p=2.0, n=14, ease=None):
    """Querschnitts-Funktion für loft(): Halbachsen linear (oder per ease(u)) von 0 → 1."""
    def sec(u, _s):
        t = ease(u) if ease else u
        return superellipse(n, _lerp(a0, a1, t), _lerp(b0, b1, t), p)
    return sec


def bez(p0, p1, p2, p3, n):
    P = [Vector(p) for p in (p0, p1, p2, p3)]
    out = []
    for i in range(n):
        t = i / (n - 1)
        u = 1 - t
        out.append(P[0] * u ** 3 + P[1] * 3 * u * u * t + P[2] * 3 * u * t * t + P[3] * t ** 3)
    return out


def resample(pts, step, cyclic=False):
    """Polylinie in gleichmäßigen Abständen neu abtasten (Bogenlänge)."""
    pts = [Vector(p) for p in pts]
    if cyclic:
        pts = pts + [pts[0]]
    seg = [(a, b, (b - a).length) for a, b in zip(pts, pts[1:])]
    total = sum(s[2] for s in seg)
    n = max(2, int(round(total / step)))
    out, k, acc = [], 0, 0.0
    for i in range(n if cyclic else n + 1):
        s = total * i / n
        while k < len(seg) - 1 and acc + seg[k][2] < s:
            acc += seg[k][2]
            k += 1
        a, b, L = seg[k]
        out.append(a.lerp(b, 0.0 if L == 0 else min(1.0, (s - acc) / L)))
    return out


def loft(part, pts, sec, mat, side=(0.0, 1.0, 0.0), caps=True, cyclic=False):
    """Rohr mit beliebigem Querschnitt entlang einer Punktfolge (Parallel-Transport-Rahmen).

    sec(u, s) → Querschnittspunkte (x längs `side`, y längs Normale = Tangente × side);
    u = 0…1 und s = Bogenlänge. mat: Material oder Funktion (Segment-Index i, u) → Material.
    UV: U = Bogenlänge in Metern, V = einmal um den Querschnitt, Umfang auf UV_QUANT gerundet
    (in Metern, damit jede Textur-Kachel, die UV_QUANT teilt, nahtlos herumläuft).
    """
    pts = [Vector(p) for p in pts]
    n = len(pts)
    L = [0.0]
    for a, b in zip(pts, pts[1:]):
        L.append(L[-1] + (b - a).length)
    total = (L[-1] + ((pts[0] - pts[-1]).length if cyclic else 0.0)) or 1.0
    tans = []
    for i in range(n):
        if cyclic:
            a, b = pts[(i - 1) % n], pts[(i + 1) % n]
        else:
            a, b = pts[max(i - 1, 0)], pts[min(i + 1, n - 1)]
        tans.append((b - a).normalized())
    s = Vector(side)
    rings = []
    for i, (p, t) in enumerate(zip(pts, tans)):
        s = s - t * s.dot(t)
        s = s.normalized() if s.length > 1e-9 else Vector(side)
        nrm = t.cross(s)
        rings.append([part.bm.verts.new(part.local(p + s * x + nrm * y)) for x, y in sec(L[i] / total, L[i])])
    m = len(rings[0])
    circ = uv_round(sum((rings[0][j].co - rings[0][(j + 1) % m].co).length for j in range(m)))
    for i in range(n if cyclic else n - 1):
        ra, rb = rings[i], rings[(i + 1) % n]
        mt = mat(i, L[i] / total) if callable(mat) else mat
        u0, u1 = L[i], (L[i + 1] if i + 1 < n else total)
        faces = []
        for j in range(m):
            f = part.bm.faces.new((ra[j], rb[j], rb[(j + 1) % m], ra[(j + 1) % m]))
            v0, v1 = circ * j / m, circ * (j + 1) / m
            part.uv(f, ((u0, v0), (u1, v0), (u1, v1), (u0, v1)))
            faces.append(f)
        part.tag(faces, mt)
    if caps and not cyclic:
        part.tag([part.bm.faces.new(list(reversed(rings[0]))), part.bm.faces.new(rings[-1])],
                 mat(0, 0.0) if callable(mat) else mat)


# Rotationsflächen drehen um die Rad-/Tretlagerachse (Welt-Y). Profil-Punkte (r, z):
# z > 0 = links (+Y), z < 0 = Antriebsseite. Lokal (x, y, z) → Welt (x, z, -y).
# Achtung: ein lathe-/wheel_point-Winkel a liegt in der Seitenansicht bei Weltwinkel −a
# (gegen den Uhrzeigersinn von +X nach +Z gemessen).
AXIS_Y = Matrix.Rotation(math.radians(-90), 4, "X")


def wheel_point(center, r, angle, z=0.0):
    """Weltpunkt in der Radebene um `center` — dieselbe Abbildung wie lathe()."""
    return Vector(center) + Vector((r * math.cos(angle), z, -r * math.sin(angle)))


UV_QUANT = 0.04  # m — alle Kachelgrößen in SURFACES teilen diesen Wert


def uv_round(length):
    return max(UV_QUANT, round(length / UV_QUANT) * UV_QUANT)


def lathe(part, center, profile, mat, segs=40, a0=0.0, a1=TAU, bump=None):
    """bump(i, j) → radialer Zusatz für Segment i / Profilpunkt j (Zähne, Reifenstollen).
    mat: Material oder Funktion j → Material (Fläche zwischen Profilpunkt j und j+1).
    UV: U = Umfang in Metern (auf UV_QUANT gerundet, nahtlos), V = Bogenlänge entlang des Profils."""
    m = Matrix.Translation(part.local(center)) @ AXIS_Y
    full = abs((a1 - a0) - TAU) < 1e-9
    rings = []
    for i in range(segs if full else segs + 1):
        a = a0 + (a1 - a0) * i / segs
        ca, sa = math.cos(a), math.sin(a)
        ring = []
        for j, (r, z) in enumerate(profile):
            rr = r + (bump(i, j) if bump else 0.0)
            ring.append(part.bm.verts.new(m @ Vector((rr * ca, rr * sa, z))))
        rings.append(ring)
    n = len(profile)
    V = [0.0]
    for j in range(n):
        (r0, z0), (r1, z1) = profile[j], profile[(j + 1) % n]
        V.append(V[-1] + math.hypot(r1 - r0, z1 - z0))
    groups = {}
    r_mean = sum(r for r, _ in profile) / n
    circ = uv_round(r_mean * TAU) if full else r_mean * (a1 - a0)
    for i in range(segs):
        ra, rb = rings[i], rings[(i + 1) % len(rings)]
        u0, u1 = circ * i / segs, circ * (i + 1) / segs
        for j in range(n):
            k = (j + 1) % n
            mt = mat(j) if callable(mat) else mat
            f = part.bm.faces.new((ra[j], rb[j], rb[k], ra[k]))
            part.uv(f, ((u0, V[j]), (u1, V[j]), (u1, V[j + 1]), (u0, V[j + 1])))
            groups.setdefault(mt, []).append(f)
    if not full:
        mt = mat(0) if callable(mat) else mat
        groups.setdefault(mt, []).extend([part.bm.faces.new(rings[0]), part.bm.faces.new(list(reversed(rings[-1])))])
    for mt, faces in groups.items():
        part.tag(faces, mt)


def circle(big_r, r, n=10):
    return [(big_r + r * math.cos(TAU * i / n), r * math.sin(TAU * i / n)) for i in range(n)]


def ring(r0, r1, z, t):
    return [(r0, z - t / 2), (r1, z - t / 2), (r1, z + t / 2), (r0, z + t / 2)]


def toothed(part, center, r_in, pitch_r, z, t, teeth, mat, mat_in=None, tip=0.0032):
    """Kettenblatt/Ritzel/Schaltrolle mit Zähnen: Profil-Außenkante pendelt Zahn ↔ Lücke."""
    root = pitch_r - 0.0018
    prof = ring(r_in, root, z, t)

    def bump(i, j):
        if j not in (1, 2):
            return 0.0
        return tip if i % 2 == 0 else 0.0
    lathe(part, center, prof, (lambda j: mat if j == 1 else (mat_in or mat)) if mat_in else mat,
          segs=2 * teeth, bump=bump)


def plate(part, c1, r1, c2, r2, y, t, mat, n=10):
    """Flache Platte (Schaltwerkskäfig) als Hülle zweier Kreise in der XZ-Ebene, Dicke t bei y."""
    c1, c2 = Vector((c1[0], c1[2])), Vector((c2[0], c2[2]))
    d = (c2 - c1)
    L = d.length
    ang = math.atan2(d.y, d.x)
    off = math.acos(max(-1.0, min(1.0, (r1 - r2) / L)))
    outline = []
    for k in range(n + 1):  # um c2 herum
        a = ang - off + (2 * off) * k / n
        outline.append(c2 + Vector((math.cos(a), math.sin(a))) * r2)
    for k in range(n + 1):  # um c1 herum
        a = ang + off + (TAU - 2 * off) * k / n
        outline.append(c1 + Vector((math.cos(a), math.sin(a))) * r1)
    bm = part.bm
    lo = [bm.verts.new(part.local((p.x, y - t / 2, p.y))) for p in outline]
    hi = [bm.verts.new(part.local((p.x, y + t / 2, p.y))) for p in outline]
    faces = [bm.faces.new(lo), bm.faces.new(list(reversed(hi)))]
    m = len(outline)
    for i in range(m):
        k = (i + 1) % m
        faces.append(bm.faces.new((lo[i], lo[k], hi[k], hi[i])))
    part.tag(faces, mat)


def bent_tube(part, coll, points, radius, mat, cyclic=False):
    """Gebogenes Rohr entlang einer Punktfolge (Kurve mit Bevel → Mesh)."""
    cu = bpy.data.curves.new(part.name + "_tmp", "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = 2
    cu.use_fill_caps = not cyclic
    sp = cu.splines.new("POLY")
    sp.points.add(len(points) - 1)
    for pt, p in zip(sp.points, points):
        pt.co = (*part.local(p), 1.0)
    sp.use_cyclic_u = cyclic
    tmp = bpy.data.objects.new(cu.name, cu)
    coll.objects.link(tmp)
    bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(tmp, do_unlink=True)
    bpy.data.curves.remove(cu)
    part.bm.faces.ensure_lookup_table()
    n0 = len(part.bm.faces)
    part.bm.from_mesh(me)
    bpy.data.meshes.remove(me)
    part.bm.faces.ensure_lookup_table()
    part.tag(part.bm.faces[n0:], mat)


# ---------------------------------------------------------------- Objekte

def place(ob, world, parent):
    """Ruhelage ohne Rotationen: lokale Position = Welt-Drehpunkt minus Eltern-Drehpunkt."""
    ob.parent = parent
    ob.location = Vector(world) - (PIVOTS[parent.name] if parent else Vector())
    PIVOTS[ob.name] = Vector(world)


def finish(part, coll, parent):
    bm = part.bm
    # UVs nur behalten, wo eine Oberflächen-Map sie braucht (spart ~8 Byte je Eckpunkt im GLB)
    if not any(m.node_tree.nodes.get("SQ_N_Tex") or m.node_tree.nodes.get("SQ_R_Tex") for m in part.mats) \
            and bm.loops.layers.uv.active:
        bm.loops.layers.uv.remove(bm.loops.layers.uv.active)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new(part.name)
    bm.to_mesh(me)
    bm.free()
    for poly in me.polygons:
        poly.use_smooth = True
    if hasattr(me, "set_sharp_from_angle"):
        me.set_sharp_from_angle(angle=math.radians(40))
    for mat in part.mats:
        me.materials.append(mat)
    ob = bpy.data.objects.new(part.name, me)
    coll.objects.link(ob)
    place(ob, part.pivot, parent)
    return ob


def anchor(name, coll, world, parent):
    ob = bpy.data.objects.new(name, None)
    ob.empty_display_type = "SPHERE"
    ob.empty_display_size = 0.02
    coll.objects.link(ob)
    place(ob, world, parent)
    return ob


def reset_collection(name):
    old = bpy.data.collections.get(name)
    if old is not None:
        for ob in list(old.all_objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.collections.remove(old)
    for me in [m for m in bpy.data.meshes if m.users == 0 and m.name.startswith("SQ_")]:
        bpy.data.meshes.remove(me)
    coll = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(coll)
    return coll


# ---------------------------------------------------------------- Rad-Teile

def geometry_points():
    R = G["wheel_r"]
    bb = Vector((0.0, 0.0, R - G["bb_drop"]))
    ra = Vector((-math.sqrt(G["chainstay"] ** 2 - G["bb_drop"] ** 2), 0.0, R))
    fa = Vector((ra.x + G["wheelbase"], 0.0, R))
    ht_top = Vector((G["reach"], 0.0, bb.z + G["stack"]))
    ha = math.radians(G["head_angle"])
    steer_down = Vector((math.cos(ha), 0.0, -math.sin(ha)))
    sa = math.radians(G["seat_angle"])
    seat_dir = Vector((-math.cos(sa), 0.0, math.sin(sa)))
    stem_base = ht_top - steer_down * (G["spacer"] + 0.02)
    stem_rad = math.radians(90 - G["head_angle"] + G["stem_angle"])
    return {
        "bb": bb, "ra": ra, "fa": fa, "ht_top": ht_top,
        "ht_bot": ht_top + steer_down * G["head_len"],
        "steer_down": steer_down, "seat_dir": seat_dir, "stem_base": stem_base,
        "bar": stem_base + Vector((math.cos(stem_rad), 0.0, math.sin(stem_rad))) * G["stem"],
        "saddle_top": bb + seat_dir * G["saddle_h"],
    }


def cog_z(k):
    return COG_Z0 - k * COG_STEP


def pitch_radius(teeth):
    return CHAIN_PITCH / (2 * math.sin(math.pi / teeth))


CHAIN_Y = 0.0   # Y-Lage der Kette — use_family() setzt sie


def build_saddle(part, top, M):
    """Kurzer Gravel-/Performance-Sattel mit Entlastungskanal, Carbon-Schale und Streben."""
    # (x-Versatz, halbe Breite, Kanaltiefe)
    stations = [(-0.138, 0.050, 0.0), (-0.131, 0.064, 0.0), (-0.117, 0.071, 0.002), (-0.095, 0.071, 0.004),
                (-0.068, 0.063, 0.0045), (-0.040, 0.050, 0.0045), (-0.010, 0.036, 0.004), (0.025, 0.026, 0.003),
                (0.060, 0.021, 0.001), (0.095, 0.018, 0.0), (0.122, 0.015, 0.0), (0.136, 0.009, 0.0)]
    TOP = 9  # die ersten TOP Kanten eines Querschnitts sind Polster, der Rest Schale

    def section(w, dip, x):
        nose_drop = -0.004 * max(0.0, x - 0.06) / 0.08          # Nase leicht abfallend
        tail_up = 0.003 * max(0.0, -x - 0.10) / 0.04            # Heck leicht ansteigend
        zt = 0.011 + nose_drop + tail_up
        top_pts = [(-w, -0.007), (-0.97 * w, 0.003), (-0.85 * w, 0.008), (-0.6 * w, zt - 0.001), (-0.3 * w, zt - dip * 0.6),
                   (0.0, zt - dip), (0.3 * w, zt - dip * 0.6), (0.6 * w, zt - 0.001), (0.85 * w, 0.008), (0.97 * w, 0.003)]
        under = [(w, -0.007), (0.9 * w, -0.012), (0.4 * w, -0.015), (-0.4 * w, -0.015), (-0.9 * w, -0.012)]
        return top_pts + under

    zc = top.z - 0.011
    rings = [[part.bm.verts.new(part.local((top.x + x, y, zc + z))) for y, z in section(w, dip, x)]
             for x, w, dip in stations]
    pad, shell = [], []
    m = len(rings[0])
    for (xa, _w, _d), (xb, _w2, _d2), a, b in zip(stations, stations[1:], rings, rings[1:]):
        for j in range(m):
            k = (j + 1) % m
            f = part.bm.faces.new((a[j], b[j], b[k], a[k]))
            if j < TOP:  # Polster: U längs in Metern, V = 0…1 quer (Nähte an den Rändern, SQ_N_Saddle)
                part.uv(f, ((xa, j / TOP), (xb, j / TOP), (xb, (j + 1) / TOP), (xa, (j + 1) / TOP)))
            (pad if j < TOP else shell).append(f)
    shell.append(part.bm.faces.new(rings[0]))
    shell.append(part.bm.faces.new(list(reversed(rings[-1]))))
    part.tag(pad, M["leather"])
    part.tag(shell, M["carbon"])
    for s in (-1, 1):  # Carbon-Streben (7×9 oval)
        rail = bez((top.x - 0.100, s * 0.032, top.z - 0.020), (top.x - 0.07, s * 0.026, top.z - 0.040),
                   (top.x + 0.05, s * 0.016, top.z - 0.040), (top.x + 0.105, s * 0.010, top.z - 0.020), 10)
        loft(part, rail, taper(0.0035, 0.0045, 0.0035, 0.0045, n=8), M["carbon"])


def build_frame(P, M, coll, root):
    f = Part("SQ_Frame", (0.0, 0.0, 0.0))
    bb, ra, sd, sdir = P["bb"], P["ra"], P["steer_down"], P["seat_dir"]
    paint = M["paint"]
    # Tretlager (T47, breit) + Lagerschalen
    tube(f, Y(bb, -0.043), Y(bb, 0.043), 0.025, mat=paint, segs=20)
    for s in (-1, 1):
        tube(f, Y(bb, s * 0.043), Y(bb, s * 0.0465), 0.0215, mat=M["black"], segs=20)
    st_top = bb + sdir * G["seat_len"]
    # Sitzrohr: unten breit ins Tretlager, oben rund für die Stütze
    loft(f, [bb + sdir * 0.005, bb + sdir * 0.20, bb + sdir * 0.42, st_top],
         lambda u, _s: superellipse(16, _lerp(0.024, 0.0175, min(1, u * 2.2)), _lerp(0.021, 0.0175, min(1, u * 1.6)), 2.3),
         paint)
    # Oberrohr: oben abgeflacht, zum Steuerrohr hin breiter
    tt_a, tt_b = bb + sdir * (G["seat_len"] - 0.025), P["ht_top"] + sd * 0.030
    loft(f, [tt_a, tt_a.lerp(tt_b, 0.5), tt_b], taper(0.0155, 0.0150, 0.0215, 0.0185, p=2.7, n=16), paint)
    if M["style"] == "neon":  # Cyan-Streifen: oben aufs Oberrohr (aus der Karten-Kamera sichtbar)
        neon_stripe(f, [tt_a, tt_b], lambda u: (_lerp(0.0155, 0.0215, u), _lerp(0.0150, 0.0185, u)),
                    0.12, 0.86, "top", M["neon"], width=0.004)
    # Unterrohr: großer, flacher Querschnitt (Steifigkeit), am Tretlager am breitesten
    dt_a, dt_b = bb + Vector((0.010, 0.0, 0.012)), P["ht_bot"] - sd * 0.040
    loft(f, [dt_a, dt_a.lerp(dt_b, 0.3), dt_a.lerp(dt_b, 0.7), dt_b],
         lambda u, _s: superellipse(16, _lerp(0.031, 0.024, u), _lerp(0.022, 0.026, u), 2.6), paint)
    if M["style"] == "neon":  # … und auf beide Unterrohr-Flanken zum Steuerrohr hin
        for side in (-1, 1):
            neon_stripe(f, [dt_a, dt_b], lambda u: (_lerp(0.031, 0.024, u), _lerp(0.022, 0.026, u)),
                        0.60, 0.93, side, M["neon"])
    # Steuerrohr: konisch (1,5" unten → 1⅛" oben), taillierte Silhouette
    ht_a, ht_b = P["ht_top"] - sd * 0.008, P["ht_bot"] + sd * 0.010
    loft(f, resample([ht_a, ht_b], 0.02),
         lambda u, _s: (lambda r: superellipse(18, r, r * 1.08, 2.0))(0.0205 + 0.0065 * u ** 1.8 - 0.0015 * math.sin(math.pi * u)),
         paint, side=(0, 1, 0))
    # Steuersatz-Abdeckung oben (Leitungen laufen voll integriert hier hinein)
    tube(f, P["ht_top"] - sd * 0.010, P["ht_top"] - sd * 0.002, 0.0215, 0.020, mat=M["black"], segs=18)
    # Kettenstreben: aus dem Tretlager breit nach außen (Reifen- und Kettenblattfreiheit);
    # breite Reifen (MTB) drücken die Streben weiter nach außen
    rt = TIRE_W / 2
    cs_mid, cs_rear, ss_mid = max(0.031, rt + 0.011), max(0.050, rt + 0.030), max(0.040, rt + 0.020)
    for s in (-1, 1):
        cs = bez((bb.x - 0.005, s * 0.024, bb.z), (bb.x - 0.08, s * cs_mid, bb.z + 0.008),
                 (ra.x + 0.20, s * cs_rear, ra.z - 0.012), (ra.x + 0.014, s * 0.064, ra.z), 12)
        loft(f, cs, taper(0.0095, 0.0165, 0.0065, 0.0095, p=2.4, n=12), paint)
        # abgesenkte Sitzstreben, leicht nach außen gebogen
        sj = bb + sdir * (G["seat_len"] - 0.095)
        ss = bez(Y(sj, s * 0.013), Y(sj.lerp(ra, 0.30), s * ss_mid), Y(sj.lerp(ra, 0.72), s * 0.061),
                 Y(ra + Vector((0.010, 0.0, 0.014)), s * 0.064), 12)
        loft(f, ss, taper(0.0075, 0.0105, 0.0060, 0.0075, p=2.2, n=12), paint)
        # Ausfallenden (Steckachse 12 mm)
        rbox(f, Y(ra + Vector((0.004, 0.0, 0.004)), s * 0.066), (0.040, 0.009, 0.034), paint)
    # Steckachse hinten: Kopf links (Inbus, Cyan-Ring), rechts Schaltauge
    tube(f, Y(ra, 0.0705), Y(ra, 0.078), 0.0105, 0.0098, mat=M["black"], segs=16)
    tube(f, Y(ra, 0.078), Y(ra, 0.0795), 0.0075, mat=M["accent"], segs=16)
    tube(f, Y(ra, -0.0705), Y(ra, -0.074), 0.0085, mat=M["black"], segs=12)
    # Kettenstrebenschutz (Gummi) auf der Antriebsseite
    cs_r = bez((bb.x - 0.03, -0.026, bb.z + 0.004), (bb.x - 0.10, -0.034, bb.z + 0.012),
               (ra.x + 0.22, -0.049, ra.z - 0.004), (ra.x + 0.12, -0.056, ra.z - 0.002), 8)
    loft(f, [p + Vector((0.0, 0.0, 0.0105)) for p in cs_r], taper(0.0085, 0.0035, 0.0065, 0.0030, p=3, n=8), M["rubber"])
    # Integrierte Sattelklemme (Keil von hinten ins Oberrohr) + Sattelstütze (Carbon, D-Form)
    rbox(f, tt_a + Vector((-0.016, 0.0, 0.018)), (0.018, 0.020, 0.012), M["black"], rot=frame_rot(tt_b - tt_a))
    tube(f, tt_a + Vector((-0.024, 0.0, 0.019)), tt_a + Vector((-0.026, 0.0, 0.020)), 0.003, mat=M["metal"], segs=6)
    post_a, post_b = st_top - sdir * 0.02, P["saddle_top"] - sdir * 0.036
    loft(f, [post_a, post_b], taper(0.0136, 0.0136, 0.0136, 0.0136, p=2.6, n=14), M["carbon"])
    # Stützenkopf (Zwei-Schrauben-Klemmung)
    st = P["saddle_top"]
    rbox(f, (st.x - 0.005, 0.0, st.z - 0.033), (0.050, 0.030, 0.012), M["black"])
    for dx in (-0.018, 0.012):
        tube(f, (st.x + dx, 0.0, st.z - 0.044), (st.x + dx, 0.0, st.z - 0.036), 0.0035, mat=M["metal"], segs=6)
    build_saddle(f, st, M)
    # Flaschenhalter-Ösen + Halter (Unterrohr oben, Sitzrohr vorn)
    bottle_cage(f, dt_a.lerp(dt_b, 0.22), dt_a.lerp(dt_b, 0.62), 0.026, M)
    if F["seat_bottle"]:
        bottle_cage(f, bb + sdir * 0.205, bb + sdir * (G["seat_len"] - 0.075), -0.019, M)
    ob = finish(f, coll, root)
    anchor("SQ_Anchor_Saddle", coll, (st.x - 0.075, 0.0, st.z), ob)   # Sitzknochen-Auflage
    return ob


def bottle_cage(part, a, b, off, M):
    """Schmaler Flaschenhalter aus Carbon/Draht auf dem Rohr a→b, Abstand off längs Rohr-Normale
    (Normale = Tangente × Y; > 0 oben am Unterrohr, < 0 vorn am Sitzrohr)."""
    t = (b - a).normalized()
    nrm = t.cross(Vector((0.0, 1.0, 0.0))).normalized() * (1 if off > 0 else -1)
    base = abs(off)
    L = (b - a).length
    for s in (-1, 1):
        rail = [a + nrm * (base + 0.004) + Vector((0, s * 0.006, 0)),
                a + t * 0.03 + nrm * (base + 0.020) + Vector((0, s * 0.031, 0)),
                a + t * (L * 0.55) + nrm * (base + 0.030) + Vector((0, s * 0.036, 0)),
                a + t * (L - 0.02) + nrm * (base + 0.024) + Vector((0, s * 0.030, 0)),
                b + nrm * (base + 0.010) + Vector((0, s * 0.008, 0))]
        loft(part, resample(rail, 0.012), taper(0.0026, 0.0018, 0.0026, 0.0018, n=6), M["black"])
    loft(part, [a + nrm * (base + 0.004) + Vector((0, -0.006, 0)), a - t * 0.010 + nrm * (base + 0.020),
                a + nrm * (base + 0.004) + Vector((0, 0.006, 0))], taper(0.003, 0.002, 0.003, 0.002, n=6), M["black"])
    for p in (a.lerp(b, 0.25), a.lerp(b, 0.75)):  # Schrauben
        tube(part, p + nrm * (base - 0.002), p + nrm * (base + 0.004), 0.003, mat=M["metal"], segs=6)
    # Trinkflasche im Halter — ohne sie liest sich der dünne Halter wie lose Kabel (Feedback 18.11.)
    axis_a = a + t * 0.012 + nrm * (base + 0.041)
    blen = min(0.21, L - 0.02)

    def bottle(u, _s):
        x = u * blen
        if x > blen - 0.030:                       # Schulter → Hals
            r = _lerp(0.037, 0.016, min(1.0, (x - (blen - 0.030)) / 0.022))
        else:
            r = 0.037 - 0.0015 * math.sin(math.pi * x / 0.06) * (0.035 < x < 0.095)   # Griffmulde
        return superellipse(16, r, r, 2.0)
    pts = [axis_a + t * (blen * k / 14) for k in range(15)]
    loft(part, pts, bottle, M["bottle"])
    cap0 = axis_a + t * blen
    tube(part, cap0 - t * 0.002, cap0 + t * 0.016, 0.0165, 0.015, mat=M["black"], segs=14)   # Deckel
    tube(part, cap0 + t * 0.016, cap0 + t * 0.026, 0.006, 0.0045, mat=M["accent"], segs=10)  # Ventil


def fork_rigid(s, P, M, crown):
    """Carbon-Starrgabel (Gravel/Rennrad): Krone geht in leicht nach vorn gebogene Scheiden über."""
    sd, fa, paint = P["steer_down"], P["fa"], M["paint"]
    # Gabel: breite Krone, die in die Scheiden übergeht; Scheiden leicht nach vorn gebogen
    cdir = Vector((-sd.z, 0.0, sd.x)) * -1          # senkrecht zur Lenkachse, nach vorn
    # Krone: flacher Übergang unter dem Steuerrohr, aus dem die Scheiden seitlich herauswachsen
    loft(s, [Y(crown - sd * 0.004, y) for y in (-0.030, -0.015, 0.0, 0.015, 0.030)],
         lambda u, _s: (lambda w: superellipse(16, _lerp(0.017, 0.026, w), _lerp(0.012, 0.016, w), 2.4))(1 - abs(2 * u - 1) ** 2.0),
         paint, side=(cdir.x, cdir.y, cdir.z))
    for side in (-1, 1):
        a = Y(crown - sd * 0.002, side * 0.016)
        b = Y(fa, side * 0.054)
        knee = Y(crown + sd * 0.040, side * 0.047)
        leg = bez(a, Y(crown + sd * 0.012, side * 0.044), knee.lerp(b, 0.45) + cdir * 0.010, b, 14)
        loft(s, leg, lambda u, _s: superellipse(14, _lerp(0.0150, 0.0085, u ** 0.8), _lerp(0.0225, 0.0125, u ** 0.8), 2.4),
             paint, side=(0, 1, 0))
        if M["style"] == "neon":  # Streifen außen auf der Gabelscheide
            neon_stripe(s, leg, lambda u: (_lerp(0.0150, 0.0085, u ** 0.8), _lerp(0.0225, 0.0125, u ** 0.8)),
                        0.25, 0.72, side, M["neon"], width=0.004)
        rbox(s, Y(fa + Vector((0.002, 0.0, 0.006)), side * 0.054), (0.030, 0.010, 0.032), paint)
        for k in range(3 if F["fork_mounts"] else 0):  # Cargo-Ösen an den Scheiden
            p = a.lerp(b, 0.30 + 0.12 * k) + Vector((0.0, side * 0.0115, 0.0))
            tube(s, p, p + Vector((0.0, side * 0.003, 0.0)), 0.0028, mat=M["metal"], segs=6)
    # Steckachse vorn
    tube(s, Y(fa, 0.059), Y(fa, 0.066), 0.0098, 0.0092, mat=M["black"], segs=16)
    tube(s, Y(fa, 0.066), Y(fa, 0.0672), 0.007, mat=M["accent"], segs=16)
    tube(s, Y(fa, -0.059), Y(fa, -0.062), 0.0085, mat=M["black"], segs=12)


def fork_suspension(s, P, M):
    """Federgabel (MTB, 120 mm, 34er Standrohre): Brücke mit Versatz nach vorn, Standrohre
    parallel zur Lenkachse, Tauchrohre mit Bogen vor dem Reifen, Steckachse 15 mm.
    Einbaulänge ergibt sich aus der Rahmengeometrie (FAMILIES) — die Zahlen hier sind nur
    Proportionen relativ zur Achse, damit der Reifen frei bleibt."""
    sd, fa, ht_bot = P["steer_down"], P["fa"], P["ht_bot"]
    along = (fa - ht_bot).dot(sd)                  # Einbaulänge Steuerrohr-Unterkante → Achse
    off = (fa - ht_bot) - sd * along                # Vorlauf (senkrecht zur Lenkachse, nach vorn)
    fwd = off.normalized()
    ly = 0.068                                       # Standrohr-Mitte seitlich (Platz für die Scheibe)

    def leg(t, side):
        return Y(ht_bot + off + sd * t, side * ly)
    t_crown, t_seal = 0.026, along - 0.400            # Tauchrohre enden knapp über dem Reifen
    lower_mat = M["black"]
    # Gabelkrone: von der Schaftmitte V-förmig zu beiden Standrohren + Querverbindung
    for side in (-1, 1):
        a = Y(ht_bot + sd * t_crown, side * 0.012)
        loft(s, [a, a.lerp(leg(t_crown, side), 0.5), leg(t_crown, side)],
             taper(0.016, 0.019, 0.022, 0.017, p=2.6, n=14), lower_mat, side=(sd.x, sd.y, sd.z))
    loft(s, [leg(t_crown, -1), Y(ht_bot + off * 0.6 + sd * t_crown, 0.0), leg(t_crown, 1)],
         taper(0.014, 0.016, 0.014, 0.016, p=2.6, n=14), lower_mat, side=(sd.x, sd.y, sd.z))
    for side in (-1, 1):
        # Standrohre (beschichtet, dunkel glänzend) mit Krone-Klemmung
        tube(s, leg(t_crown - 0.016, side), leg(t_crown + 0.018, side), 0.0215, mat=lower_mat, segs=18)
        tube(s, leg(t_crown - 0.019, side), leg(t_crown - 0.016, side), 0.012, mat=M["accent"], segs=12)  # Einstellknopf
        tube(s, leg(t_crown + 0.018, side), leg(t_seal, side), 0.017, mat=M["stanchion"], segs=20)
        # Tauchrohr: Abstreifring, dann leicht konisch bis zum Ausfallende
        tube(s, leg(t_seal - 0.004, side), leg(t_seal + 0.012, side), 0.0205, 0.0215, mat=M["rubber"], segs=18)
        loft(s, resample([leg(t_seal + 0.012, side), leg(along - 0.02, side)], 0.03),
             lambda u, _s: superellipse(18, _lerp(0.0215, 0.0175, u), _lerp(0.0225, 0.0185, u), 2.2),
             lower_mat, side=(0, 1, 0))
        rbox(s, leg(along, side) + fwd * 0.004, (0.034, 0.020, 0.040), lower_mat, rot=frame_rot(sd))  # Ausfallende
        if M["style"] == "neon":
            stripe_a, stripe_b = leg(t_seal + 0.05, side), leg(along - 0.06, side)
            neon_stripe(s, [stripe_a, stripe_b], lambda u: (0.0205, 0.0215), 0.0, 1.0, side, M["neon"], width=0.004)
    # Gabelbrücke (Bogen) vor dem Reifen, nach oben gewölbt
    arch = []
    for k in range(13):
        y = -ly + 2 * ly * k / 12
        w = 1.0 - (y / ly) ** 2
        arch.append(Y(ht_bot + off + sd * (t_seal + 0.030 - 0.028 * w) + fwd * (0.010 + 0.030 * w), y))
    loft(s, arch, taper(0.013, 0.010, 0.013, 0.010, p=2.4, n=14), lower_mat, side=(sd.x, sd.y, sd.z))
    # Steckachse 15 mm (Hebel links, Cyan-Ring)
    tube(s, Y(fa, ly + 0.012), Y(fa, ly + 0.020), 0.0105, mat=M["black"], segs=16)
    tube(s, Y(fa, ly + 0.020), Y(fa, ly + 0.0215), 0.0075, mat=M["accent"], segs=16)
    tube(s, Y(fa, -ly - 0.012), Y(fa, -ly - 0.016), 0.009, mat=M["black"], segs=12)
    return along


def build_steer(P, M, coll, root):
    s = Part("SQ_Steer", P["ht_bot"])
    sd = P["steer_down"]
    crown = P["ht_bot"] + sd * 0.018
    tube(s, P["ht_bot"], P["ht_top"] - sd * (G["spacer"] + 0.045), 0.0143, mat=M["black"])   # Gabelschaft
    # Spacer (D-förmig, zur Oberrohr-Linie), oben Vorbau
    for k, (z0, z1) in enumerate(((0.002, min(0.016, G["spacer"] - 0.001)), (0.017, G["spacer"]))):
        if z1 <= z0:
            continue
        loft(s, [P["ht_top"] - sd * z0, P["ht_top"] - sd * z1],
             taper(0.0195, 0.0205 - 0.0004 * k, 0.0193, 0.0202 - 0.0004 * k, p=2.3, n=16), M["black"])
    if F["fork"] == "suspension":
        fork_suspension(s, P, M)
    else:
        fork_rigid(s, P, M, crown)
    # Vorbau: Schaftklemme, geformter Körper, Frontplatte mit 4 Schrauben, Abdeckkappe
    sb, bar = P["stem_base"], P["bar"]
    loft(s, [sb + sd * 0.021, sb - sd * 0.021], taper(0.0185, 0.0205, 0.0185, 0.0205, p=2.6, n=16), M["black"])
    tube(s, sb - sd * 0.021, sb - sd * 0.025, 0.0175, 0.016, mat=M["black"], segs=16)            # Kappe
    tube(s, sb - sd * 0.025, sb - sd * 0.0262, 0.0055, mat=M["accent"], segs=10)                   # Kappen-Schraube
    stem_dir = (bar - sb).normalized()
    loft(s, [sb + stem_dir * 0.012, sb.lerp(bar, 0.55), bar - stem_dir * 0.012],
         taper(0.0165, 0.0150, 0.0140, 0.0140, p=3.0, n=16), M["black"])
    tube(s, Y(bar, -0.027), Y(bar, 0.027), 0.0205, mat=M["black"], segs=18)                          # Lenkerklemme
    rbox(s, bar + stem_dir * 0.016, (0.010, 0.050, 0.040), M["black"], rot=frame_rot(stem_dir))      # Frontplatte
    for dy in (-0.017, 0.017):
        for dz in (-0.012, 0.012):
            p = bar + stem_dir * 0.0215 + Vector((0.0, dy, dz))
            tube(s, p - stem_dir * 0.002, p + stem_dir * 0.0015, 0.0028, mat=M["metal"], segs=6)
    # Out-Front-Halter mit Radcomputer (Display leicht nach hinten gekippt)
    arm = [bar + stem_dir * 0.020 + Vector((0, 0, -0.014)), bar + Vector((0.060, 0.0, -0.010)),
           bar + Vector((0.074, 0.0, -0.002))]
    loft(s, arm, taper(0.009, 0.004, 0.008, 0.004, p=3, n=10), M["black"])
    tilt = Matrix.Rotation(math.radians(12), 4, "Y")
    head = bar + Vector((0.080, 0.0, 0.011))
    rbox(s, head, (0.078, 0.050, 0.017), M["black"], rot=tilt, r=0.006)
    rbox(s, head + tilt @ Vector((0.002, 0.0, 0.0086)), (0.064, 0.040, 0.0012), M["screen"], rot=tilt, r=0.0005, segs=1)
    return finish(s, coll, root)


# ---------------------------------------------------------------- Lenker-Varianten
# Jede Funktion baut eine Lenkerform um die Klemmung `bar` und liefert die Griffpunkte
# (Weltkoordinaten der Handauflage) für links/rechts.

def mirrored(half):
    """Halbe Lenkerlinie (Mitte → links, +Y) zu einem durchgehenden Zug links → rechts."""
    left = [Vector(p) for p in half]
    right = [Vector((p.x, -p.y, p.z)) for p in left]
    return list(reversed(left)) + right[1:]


def drop_half(bar):
    """Halbe Drop-Bar-Linie: Oberlenker → Schulter → Unterlenker (Flare nach außen)."""
    bx, bz = bar.x, bar.z
    half = [(bx, 0.0, bz), (bx, 0.17, bz)]
    rb = 0.035
    for k in range(1, 7):  # Schulter: Bogen in der Draufsicht nach vorn
        phi = math.pi - (math.pi / 2) * k / 6
        half.append((bx + rb + rb * math.cos(phi), 0.17 + rb * math.sin(phi), bz - 0.008 * k / 6))
    rd, cx, cz = 0.052, bx + rb, bz - 0.008 - 0.052
    for k in range(1, 11):  # Unterlenker-Bogen in der Seitenansicht, leicht ausgestellt
        th = math.pi / 2 - math.pi * k / 10
        half.append((cx + rd * math.cos(th), 0.205 + 0.017 * k / 10, cz + rd * math.sin(th)))
    half.append((bx - 0.045, 0.226, bz - 0.118))
    return half, (cx, cz, rd)


def hood_section(st, u):
    """Querschnitt des Hoods bei u (0…1) zwischen den Stationen st[(x, z, halbe Breite, halbe Höhe)]."""
    k = min(len(st) - 2, int(u * (len(st) - 1)))
    t = u * (len(st) - 1) - k
    return superellipse(16, _lerp(st[k][2], st[k + 1][2], t), _lerp(st[k][3], st[k + 1][3], t), 2.6)


def bar_drop(part, coll, bar, M):
    """Gravel-Drop mit Flare: Carbon-Oberlenker, Lenkerband ab der Schulter, ergonomische
    Schalt-/Bremsgriffe mit Gummi-Hoods, Bremshebel und Schaltwippe, Endkappen."""
    bx, bz = bar.x, bar.z
    half, (cx, cz, rd) = drop_half(bar)
    path = resample(mirrored(half), 0.007)
    L = [0.0]
    for a, b in zip(path, path[1:]):
        L.append(L[-1] + (b - a).length)

    def taped(p):
        return abs(p.y) > 0.085

    def sec(u, s):
        i = min(range(len(L)), key=lambda k: abs(L[k] - s))
        p = path[i]
        ay = abs(p.y)
        if not taped(p):  # 31,8-mm-Klemmbereich, dann Verjüngung
            r = 0.0159 if ay < 0.035 else _lerp(0.0159, 0.0122, min(1.0, (ay - 0.035) / 0.04))
            return superellipse(12, r, r * (1.0 if ay < 0.035 else 0.92), 2.0)
        return superellipse(12, 0.0134, 0.0134, 2.0)            # Wicklung: Normal-Map (SQ_N_Tape)

    loft(part, path, sec, lambda i, u: M["tape"] if taped(path[i]) and taped(path[min(i + 1, len(path) - 1)]) else M["carbon"])
    for p0 in (path[0], path[-1]):  # Endkappen
        d = Vector((1.0, 0.0, 0.0))
        tube(part, p0 - d * 0.001, p0 - d * 0.005, 0.0128, mat=M["black"], segs=12)
    for side in (-1, 1):
        y = side * 0.205
        # Hood: Körper auf der Lenkerkrümmung, vorn zum „Horn“ ansteigend
        st = [(0.020, 0.000, 0.0120, 0.0130), (0.036, 0.004, 0.0150, 0.0185), (0.058, 0.006, 0.0158, 0.0205),
              (0.080, 0.009, 0.0150, 0.0195), (0.096, 0.016, 0.0125, 0.0165), (0.104, 0.022, 0.0090, 0.0110),
              (0.107, 0.025, 0.0035, 0.0040)]
        pts = [Vector((bx + x, y + side * 0.002 * (x / 0.1), bz + z)) for x, z, _a, _b in st]
        loft(part, pts, lambda u, _s, st=st: hood_section(st, u), M["hood"])
        # Bremshebel: wächst vorn aus dem Hood und folgt dem Unterlenker-Bogen nach unten
        lever = [Vector((bx + 0.100, y + side * 0.002, bz + 0.010))]
        for k in range(9):
            th = math.radians(22 - 112 * k / 8)
            r = rd + 0.0145 - 0.002 * k / 8
            fl = 0.017 * (0.5 - math.sin(th) / 2)          # folgt dem Flare des Unterlenkers
            lever.append(Vector((cx + r * math.cos(th), y + side * (fl + 0.002), cz + r * math.sin(th))))
        loft(part, lever, taper(0.0078, 0.0060, 0.0062, 0.0034, p=2.6, n=12), M["carbon"])
        # Schaltwippe dahinter (kürzer)
        pad = []
        for k in range(7):
            th = math.radians(8 - 70 * k / 6)
            r = rd + 0.010
            fl = 0.017 * (0.5 - math.sin(th) / 2)
            pad.append(Vector((cx + r * math.cos(th), y + side * (fl - 0.001), cz + r * math.sin(th))))
        loft(part, pad, taper(0.0055, 0.0022, 0.0045, 0.0020, p=3.2, n=8), M["black"])
    return {s: (bx + 0.060, k * 0.205, bz + 0.030) for s, k in (("L", 1), ("R", -1))}


def bar_straight(part, coll, bar, M, half_w, rise, sweep_deg):
    """Flat-/Riser-Lenker: gerade Mitte, Rise per Smoothstep, Backsweep zu den Enden,
    Gummigriffe außen und Flatbar-Bremshebel davor."""
    bx, bz = bar.x, bar.z

    def pt(y):
        a = abs(y)
        t = min(1.0, max(0.0, (a - 0.06) / 0.12))
        return Vector((bx - max(0.0, a - 0.10) * math.tan(math.radians(sweep_deg)), y,
                       bz + rise * t * t * (3 - 2 * t)))

    half = [pt(half_w * i / 12) for i in range(13)]
    bent_tube(part, coll, mirrored(half), 0.011, M["carbon"])
    grips = {}
    for side, tag in ((1, "L"), (-1, "R")):
        g0, g1 = pt(side * (half_w - 0.13)), pt(side * (half_w + 0.004))
        tube(part, g0, g1, 0.016, mat=M["rubber"], segs=12)                       # Griff
        tube(part, g1, g1 + Vector((0, side * 0.006, 0)), 0.0165, mat=M["black"], segs=12)  # Klemmring
        ly = side * (half_w - 0.15)
        lc = pt(ly)
        tube(part, lc - Vector((0, 0.009, 0)), lc + Vector((0, 0.009, 0)), 0.017, mat=M["black"], segs=10)  # Hebelschelle
        tube(part, lc + Vector((0.018, 0.0, -0.004)), pt(ly + side * 0.085) + Vector((0.034, 0.0, -0.012)),
             0.0045, mat=M["black"], segs=6)                                     # Bremshebel vor dem Griff
        grips[tag] = (g0 + g1) / 2 + Vector((0.0, 0.0, 0.017))
    return grips


def bar_bullhorn(part, coll, bar, M):
    """Bullhorn (Fixie/Zeitfahr-Look): gerade Mitte, Hörner nach vorn und leicht hoch."""
    bx, bz = bar.x, bar.z
    half = [(bx, 0.0, bz), (bx, 0.15, bz)]
    rb = 0.045
    for k in range(1, 7):
        phi = math.pi - (math.pi / 2) * k / 6
        half.append((bx + rb + rb * math.cos(phi), 0.15 + rb * math.sin(phi), bz))
    for k in range(1, 6):  # Horn: nach vorn, zum Ende hin ansteigend
        t = k / 5
        half.append((bx + rb + 0.13 * t, 0.195 + 0.006 * t, bz + 0.035 * t * t))
    bent_tube(part, coll, mirrored(half), 0.0125, M["tape"])
    return {s: (bx + 0.13, k * 0.198, bz + 0.032) for s, k in (("L", 1), ("R", -1))}


def build_bars(P, M, coll, steer):
    builders = {
        "drop": lambda p, b: bar_drop(p, coll, b, M),
        "flat": lambda p, b: bar_straight(p, coll, b, M, half_w=0.34, rise=0.0, sweep_deg=9),
        "riser": lambda p, b: bar_straight(p, coll, b, M, half_w=0.38, rise=0.03, sweep_deg=9),
        "bullhorn": lambda p, b: bar_bullhorn(p, coll, b, M),
    }
    for name in VARIANTS["bar"]:
        part = Part(f"SQ_V_bar_{name}", P["bar"])
        grips = builders[name](part, P["bar"])
        ob = finish(part, coll, steer)
        for tag, p in grips.items():
            anchor(f"SQ_Anchor_Grip_{tag}_{name}", coll, p, ob)


# ---------------------------------------------------------------- Bremsen-Varianten

def rim_caliper(part, axle, toward, M):
    """Seitenzug-Felgenbremse: Körper knapp über dem Reifen auf der Linie Achse → `toward`,
    Arme links/rechts um den Reifen bis zur Felgenflanke, Beläge tangential. Breite folgt
    dem Reifen der Familie (MTB-Reifen brauchen weit ausladende Arme)."""
    d = (Vector(toward) - Vector(axle)).normalized()
    t = Vector((d.z, 0.0, -d.x))  # Tangente in der Radebene
    body = Vector(axle) + d * (G["wheel_r"] + 0.022)
    pad = Vector(axle) + d * 0.293
    hw = max(0.026, TIRE_W / 2 + 0.006)
    rbox(part, body, (0.030, 2 * hw + 0.004, 0.022), M["black"], rot=rot_to(d))
    pad_rot = rot_to(t)
    for s in (-1, 1):
        tube(part, Y(body, s * hw), Y(pad + d * 0.006, s * 0.019), 0.0045, mat=M["alloy"], segs=6)
        box(part, Y(pad, s * 0.0168), (0.008, 0.005, 0.036), M["rubber"], rot=pad_rot)


def disc_caliper(part, axle, world_deg, zd, M, hose_dir):
    """Hydraulischer Flatmount-Sattel um die Scheibe (Ebene y = zd) bei Weltwinkel world_deg."""
    a = math.radians(world_deg)
    radial = Vector((math.cos(a), 0.0, math.sin(a)))
    tang = Vector((-math.sin(a), 0.0, math.cos(a)))
    c = Vector(axle) + radial * 0.073
    rot = frame_rot(tang)
    for s in (-1, 1):  # zwei Sattelhälften
        rbox(part, Y(c, zd + s * 0.0095), (0.050, 0.011, 0.024), M["black"], rot=rot, r=0.004)
    rbox(part, Y(c + radial * 0.012, zd), (0.040, 0.030, 0.008), M["black"], rot=rot, r=0.003)   # Brücke
    for k in (-1, 1):  # Befestigungsschrauben
        p = Y(c + tang * (k * 0.018) - radial * 0.001, zd + 0.016)
        tube(part, p, p + Vector((0.0, 0.004, 0.0)), 0.0032, mat=M["metal"], segs=6)
    p0 = Y(c + tang * 0.02 + radial * 0.010, zd + 0.010)            # Leitungsanschluss
    tube(part, p0, p0 + Vector(hose_dir).normalized() * 0.028, 0.0026, mat=M["black"], segs=6)


def rotor(part, axle, zd, M):
    """160-mm-Scheibe: gewellter Bremsring, sechs geschwungene Arme, Centerlock-Träger."""
    lathe(part, axle, ring(0.062, 0.080, zd, 0.0018), M["alloy"], segs=48,
          bump=lambda i, j: 0.0016 if (j in (1, 2) and i % 4 < 2) else 0.0)
    for k in range(6):
        a = TAU * k / 6
        pts = [wheel_point(axle, r, a + 0.55 * (r - 0.024) / 0.04, zd) for r in (0.024, 0.036, 0.050, 0.064)]
        loft(part, pts, taper(0.0010, 0.0050, 0.0010, 0.0038, p=3, n=6), M["alloy"])
    lathe(part, axle, ring(0.017, 0.026, zd, 0.003), M["black"], segs=18)
    lathe(part, axle, ring(0.012, 0.018, zd + 0.003, 0.003), M["metal"], segs=12)   # Lockring


def build_brakes(P, M, coll, steer, frame, wheel_f, wheel_r):
    fa, ra, sd = P["fa"], P["ra"], P["steer_down"]
    # Scheibe: Sättel links (Flat-Mount), Leitungen verschwinden in Gabel/Kettenstrebe
    for tag, axle, deg, parent, zc, hose in (("F", fa, 128, steer, 0.045, (-0.3, 0.2, 1.0)),
                                             ("R", ra, 16, frame, 0.052, (1.0, 0.25, -0.2))):
        a = math.radians(deg)
        p = Vector(axle) + Vector((math.cos(a), 0.0, math.sin(a))) * 0.073
        cal = Part(f"SQ_V_brake_disc_{tag}", Y(p, zc))
        disc_caliper(cal, axle, deg, zc, M, hose)
        finish(cal, coll, parent)
    for tag, axle, wheel, zd in (("F", fa, wheel_f, 0.045), ("R", ra, wheel_r, 0.052)):
        rt = Part(f"SQ_V_brake_disc_rotor{tag}", axle)
        rotor(rt, axle, zd, M)
        finish(rt, coll, wheel)
    # Felge: vorn an der Gabelkrone, hinten an einer Brücke zwischen den Sitzstreben.
    crown = P["ht_bot"] + sd * 0.018
    front = Part("SQ_V_brake_rim_F", crown)
    rim_caliper(front, fa, crown, M)
    finish(front, coll, steer)
    cluster = P["bb"] + P["seat_dir"] * (G["seat_len"] - 0.10)
    d = (cluster - ra).normalized()
    bridge = ra + d * (G["wheel_r"] + 0.035)
    rear = Part("SQ_V_brake_rim_R", bridge)
    tube(rear, Y(bridge, -0.042), Y(bridge, 0.042), 0.006, mat=M["paint"], segs=8)   # Bremsbrücke
    rim_caliper(rear, ra, cluster, M)
    finish(rear, coll, frame)


def show_variants(**choice):
    """Blendet je Slot genau eine Variante ein — die Vorschau dessen, was die App tut."""
    sel = {**DEFAULT, **choice}
    for ob in bpy.data.objects:
        parts = ob.name.split("_")
        if ob.name.startswith("SQ_V_"):
            slot, variant = parts[2], parts[3]
        elif ob.name.startswith("SQ_Anchor_Grip_"):
            slot, variant = "bar", parts[4]
        else:
            continue
        hidden = sel[slot] != variant
        ob.hide_viewport = hidden
        ob.hide_render = hidden
    return sel


def flange_z(rear):
    return -0.022 if rear else -0.032   # hinten Platz für die Kassette


# Felgen: (Profil (r, z), Material, Speichenzahl, Kreuzung in Löchern, Grafik-Bogen (r0, r1, z) | None)
RIMS = {
    "deep": ([(0.311, 0.0118), (0.305, 0.0128), (0.296, 0.0134), (0.284, 0.0128), (0.272, 0.0098), (0.264, 0.0045),
              (0.262, 0.0), (0.264, -0.0045), (0.272, -0.0098), (0.284, -0.0128), (0.296, -0.0134), (0.305, -0.0128),
              (0.311, -0.0118)],
             "carbon", 24, 0, (0.279, 0.296, 0.01345)),
    "shallow": ([(0.311, 0.0115), (0.302, 0.0122), (0.292, 0.0105), (0.287, 0.0),
                 (0.292, -0.0105), (0.302, -0.0122), (0.311, -0.0115)],
                "black", 24, 2, (0.297, 0.305, 0.0123)),
    "classic": ([(0.311, 0.011), (0.301, 0.0115), (0.294, 0.009), (0.292, 0.0),
                 (0.294, -0.009), (0.301, -0.0115), (0.311, -0.011)],
                "alloy", 32, 3, None),
}
# Reifen: (Stollenhöhe Schulter, Stollenhöhe Mitte, Segmente, Tanwall?)
TIRES = {"slick": (0.0, 0.0, 48, False), "gravel": (0.0017, 0.0008, 104, True), "knobby": (0.0035, 0.0028, 72, True)}


def build_wheel_variants(M, coll, wheels):
    """Felge+Speichen und Reifen als Baukasten-Varianten; wheels = {tag: (Laufrad, Achse, hinten?)}."""
    rt = TIRE_W / 2
    tc = 0.311 + rt * 0.95
    for tag, (wheel, axle, rear) in wheels.items():
        c = Vector(axle)
        for name, (profile, mat, n_spokes, cross, deco) in RIMS.items():
            part = Part(f"SQ_V_wheel_{name}_{tag}", c)
            lathe(part, c, profile, M[mat], segs=40)
            inner = min(r for r, _ in profile) + 0.001
            step = TAU / n_spokes
            for i in range(n_spokes):
                a = step * i
                z = 0.030 if i % 2 else flange_z(rear) + 0.002
                lead = 1 if (i // 2) % 2 else -1            # gekreuzt: abwechselnd vor-/nachlaufend
                tube(part, wheel_point(c, 0.026, a, z), wheel_point(c, inner, a + lead * cross * step / 2, 0.0),
                     0.0011, mat=M["metal"], segs=4, caps=False)
                tube(part, wheel_point(c, inner + 0.0005, a + lead * cross * step / 2, 0.0),
                     wheel_point(c, inner - 0.008, a + lead * cross * step / 2 * 0.98, 0.0),
                     0.0018, mat=M["metal"], segs=4, caps=False)  # Nippel
            # Ventil (mit Cyan-Kappe)
            va = step * 0.5
            tube(part, wheel_point(c, inner + 0.004, va), wheel_point(c, inner - 0.020, va), 0.0022, mat=M["alloy"], segs=8)
            tube(part, wheel_point(c, inner - 0.020, va), wheel_point(c, inner - 0.030, va), 0.0030, mat=M["accent"], segs=8)
            if deco:
                r0, r1, z0 = deco
                for side in (-1, 1):
                    strip = [(r0, side * z0), (r1, side * (z0 + 0.0004)),
                             (r1, side * (z0 + 0.0011)), (r0, side * (z0 + 0.0007))]
                    n_arc, span = (3, 50) if M["style"] == "neon" else (2, 75)   # Neon: 3 Bögen wie bisher
                    for k in range(n_arc):
                        a0 = math.radians(30 + 360 / n_arc * k)
                        lathe(part, c, strip, M["decal"], segs=14, a0=a0, a1=a0 + math.radians(span))
            finish(part, coll, wheel)
        for name, (amp_sh, amp_c, segs, tan) in TIRES.items():
            part = Part(f"SQ_V_tire_{name}_{tag}", c)
            prof = circle(tc, rt, 14)

            def bump(i, j, amp_sh=amp_sh, amp_c=amp_c, name=name, prof=prof):
                r, z = prof[j]
                if (not amp_sh) or r <= tc + rt * 0.25:
                    return 0.0
                side = 1 if z > 0 else 0
                if abs(z) < 0.30 * rt:                          # Mitte: feine, versetzte Rautenstollen
                    return amp_c if (i + 2 * side) % 4 < 2 else 0.0
                if name == "knobby":
                    return amp_sh if (i + 3 * side) % 6 < 3 else 0.0
                return amp_sh if (i + 4 * side) % 8 < 3 else 0.0  # Schulterblöcke, links/rechts versetzt

            def mat_of(j, prof=prof, tan=tan):
                r = (prof[j][0] + prof[(j + 1) % len(prof)][0]) / 2
                return M["tire"] if (not tan or r > tc + rt * 0.42) else M["tan"]
            lathe(part, c, prof, mat_of, segs=segs, bump=bump)
            finish(part, coll, wheel)


def build_wheel(name, center, hub_half, M, coll, parent, rear):
    """Laufrad-Grundkörper (Nabe mit Straight-Pull-Flanschen, Kassette) — Felge+Speichen und
    Reifen sind Baukasten-Varianten (build_wheel_variants), die als Kinder mitdrehen."""
    w = Part(name, center)
    c = Vector(center)
    h = hub_half
    fl, fr = 0.032, flange_z(rear)
    prof = [(0.0060, -h), (0.0105, -h), (0.0110, -h + 0.004), (0.0165, -h + 0.007)]
    if rear:
        prof += [(0.0165, fr - 0.004)]
    prof += [(0.0215, fr - 0.002), (0.0290, fr + 0.0005), (0.0290, fr + 0.0035), (0.0200, fr + 0.008),
             (0.0140, (fr + fl) / 2), (0.0200, fl - 0.008), (0.0290, fl - 0.0035), (0.0290, fl - 0.0005),
             (0.0215, fl + 0.002), (0.0165, h - 0.007), (0.0110, h - 0.004), (0.0105, h), (0.0060, h)]
    lathe(w, c, prof, lambda j: M["black"], segs=20)
    lathe(w, c, ring(0.0105, 0.0125, h - 0.002, 0.003), M["accent"], segs=16)     # Endkappe
    if rear:  # Kassette 10–36 (dreht mit dem Hinterrad)
        for k, teeth in enumerate(CASSETTE):
            pr = pitch_radius(teeth)
            z = cog_z(k)
            toothed(w, c, max(0.017, pr - 0.009), pr, z, 0.0016, teeth, M["alloy"], tip=0.003)
            if k == 0:  # das größte Ritzel sitzt auf einem dunklen Träger
                lathe(w, c, ring(0.017, pr - 0.008, z + 0.0018, 0.0016), M["black"], segs=24)
        lathe(w, c, ring(0.012, 0.018, cog_z(len(CASSETTE) - 1) - 0.0025, 0.003), M["black"], segs=16)  # Lockring
    return finish(w, coll, parent)


def build_crank(P, M, coll, root):
    bb, L = P["bb"], G["crank"]
    k = Part("SQ_Crank", bb)
    tube(k, Y(bb, -0.072), Y(bb, 0.072), 0.0145, mat=M["metal"])                     # Achse (DUB)
    big = RINGS[0]
    zb, zs = -0.0520, -0.0445
    # Kettenblätter: Zahnkranz poliert, Innenteil schwarz; Spider schwarz. 1-fach (MTB): ein
    # Direct-Mount-Blatt, der Spider endet innerhalb des Blatts.
    toothed(k, bb, pitch_radius(big) - 0.012, pitch_radius(big), zb, 0.0032, big, M["alloy"], mat_in=M["black"])
    lathe(k, bb, ring(pitch_radius(big) - 0.024, pitch_radius(big) - 0.011, zb + 0.0004, 0.0036), M["black"], segs=48)
    for small in RINGS[1:]:
        toothed(k, bb, pitch_radius(small) - 0.010, pitch_radius(small), zs, 0.003, small, M["alloy"], mat_in=M["black"])
    r_arm = min(0.072, pitch_radius(big) - 0.016)
    for i in range(4):
        a = math.radians(45 + 90 * i)
        arm = [wheel_point(bb, r, a + 0.15 * (r - 0.02) / 0.06, -0.049) for r in (0.018, (0.018 + r_arm) / 2, r_arm)]
        loft(k, arm, taper(0.0035, 0.0105, 0.0030, 0.0070, p=3, n=8), M["black"])
        rb = r_arm - 0.002
        tube(k, wheel_point(bb, rb, a + 0.15 * (rb - 0.02) / 0.06, -0.0535), wheel_point(bb, rb, a + 0.15 * (rb - 0.02) / 0.06, -0.0555),
             0.0032, mat=M["metal"], segs=6)                                           # Blattschrauben
    # Hohlgeschmiedete Kurbelarme: rechts (Antrieb, -Y) nach vorn, links nach hinten
    for side, sign in ((-1, 1), (1, -1)):
        start, end = Y(bb, side * 0.066), Y(bb + Vector((sign * L, 0.0, 0.0)), side * 0.079)
        mid = start.lerp(end, 0.5) + Vector((0.0, side * 0.006, 0.0))
        loft(k, [start, start.lerp(mid, 0.5), mid, mid.lerp(end, 0.5), end],
             taper(0.0085, 0.0175, 0.0068, 0.0115, p=2.8, n=14), M["black"])
        tube(k, Y(bb, side * 0.058), Y(bb, side * 0.074), 0.0205, 0.020, mat=M["black"], segs=18)   # Kurbelkopf
        tube(k, Y(end, side * 0.071), Y(end, side * 0.087), 0.0118, mat=M["black"], segs=14)       # Pedalauge
        tube(k, Y(end, side * 0.087), Y(end, side * 0.089), 0.0075, mat=M["alloy"], segs=12)
    tube(k, Y(bb, 0.074), Y(bb, 0.0765), 0.0105, mat=M["accent"], segs=14)            # Kurbelschraube
    ob = finish(k, coll, root)
    for side, sign, tag in ((-1, 1, "R"), (1, -1, "L")):
        center = bb + Vector((sign * L, side * 0.115, 0.0))
        pd = Part(f"SQ_Pedal_{tag}", center)
        # Gravel-Klickpedal mit Käfig (wie SPD-Trail): ovaler Rahmen um die Achse, in der Mitte
        # die Bindung (vorn/hinten Klemmbügel), Achse aus dem Kurbelauge
        off = lambda dy, c=center, s=side: c + Vector((0.0, s * dy, 0.0))  # noqa: E731 — Versatz zur Kurbel hin/weg
        tube(pd, off(-0.028), off(0.034), 0.0058, mat=M["metal"], segs=10)                             # Achse
        tube(pd, off(-0.028), off(-0.019), 0.0105, mat=M["black"], segs=12)                            # Lagerkörper
        ring_pts = [center + Vector((0.040 * math.cos(TAU * k / 24), side * (0.009 + 0.029 * math.sin(TAU * k / 24)), 0.0))
                    for k in range(24)]
        loft(pd, ring_pts, lambda u, _s: superellipse(8, 0.0055, 0.0045, 3.0), M["black"], side=(0, 0, 1), cyclic=True)
        rbox(pd, off(0.009), (0.032, 0.040, 0.013), M["black"], r=0.004)                               # Bindungskörper
        for dx in (-0.019, 0.019):                                                                       # Klemmbügel
            rbox(pd, off(0.009) + Vector((dx, 0.0, 0.0)), (0.006, 0.030, 0.020), M["alloy"], r=0.002)
        pob = finish(pd, coll, ob)
        anchor(f"SQ_Anchor_Pedal_{tag}", coll, center + Vector((0.0, 0.0, 0.012)), pob)
    return ob


# ---------------------------------------------------------------- Kette + Schaltung

def _tangent(cA, rA, sA, cB, rB, sB):
    """Gerichtete Tangente zwischen zwei Kreisen in der XZ-Ebene (s = +1 gegen, −1 im
    Uhrzeigersinn umlaufen). Liefert die Berührpunkte (pA, pB) als 2D-Vektoren."""
    rhoA, rhoB = sA * rA, sB * rB
    D = cB - cA
    L = D.length
    alpha = math.atan2(D.y, D.x)
    k = max(-1.0, min(1.0, (rhoA - rhoB) / L))
    for sgn in (1, -1):
        phi = alpha + sgn * math.acos(k)
        n = Vector((math.cos(phi), math.sin(phi)))
        t = Vector((-n.y, n.x))
        pA, pB = cA + n * rhoA, cB + n * rhoB
        if (pB - pA).dot(t) > 0:
            return pA, pB
    return cA, cB


def chain_path(circles, step):
    """Geschlossener Kettenzug um Kreise [(Mitte 2D, r, Umlaufsinn)] in Reihenfolge."""
    n = len(circles)
    tangents = [_tangent(*circles[i], *circles[(i + 1) % n]) for i in range(n)]
    pts = []
    for i in range(n):
        c, r, s = circles[i]
        p_in = tangents[i - 1][1]
        p_out = tangents[i][0]
        a0 = math.atan2((p_in - c).y, (p_in - c).x)
        a1 = math.atan2((p_out - c).y, (p_out - c).x)
        if s > 0:
            while a1 <= a0:
                a1 += TAU
        else:
            while a1 >= a0:
                a1 -= TAU
        m = max(2, int(abs(a1 - a0) * r / step))
        pts += [c + Vector((math.cos(a0 + (a1 - a0) * k / m), math.sin(a0 + (a1 - a0) * k / m))) * r for k in range(m)]
        q0, q1 = p_out, tangents[i][1]
        m = max(1, int((q1 - q0).length / step))
        pts += [q0.lerp(q1, k / m) for k in range(m)]
    return pts


def build_chain(P, M, coll, root):
    """Kette, Schaltwerk und Umwerfer (feststehend; die Kette bewegt sich in der App nicht)."""
    bb, ra = P["bb"], P["ra"]
    c = Part("SQ_Chain", (0.0, 0.0, 0.0))
    y = CHAIN_Y
    rp = pitch_radius(PULLEY_T)
    (ux, uz), (lx, lz) = F["rd"]
    up = Vector((ra.x + ux, y, ra.z + uz))          # obere Schaltwerksrolle
    lp = Vector((ra.x + lx, y, ra.z + lz))          # untere
    v2 = lambda p: Vector((p.x, p.z))  # noqa: E731
    circles = [(v2(bb), pitch_radius(RINGS[0]), 1), (v2(ra), pitch_radius(CASSETTE[CHAIN_COG]), 1),
               (v2(up), rp, -1), (v2(lp), rp, 1)]
    # Zwei Ringe je Glied: abwechselnd Außen- (hoch) und Innenlasche (eingeschnürt)
    path2 = chain_path(circles, CHAIN_PITCH / 2)
    path = [Vector((p.x, y, p.y)) for p in path2]
    loft(c, path, lambda u, s: superellipse(6, 0.0029, 0.0037 + 0.0007 * math.cos(TAU * s / CHAIN_PITCH), 4.0),
         M["metal"], cyclic=True)
    # Schaltwerk (Funk, mit Akku): Schaltauge, B-Gelenk, Parallelogramm, Käfig mit Zahnrollen
    rbox(c, (ra.x - 0.004, -0.0755, ra.z - 0.013), (0.026, 0.006, 0.034), M["black"])
    knuckle = Vector((ra.x - 0.020, -0.084, ra.z - 0.024))
    rbox(c, knuckle, (0.030, 0.018, 0.034), M["black"], r=0.007)
    pk = Vector((up.x - 0.004, -0.071, up.z + 0.004))
    body = bez(knuckle, knuckle + Vector((-0.008, -0.004, -0.020)), pk + Vector((-0.020, -0.010, 0.006)), pk, 8)
    loft(c, body, taper(0.0115, 0.0130, 0.0095, 0.0105, p=3.0, n=12), M["black"], side=(0, 1, 0))
    rbox(c, (ra.x - 0.034, -0.093, ra.z - 0.040), (0.034, 0.013, 0.022), M["black"], r=0.005)    # Akku
    rbox(c, (ra.x - 0.034, -0.0998, ra.z - 0.040), (0.006, 0.0012, 0.003), M["neon"], r=0.0005, segs=1)
    plate(c, up, 0.017, lp, 0.017, y - 0.0080, 0.0022, M["black"])
    plate(c, up, 0.013, lp, 0.013, y + 0.0078, 0.0018, M["black"])
    for p in (up, lp):
        toothed(c, p, 0.005, rp, y, 0.0032, PULLEY_T, M["black"], tip=0.0026)
        tube(c, Y(p, y - 0.0095), Y(p, y + 0.009), 0.0035, mat=M["alloy"], segs=8)
    tube(c, Y(up, y - 0.0092), Y(up, y - 0.0102), 0.0048, mat=M["accent"], segs=10)
    if len(RINGS) < 2:  # 1-fach: kein Umwerfer
        return finish(c, coll, root)
    # Umwerfer (Funk): Käfig über dem großen Blatt, Motor + Akku am Sitzrohr
    sdir = P["seat_dir"]
    pb = pitch_radius(RINGS[0])
    for yy, r0, r1 in ((-0.0625, pb + 0.005, pb + 0.023), (-0.0445, pb + 0.007, pb + 0.017)):
        lathe(c, bb, ring(r0, r1, yy, 0.0018), M["black"], segs=8, a0=-math.radians(140), a1=-math.radians(96))
    fd = bb + Vector((math.cos(math.radians(118)), 0.0, math.sin(math.radians(118)))) * (pb + 0.029)
    rbox(c, Y(fd, -0.050), (0.028, 0.026, 0.022), M["black"], r=0.006)
    rbox(c, Y(bb + sdir * 0.155 + Vector((-0.004, 0, 0)), -0.026), (0.018, 0.030, 0.030), M["black"], r=0.005)
    rbox(c, Y(fd + Vector((-0.012, 0.0, 0.016)), -0.044), (0.026, 0.012, 0.014), M["black"], r=0.004)  # Akku
    return finish(c, coll, root)


# ---------------------------------------------------------------- Vorberechnete Schattierung (AO)
# Umgebungsverdeckung in Ecken und Spalten (Rohrknoten, Kurbel ↔ Kettenblatt, Speichen an der
# Nabe, Reifen an der Felge), mit Cycles in eine Vertex-Farbe SQ_AO gebacken. Der glTF-Export
# schreibt sie als COLOR_0, three.js multipliziert sie auf die Grundfarbe — kostet zur Laufzeit
# nichts. Teile, die sich drehen (Laufräder samt Varianten, Kurbel, Pedale), backen nur gegen
# sich selbst: ein Gabel-Schatten auf der Felge würde sonst mitrotieren.

AO_DIST = 0.025     # m — Reichweite: nur enge Ecken, keine großflächige Abdunklung
AO_STRENGTH = 0.70  # 0 = keine AO, 1 = volle Verdeckung
AO_FLOOR = 0.50     # dunkelster Wert (dunkle Kleinteile wie das Schaltwerk saufen sonst ab)
AO_LOCAL = ("SQ_Wheel_", "SQ_V_wheel_", "SQ_V_tire_", "SQ_V_brake_disc_rotor", "SQ_Crank", "SQ_Pedal_")


def _ao_material(local):
    name = "SQ_AO_Bake_local" if local else "SQ_AO_Bake"
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.inputs["Distance"].default_value = AO_DIST
    ao.only_local = local
    ao.samples = 16
    em = nt.nodes.new("ShaderNodeEmission")
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(ao.outputs["AO"], em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def bake_ao(coll, samples=64):
    """SQ_AO je Mesh der Collection backen. Jede Variante sieht dabei die Standard-Ausstattung
    der anderen Slots (deren Verdeckung ist die wahrscheinlichste)."""
    sc = bpy.context.scene
    engine = sc.render.engine
    sc.render.engine = "CYCLES"
    sc.cycles.samples = samples
    sc.cycles.device = "CPU"
    mats = {True: _ao_material(True), False: _ao_material(False)}
    vl = bpy.context.view_layer
    meshes = [ob for ob in coll.objects if ob.type == "MESH"]
    for ob in meshes:
        parts = ob.name.split("_")
        show_variants(**({parts[2]: parts[3]} if ob.name.startswith("SQ_V_") else {}))
        me = ob.data
        if "SQ_AO" in me.color_attributes:
            me.color_attributes.remove(me.color_attributes["SQ_AO"])
        attr = me.color_attributes.new("SQ_AO", "FLOAT_COLOR", "POINT")
        me.color_attributes.active_color = attr
        me.color_attributes.render_color_index = me.color_attributes.active_color_index
        old = [slot.material for slot in ob.material_slots]
        local = ob.name.startswith(AO_LOCAL)
        for slot in ob.material_slots:
            slot.material = mats[local]
        for o in vl.objects:
            o.select_set(False)
        ob.select_set(True)
        vl.objects.active = ob
        bpy.ops.object.bake(type="EMIT", target="VERTEX_COLORS")
        for slot, m in zip(ob.material_slots, old):
            slot.material = m
        vals = np.empty(len(attr.data) * 4, dtype=np.float32)
        attr.data.foreach_get("color", vals)
        ao = vals.reshape(-1, 4)[:, 0]
        v = np.clip(1.0 - AO_STRENGTH * (1.0 - ao), AO_FLOOR, 1.0)
        attr.data.foreach_set("color", np.column_stack((v, v, v, np.ones_like(v))).astype(np.float32).ravel())
    for m in mats.values():
        bpy.data.materials.remove(m)
    sc.render.engine = engine
    show_variants()


def show_ao(on=True):
    """Blender-Vorschau: SQ_AO auf die Grundfarbe multiplizieren (wie three.js). Vor dem glTF-
    Export wieder ausschalten — der Exporter erkennt die Mix-Knoten nicht als Grundfarbe."""
    for mat in {s.material for ob in bpy.data.objects if ob.name.startswith("SQ_") and ob.type == "MESH"
                for s in ob.material_slots if s.material}:
        nt = mat.node_tree
        bsdf = next(nd for nd in nt.nodes if nd.type == "BSDF_PRINCIPLED")
        base = _socket(bsdf, "Base Color")
        mix = nt.nodes.get("SQ_AO_Mix")
        if mix is not None:
            base.default_value = mix.inputs["A"].default_value
            nt.nodes.remove(nt.nodes["SQ_AO_Attr"])
            nt.nodes.remove(mix)
        if on:
            attr = nt.nodes.new("ShaderNodeVertexColor")
            attr.name, attr.layer_name = "SQ_AO_Attr", "SQ_AO"
            mix = nt.nodes.new("ShaderNodeMix")
            mix.name, mix.data_type, mix.blend_type = "SQ_AO_Mix", "RGBA", "MULTIPLY"
            mix.inputs["Factor"].default_value = 1.0
            mix.inputs["A"].default_value = base.default_value
            nt.links.new(attr.outputs["Color"], mix.inputs["B"])
            nt.links.new(mix.outputs["Result"], base)


def tri_count(ob):
    if ob.type != "MESH":
        return 0
    ob.data.calc_loop_triangles()
    return len(ob.data.loop_triangles)


def fork_report(P):
    """Abgeleitete Vorderbau-Maße zum Gegenprüfen mit echten Rädern (in mm): Einbaulänge
    (Steuerrohr-Unterkante → Achse), Gabel-Vorlauf und Nachlauf."""
    sd, fa, ht_bot = P["steer_down"], P["fa"], P["ht_bot"]
    along = (fa - ht_bot).dot(sd)
    offset = ((fa - ht_bot) - sd * along).length
    ha = math.radians(G["head_angle"])
    trail = (G["wheel_r"] * math.cos(ha) - offset) / math.sin(ha)
    return {"fork_length": round(along * 1000), "fork_offset": round(offset * 1000), "trail": round(trail * 1000)}


def collection_name(family):
    return "SQ_Bike_" + {"mtb": "MTB"}.get(family, family.capitalize())


def build(style=None, family=None, ao=True):
    style = style or STYLE
    family = family or FAMILY
    assert style in STYLES, style
    assert family in FAMILIES, family
    use_family(family)
    PIVOTS.clear()
    for name in FAMILIES:   # immer nur EIN Rad in der Szene — die Objektnamen sind für alle gleich
        if name != family:
            old = bpy.data.collections.get(collection_name(name))
            if old is not None:
                for ob in list(old.all_objects):
                    bpy.data.objects.remove(ob, do_unlink=True)
                bpy.data.collections.remove(old)
    coll = reset_collection(collection_name(family))
    M = materials(style)
    M["style"] = style
    surfaces(M)
    P = geometry_points()
    root = bpy.data.objects.new("SQ_Bike", None)
    root.empty_display_type = "ARROWS"
    root.empty_display_size = 0.3
    coll.objects.link(root)
    place(root, (0.0, 0.0, 0.0), None)
    root["sq_geometry"] = json.dumps(G)
    root["sq_variants"] = json.dumps({"slots": VARIANTS, "default": DEFAULT})
    root["sq_style"] = style
    root["sq_family"] = family
    frame = build_frame(P, M, coll, root)
    steer = build_steer(P, M, coll, root)
    wheel_f = build_wheel("SQ_Wheel_F", P["fa"], G["front_hub_half"], M, coll, steer, rear=False)
    wheel_r = build_wheel("SQ_Wheel_R", P["ra"], G["rear_hub_half"], M, coll, root, rear=True)
    build_wheel_variants(M, coll, {"F": (wheel_f, P["fa"], False), "R": (wheel_r, P["ra"], True)})
    build_bars(P, M, coll, steer)
    build_brakes(P, M, coll, steer, frame, wheel_f, wheel_r)
    build_crank(P, M, coll, root)
    build_chain(P, M, coll, root)
    anchor("SQ_Anchor_BB", coll, P["bb"], root)
    if ao:
        bake_ao(coll)
    tris = {ob.name: tri_count(ob) for ob in coll.objects if ob.type == "MESH"}
    show_variants()
    # Dreiecke eines Rads mit Standard-Ausstattung (was die App tatsächlich zeichnet)
    shown = sum(n for name, n in tris.items() if not bpy.data.objects[name].hide_render)
    return {"family": family, "objects": len(coll.objects), "tris": tris, "tris_default_bike": shown,
            "geometry": fork_report(P)}


if __name__ == "__main__":
    print(json.dumps(build(), indent=1))
