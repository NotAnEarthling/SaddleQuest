// Licht für den 3D-Avatar in Avatar3D.tsx (Editor, Spiegel, kleine Karten-Kachel).
// Die Figur AUF der Karte (AvatarMapLayer.ts) behält ihr eigenes, einfaches Licht: sie teilt
// sich den GL-Kontext mit MapLibre, und ihre Kamera steckt komplett in der Projektions-
// matrix — Spiegelungen der Umgebung wären dort falsch ausgerichtet; bei ~50 px Größe
// sieht man den Unterschied ohnehin nicht. Phase 1 von „Plan:
// Fotorealistischer Avatar“ (02.12.2026): Ohne Umgebungslicht wirkt auch der beste Stoff
// wie Plastik — Glanz, Sheen und Rauheit brauchen etwas, das sie spiegeln können.
//
// - Umgebungslicht: three.js' RoomEnvironment (ein prozeduraler, heller Raum), einmal je
//   Renderer vorgefiltert (PMREM). Kein HDR-Download, keine Datei, kein Lizenzthema.
// - Hauptlicht mit weichem Schatten (nur Editor/Spiegel): Arme werfen Schatten aufs Trikot,
//   die Figur steht mit Kontaktschatten auf dem Boden statt zu schweben.
// - Die Neon-Akzentlichter (Cyan/Violett) bleiben als Markenzeichen, nur schwächer.
import * as THREE from "three";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";

export const ENV_INTENSITY = 0.3;

const envCache = new WeakMap<THREE.WebGLRenderer, THREE.Texture>();

/** Vorgefiltertes Umgebungslicht für diesen Renderer (einmal erzeugt, danach aus dem Cache). */
export function avatarEnvironment(renderer: THREE.WebGLRenderer): THREE.Texture {
  let tex = envCache.get(renderer);
  if (!tex) {
    const pmrem = new THREE.PMREMGenerator(renderer);
    const room = new RoomEnvironment();
    tex = pmrem.fromScene(room, 0.04).texture;
    room.dispose();
    pmrem.dispose();
    envCache.set(renderer, tex);
  }
  return tex;
}

/** Richtungslichter der Figur. `shadows`: Hauptlicht wirft weiche Schatten (Figur ≈ 2 m). */
export function avatarLights(shadows: boolean): THREE.Object3D[] {
  const hemi = new THREE.HemisphereLight("#dfe3f5", "#1a1a24", 0.35);
  const key = new THREE.DirectionalLight("#fff2e6", 2.8);
  key.position.set(1.4, 2.4, 1.2);
  if (shadows) {
    key.castShadow = true;
    key.shadow.mapSize.set(2048, 2048);
    const c = key.shadow.camera;
    c.left = c.bottom = -1.3;
    c.right = c.top = 1.3;
    c.near = 0.5;
    c.far = 8;
    key.shadow.bias = -0.0004;
    key.shadow.normalBias = 0.02; // grobe Haut-Dreiecke: ohne das „Schattenakne“ auf den Schultern
    key.shadow.radius = 4;
  }
  const cyan = new THREE.DirectionalLight("#34d9ff", 0.5);
  cyan.position.set(-1.8, 1.4, -1.2);
  const violet = new THREE.DirectionalLight("#b16bff", 0.45);
  violet.position.set(-0.5, 0.4, 2.5);
  return [hemi, key, cyan, violet];
}

/** Alle Meshes der Figur werfen und empfangen Schatten (Arm aufs Trikot, Kinn auf den Hals). */
export function castAvatarShadows(root: THREE.Object3D) {
  root.traverse((o) => {
    if ((o as THREE.Mesh).isMesh) {
      o.castShadow = true;
      o.receiveShadow = true;
    }
  });
}

/** Unsichtbarer Boden, der nur den Schatten zeigt (Kontaktschatten unter den Füßen). */
export function shadowCatcher(): THREE.Mesh {
  const ground = new THREE.Mesh(
    new THREE.CircleGeometry(1.6, 48).rotateX(-Math.PI / 2),
    new THREE.ShadowMaterial({ opacity: 0.32, transparent: true }),
  );
  ground.receiveShadow = true;
  ground.renderOrder = -1;
  return ground;
}
