# Prozedurale Stoff-Detailtextur (Funktions-Trikot: feiner Polyester-Strick), kachelbar.
# Erzeugt frontend/public/models/fabric/knit_n.png (Tangenten-Normal, RG) — die App legt sie
# als feines Detail über die Normal-Map des Kleidungsstücks (avatar3dLoader.applyFabric).
# Eigene Erzeugung statt Scan: keine Lizenzfragen, winzige Datei, beliebig neu erzeugbar.
#   python art/textures/fabric_knit.py
import os

import numpy as np
from PIL import Image

N = 256            # Kachel in Pixeln
WALES = 8          # Maschenstäbchen je Kachel (quer)
COURSES = 10       # Maschenreihen je Kachel (längs)
rng = np.random.default_rng(7)

y, x = np.mgrid[0:N, 0:N] / N
# Rechte Masche: je Maschenstäbchen zwei schräg gestellte Fadenschenkel („V“) als runde
# Wülste, die zum Zellrand hin auf null auslaufen — so bleibt die Kachel ohne Kanten.
u = (x * WALES * 2) % 1.0      # Position im halben Stäbchen (ein Schenkel), 0..1
v = (y * COURSES) % 1.0
side = np.where(((x * WALES * 2) // 1) % 2 == 0, 1.0, -1.0)   # linker/rechter Schenkel
ang = np.radians(28) * side
a = (u - 0.5) * np.cos(ang) - (v - 0.5) * np.sin(ang) * 0.8
b = (u - 0.5) * np.sin(ang) + (v - 0.5) * np.cos(ang) * 0.8
r2 = (a / 0.42) ** 2 + (b / 0.5) ** 2
h = np.sqrt(np.clip(1 - r2, 0, 1))


def tile_noise(freq, amp):
    """Kachelbares Rauschen (Fourier mit ganzzahligen Frequenzen)."""
    out = np.zeros((N, N))
    for _ in range(24):
        fx, fy = rng.integers(-freq, freq + 1, 2)
        ph = rng.uniform(0, 2 * np.pi)
        out += np.cos(2 * np.pi * (fx * x + fy * y) + ph)
    return out / 24 * amp


h += tile_noise(40, 0.12) + tile_noise(6, 0.12)       # Faserflaum + ungleichmäßige Spannung
h -= h.min()
h /= h.max()

depth = 2.0  # Steilheit (Pixel-Gradient → Normal)
gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * depth
gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * depth
n = np.dstack([-gx, gy, np.ones_like(gx)])
n /= np.linalg.norm(n, axis=2, keepdims=True)
rgb = ((n * 0.5 + 0.5) * 255).round().astype(np.uint8)

out = os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "public", "models", "fabric")
os.makedirs(out, exist_ok=True)
Image.fromarray(rgb).save(os.path.join(out, "knit_n.png"), optimize=True)
print("ok", os.path.getsize(os.path.join(out, "knit_n.png")))
