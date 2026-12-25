// Porträt des 3D-Avatars fürs Home-Bildschirm-Widget (17.12.2026).
//
// Der Pi kann die Figur nicht rendern (keine GPU, kein Blender) — darum zeichnet das
// Gerät, das die Figur ohnehin zeigt, einmal ein Standbild in einen eigenen, unsichtbaren
// WebGL-Renderer und schickt es als PNG an /me/widget/portrait. Die Widgets der
// Android- und iOS-App holen es angemeldet ab; der öffentliche Feed liefert es nur aus,
// solange der Nutzer ihn eingeschaltet hat.
//
// Neu hochgeladen wird nur, wenn sich der Look geändert hat (Schlüssel in localStorage),
// damit die Karte/der Spiegel nicht bei jedem Öffnen ein Bild rendert.

import { useEffect } from "react";
import * as THREE from "three";
import { disposeStudioEnvironment, environmentFor, figureBox, gfxLevel, studioLights } from "./lib/gfx3d";
import * as api from "./api";
import { loadAvatar } from "./avatar3dLoader";
import type { AvatarLook } from "./avatar3d";

/** Kantenlänge des Porträts [px] — scharf genug fürs große Widget, klein genug für den Pi. */
export const PORTRAIT_SIZE = 512;

const SYNC_KEY = "sq.widgetPortrait.v1";

/** Stabiler Schlüssel eines Looks — ändert er sich, braucht das Widget ein neues Bild. */
export function portraitKey(look: AvatarLook): string {
  return `${PORTRAIT_SIZE}|${JSON.stringify(look)}`;
}

/** Zeichnet Fahrer + Rad in der Standpose frontal auf transparentem Grund als PNG. */
export async function renderPortrait(look: AvatarLook, size = PORTRAIT_SIZE): Promise<Blob> {
  const built = await loadAvatar(look);
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, preserveDrawingBuffer: true });
  try {
    renderer.setPixelRatio(1);
    renderer.setSize(size, size, false);
    renderer.setClearColor(0x000000, 0);
    renderer.toneMapping = THREE.NeutralToneMapping;

    // Dasselbe Licht, dieselbe Umgebung und derselbe Schatten wie die 3D-Ansicht
    // (lib/gfx3d.ts), damit das Widget die Figur so zeigt, wie man sie in der App kennt.
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFShadowMap;
    const level = gfxLevel();
    const scene = new THREE.Scene();
    const lights = studioLights();
    lights.setLevel(level);
    built.setGfx(level, environmentFor(renderer, level));
    scene.add(lights.group, built.root);
    lights.fit(built.root);

    // Kamera leicht schräg von vorn, so weit zurück, dass Figur UND Rad ganz ins Bild passen.
    const camera = new THREE.PerspectiveCamera(30, 1, 0.05, 50);
    const box = figureBox(built.root); // ohne Boden/Schattenfänger
    const center = box.getCenter(new THREE.Vector3());
    const extent = box.getSize(new THREE.Vector3());
    // Halbe Bildhöhe, die gebraucht wird: Höhe der Figur oder (schräg gesehen) die Radlänge.
    const half = (Math.max(extent.y, Math.hypot(extent.x, extent.z) * 0.85) / 2) * 1.06;
    const dist = half / Math.tan(THREE.MathUtils.degToRad(15)) + Math.max(extent.x, extent.z) / 2;
    const dir = new THREE.Vector3(0.55, 0.2, 1).normalize();
    camera.position.copy(center).addScaledVector(dir, dist);
    camera.lookAt(center);
    camera.updateProjectionMatrix();

    renderer.render(scene, camera);
    return await new Promise<Blob>((resolve, reject) =>
      canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("Porträt leer"))), "image/png"),
    );
  } finally {
    disposeStudioEnvironment(renderer);
    renderer.dispose();
    built.dispose();
  }
}

/** Porträt rendern und hochladen; merkt sich den Look, damit es nicht doppelt passiert. */
export async function uploadPortrait(look: AvatarLook): Promise<api.WidgetSettings> {
  const png = await renderPortrait(look);
  const settings = await api.uploadWidgetPortrait(png);
  try {
    localStorage.setItem(SYNC_KEY, portraitKey(look));
  } catch {
    /* gesperrter Speicher: dann wird beim nächsten Mal eben neu hochgeladen */
  }
  return settings;
}

function lastKey(): string | null {
  try {
    return localStorage.getItem(SYNC_KEY);
  } catch {
    return null;
  }
}

/**
 * Hält das Widget-Porträt aktuell: Hat sich der Look seit dem letzten Hochladen
 * geändert, wird still neu gerendert (für die App-Widgets jedes Nutzers). Fehler bleiben still — das
 * Widget zeigt dann eben das alte Bild.
 */
export function useWidgetPortraitSync(look: AvatarLook | null): void {
  const key = look ? portraitKey(look) : null;
  useEffect(() => {
    if (!look || !key || key === lastKey()) return;
    let alive = true;
    // Kurz warten: Seiten bauen den Look in mehreren Schritten auf — nur der
    // stehende Stand wird gerendert.
    const timer = setTimeout(() => {
      if (alive) uploadPortrait(look).catch(() => undefined);
    }, 1500);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
    // key fasst den Look inhaltlich zusammen
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
}
