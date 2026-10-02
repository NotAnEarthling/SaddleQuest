// 3D-Avatar: Fahrer + Rad in der Standpose (hinter dem Rad, Hand auf Sattel und Lenker),
// zusammengesetzt aus den GLB-Teilen unter public/models/ (art/3d/export_glb.py).
// WAS geladen/gefärbt wird, entscheidet avatar3d.ts (rein, getestet) — hier nur three.js.
//
// Zusammenbau: base.glb bringt Skelett + Körper + Pose-Clip; jedes getragene Teil kommt
// als eigene Datei mit demselben Skelett und wird per Knochen-NAMEN ans Basis-Skelett
// gebunden. Geladen wird nur, was die Figur trägt (Karte/Handy!), jede Datei nur einmal.
//
// Performance (Pi-Build + schwächere Handys): frameloop="demand" — die Pose ist statisch,
// gezeichnet wird nur nach einer Änderung oder beim Drehen; kein Postprocessing.

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Canvas, useThree } from "@react-three/fiber";
import * as THREE from "three";
// Bewusst NICHT @react-three/drei: Für die eine Drehsteuerung musste Rollup das ganze
// drei-Paket einlesen — der Frontend-Build auf dem Pi (Heap 512 MB) lief damit in einen
// Out-of-Memory (gemessen 02.10.2026). three bringt die Steuerung selbst mit.
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { loadAvatar, type Built } from "../avatar3dLoader";
import type { AvatarLook } from "../avatar3d";

// Karte: Kamera aus der Blickrichtung der Ansicht so weit zurücksetzen, dass Figur UND Rad
// komplett ins kleine Marker-Bild passen (Hüllkugel) — unabhängig von Körperbau, Helm, Figur.
function FitCamera({ object, from, to }: { object: THREE.Object3D | null; from: [number, number, number]; to: [number, number, number] }) {
  const camera = useThree((s) => s.camera) as THREE.PerspectiveCamera;
  const size = useThree((s) => s.size);
  const invalidate = useThree((s) => s.invalidate);
  useLayoutEffect(() => {
    if (!object || size.width === 0 || size.height === 0) return;
    object.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(object);
    if (box.isEmpty()) return;
    const sphere = box.getBoundingSphere(new THREE.Sphere());
    const vHalf = THREE.MathUtils.degToRad(camera.fov / 2);
    const hHalf = Math.atan(Math.tan(vHalf) * (size.width / size.height));
    const dist = (sphere.radius * 1.05) / Math.sin(Math.min(vHalf, hHalf));
    const dir = new THREE.Vector3(...from).sub(new THREE.Vector3(...to)).normalize();
    camera.position.copy(sphere.center).addScaledVector(dir, dist);
    camera.lookAt(sphere.center);
    camera.updateProjectionMatrix();
    invalidate();
  }, [object, camera, size.width, size.height, invalidate, from, to]);
  return null;
}

// Editor: mit der Maus/dem Finger drehen; gezeichnet wird nur bei Bewegung (frameloop demand).
function Orbit({ target }: { target: [number, number, number] }) {
  const camera = useThree((s) => s.camera);
  const dom = useThree((s) => s.gl.domElement);
  const invalidate = useThree((s) => s.invalidate);
  useEffect(() => {
    const controls = new OrbitControls(camera, dom);
    controls.target.set(...target);
    controls.enablePan = false;
    controls.minDistance = 1.4;
    controls.maxDistance = 5;
    controls.maxPolarAngle = Math.PI * 0.53;
    controls.update();
    const redraw = () => invalidate();
    controls.addEventListener("change", redraw);
    invalidate();
    return () => {
      controls.removeEventListener("change", redraw);
      controls.dispose();
    };
  }, [camera, dom, invalidate, target]);
  return null;
}

function Redraw({ token }: { token: unknown }) {
  const invalidate = useThree((s) => s.invalidate);
  useEffect(() => {
    invalidate();
  }, [token, invalidate]);
  return null;
}

const VIEW = {
  editor: { position: [1.5, 1.35, 2.85] as [number, number, number], fov: 34, target: [0, 0.82, 0.12] as [number, number, number] },
  // "map": Name ist historisch — der GPS-Marker auf der Karte rendert längst über
  // AvatarMapLayer.ts (Welt-Raum-Layer), nicht mehr über dieses Canvas. Dieser Variant
  // heißt weiter so, treibt aber nur noch die kleinen Ring-Badges (Spiegel-Kopf,
  // Karten-HUD-Icon unten rechts) — darum frontal statt des alten Schrägblicks von
  // schräg oben (Nutzerwunsch, 02.10.2026: "frontal, nicht schräg").
  map: { position: [0, 1.3, 3] as [number, number, number], fov: 30, target: [0, 0.9, 0] as [number, number, number] },
};

export default function Avatar3D({ look, variant = "editor" }: { look: AvatarLook | null; variant?: "editor" | "map" }) {
  const [built, setBuilt] = useState<Built | null>(null);
  const [error, setError] = useState<string | null>(null);
  const current = useRef<Built | null>(null);
  const lookKey = look ? JSON.stringify(look) : "";

  useEffect(() => {
    if (!look) return;
    let alive = true;
    (async () => {
      try {
        const next = await loadAvatar(look);
        if (!alive) return;
        const prev = current.current;
        current.current = next;
        setBuilt(next);
        setError(null);
        prev?.dispose();
      } catch (e) {
        if (alive) setError(e instanceof Error ? e.message : String(e));
      }
    })();
    return () => {
      alive = false;
    };
    // lookKey fasst look inhaltlich zusammen — neue Objekt-Identität allein baut nicht neu
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lookKey]);

  useEffect(
    () => () => {
      current.current?.dispose();
      current.current = null;
    },
    [],
  );

  const view = VIEW[variant];
  return (
    <div className={`sq-avatar3d sq-avatar3d-${variant}`} aria-label={variant === "editor" ? "3D-Ansicht deiner Figur" : undefined} aria-hidden={variant === "map" ? true : undefined}>
      <Canvas
        frameloop="demand"
        dpr={[1, 1.75]}
        camera={{ position: view.position, fov: view.fov, near: 0.05, far: 50 }}
        gl={{ antialias: true, alpha: true }}
        onCreated={({ gl }) => {
          gl.toneMapping = THREE.NeutralToneMapping;
        }}
        style={{ background: "transparent" }}
      >
        <hemisphereLight args={["#c9d2ff", "#1a1a24", 1.1]} />
        <directionalLight position={[1.2, 2.2, 1.6]} intensity={2.2} color="#fff2e6" />
        <directionalLight position={[-1.8, 1.4, -1.2]} intensity={1.4} color="#34d9ff" />
        <directionalLight position={[-0.5, 0.4, 2.5]} intensity={0.6} color="#b16bff" />
        {variant === "editor" ? (
          <Orbit target={view.target} />
        ) : (
          <FitCamera object={built?.root ?? null} from={view.position} to={view.target} />
        )}
        {built && <primitive object={built.root} />}
        <Redraw token={built} />
      </Canvas>
      {!built && !error && <div className="sq-avatar3d-status">3D-Figur lädt…</div>}
      {error && variant === "editor" && <div className="sq-avatar3d-status">3D-Figur nicht verfügbar ({error})</div>}
    </div>
  );
}
