// 3D-Charakter-Rig (Baustelle hinter showMapAvatar3D, §features.ts) — ersetzt
// später den Punkt auf der Karte: steigt aufs Rad beim Fahren, schiebt es beim
// Laufen (Nutzerwunsch, 01.10.2026).
//
// Rumpf UND Rad sind noch Platzhalter-Primitive (Kapsel+Kugel+Zylinder) — keine
// echten Meshes. Ready Player Me ist tot (Netflix-Übernahme, Dez. 2025 → Shutdown
// 31.01.2026, recherchiert) — stattdessen kommen beide als fertige CC0-Assets
// (kostenlos, gemeinfrei, self-hosted als Datei im Repo statt Cloud-API):
// Körper vrsl. Quaternius' „Universal Base Characters Kit", Rad noch offen. Sobald
// die Dateien da sind, laden dieselben Gruppen ein <primitive object={gltf.scene}/>
// statt der Platzhalter-Meshes — Zustandsmaschine/IK bleiben unverändert.
// Absichtlich schon jetzt gebaut, obwohl die Assets fehlen — Pose-Anwendung und
// Karten-Integration sind unabhängig davon klärbar.
//
// Bewegung kommt aus characterRigMotion.ts (reine Funktion, eigene Tests,
// echte Zweigelenk-IK fürs Treten) — hier wird nur noch auf Three.js-Objekte
// angewendet. Farben/Glow bewusst aus den bestehenden Design-Tokens
// (styles.css: --color-accent/--color-accent-2, „cyber cycling") — keine neue
// Palette.
//
// Performance (Pi-Build + schwächere Handys, CLAUDE.md): kein Postprocessing/
// Bloom-Pass — der Neon-Effekt kommt rein aus emissiven Materialien. dpr
// gedeckelt, Geometrie bewusst grobschlächtig (das Rig wird klein auf der
// Karte dargestellt, Details fielen ohnehin weg).

import { useMemo, useRef } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import * as THREE from "three";
import { isSeated, poseFor, RIG_DIMS, type RiderState } from "../characterRigMotion";

const ACCENT = "#b16bff"; // --color-accent
const ACCENT2 = "#34d9ff"; // --color-accent-2
const DEG = THREE.MathUtils.degToRad;

function neonMat(color: string, intensity = 0.55) {
  return <meshStandardMaterial color={color} emissive={color} emissiveIntensity={intensity} metalness={0.25} roughness={0.45} />;
}

function Wheel({ x }: { x: number }) {
  return (
    <mesh position={[x, 0.18, 0]} rotation={[Math.PI / 2, 0, 0]}>
      <torusGeometry args={[0.18, 0.018, 8, 24]} />
      {neonMat(ACCENT2, 0.6)}
    </mesh>
  );
}

// Grobes, aber erkennbares Rad-Skelett: zwei Räder, Rahmen-Dreieck, Lenker,
// Sattel. Kein echtes Fahrrad-Modell — ein lesbarer Platzhalter (§3: lieber
// ehrlich reduziert als ein schlechter Annäherungsversuch ans echte Ding).
function Bike() {
  return (
    <group>
      <Wheel x={-0.34} />
      <Wheel x={0.3} />
      <mesh position={[-0.12, 0.3, 0]} rotation={[0, 0, DEG(24)]}>
        <cylinderGeometry args={[0.012, 0.012, 0.42, 6]} />
        {neonMat(ACCENT)}
      </mesh>
      <mesh position={[0.1, 0.3, 0]} rotation={[0, 0, DEG(-28)]}>
        <cylinderGeometry args={[0.012, 0.012, 0.32, 6]} />
        {neonMat(ACCENT)}
      </mesh>
      <mesh position={[-0.05, 0.43, 0]}>
        <cylinderGeometry args={[0.012, 0.012, 0.22, 6]} />
        {neonMat(ACCENT)}
      </mesh>
      {/* Sattel */}
      <mesh position={[-0.05, 0.54, 0]}>
        <boxGeometry args={[0.1, 0.02, 0.05]} />
        {neonMat(ACCENT2, 0.4)}
      </mesh>
      {/* Lenker */}
      <mesh position={[0.3, 0.48, 0]}>
        <boxGeometry args={[0.02, 0.09, 0.2]} />
        {neonMat(ACCENT2, 0.5)}
      </mesh>
    </group>
  );
}

// Ein Glied (Arm — bleibt EIN Segment; am Lenker/Idle bewegt sich dort nichts,
// das Rig wird klein dargestellt, ein Ellbogen fiele optisch nicht auf).
function Limb({ length, radius = 0.028 }: { length: number; radius?: number }) {
  return (
    <mesh position={[0, -length / 2, 0]}>
      <cylinderGeometry args={[radius, radius * 0.8, length, 6]} />
      {neonMat("#e9ecfb", 0.15)}
    </mesh>
  );
}

// Ein Bein: Oberschenkel als drehbare Gruppe (hipDeg um die Hüfte), darin das
// Knie als verschachtelte Gruppe (kneeDeg, Drehpunkt am unteren Ende des
// Oberschenkels) mit dem Unterschenkel drin. Zwei echte Gelenke, keine grobe
// Ein-Segment-Näherung — nötig, weil der Fuß beim Treten einem Kreis folgt
// (characterRigMotion.ts: twoBoneIK), nicht nur einer Pendelbewegung.
function Leg({
  thighRef,
  kneeRef,
  position,
}: {
  thighRef: React.RefObject<THREE.Group | null>;
  kneeRef: React.RefObject<THREE.Group | null>;
  position: [number, number, number];
}) {
  return (
    <group ref={thighRef} position={position}>
      <Limb length={RIG_DIMS.thigh} radius={0.032} />
      <group ref={kneeRef} position={[0, -RIG_DIMS.thigh, 0]}>
        <Limb length={RIG_DIMS.shin} radius={0.026} />
      </group>
    </group>
  );
}

function Rider({ state }: { state: RiderState }) {
  const hipsRef = useRef<THREE.Group>(null);
  const leftThighRef = useRef<THREE.Group>(null);
  const leftKneeRef = useRef<THREE.Group>(null);
  const rightThighRef = useRef<THREE.Group>(null);
  const rightKneeRef = useRef<THREE.Group>(null);
  const leftArmRef = useRef<THREE.Group>(null);
  const rightArmRef = useRef<THREE.Group>(null);

  const seatOffset = useMemo(
    () => (isSeated(state) ? new THREE.Vector3(-0.05, 0.56, 0) : new THREE.Vector3(0.46, 0.34, 0)),
    [state],
  );

  useFrame(({ clock }) => {
    const pose = poseFor(state, clock.elapsedTime);
    if (leftThighRef.current) leftThighRef.current.rotation.x = DEG(pose.leftLegDeg);
    if (rightThighRef.current) rightThighRef.current.rotation.x = DEG(pose.rightLegDeg);
    // Knie biegt rückwärts relativ zur Oberschenkel-Richtung — Vorzeichen ggf.
    // nachjustieren, sobald das Rig sichtbar geprüft werden kann (hier nicht
    // möglich, kein WebGL-Rendering in dieser Umgebung).
    if (leftKneeRef.current) leftKneeRef.current.rotation.x = DEG(-pose.leftKneeDeg);
    if (rightKneeRef.current) rightKneeRef.current.rotation.x = DEG(-pose.rightKneeDeg);
    if (leftArmRef.current) leftArmRef.current.rotation.x = DEG(pose.leftArmDeg);
    if (rightArmRef.current) rightArmRef.current.rotation.x = DEG(pose.rightArmDeg);
    if (hipsRef.current) {
      hipsRef.current.position.set(seatOffset.x, seatOffset.y + pose.bob, seatOffset.z);
      hipsRef.current.rotation.z = DEG(-pose.lean);
    }
  });

  return (
    <group ref={hipsRef}>
      {/* Rumpf — Platzhalter, wird durch das CC0-Körper-Mesh ersetzt (siehe
          Datei-Kopfkommentar) */}
      <mesh position={[0, 0.16, 0]}>
        <capsuleGeometry args={[0.07, 0.2, 4, 8]} />
        {neonMat(ACCENT, 0.3)}
      </mesh>
      <mesh position={[0, 0.34, 0]}>
        <sphereGeometry args={[0.055, 12, 10]} />
        {neonMat("#e9ecfb", 0.2)}
      </mesh>
      <group ref={leftArmRef} position={[-0.08, 0.26, 0.02]}>
        <Limb length={0.18} />
      </group>
      <group ref={rightArmRef} position={[0.08, 0.26, -0.02]}>
        <Limb length={0.18} />
      </group>
      <Leg thighRef={leftThighRef} kneeRef={leftKneeRef} position={[-0.05, 0.02, 0.03]} />
      <Leg thighRef={rightThighRef} kneeRef={rightKneeRef} position={[0.05, 0.02, -0.03]} />
    </group>
  );
}

function Rig({ state }: { state: RiderState }) {
  return (
    <group>
      <Bike />
      <Rider state={state} />
    </group>
  );
}

export default function CharacterRig3D({
  state,
  sizePx = 96,
}: {
  state: RiderState;
  sizePx?: number;
}) {
  return (
    <div style={{ width: sizePx, height: sizePx, pointerEvents: "none" }} aria-hidden="true">
      <Canvas
        camera={{ position: [0.95, 0.55, 1.05], fov: 34 }}
        dpr={[1, 1.5]}
        gl={{ antialias: true, alpha: true }}
        style={{ background: "transparent" }}
      >
        <ambientLight intensity={0.55} color="#9b8cff" />
        <directionalLight position={[1, 2, 1]} intensity={0.9} color={ACCENT2} />
        <directionalLight position={[-1, 0.6, -1]} intensity={0.4} color={ACCENT} />
        <Rig state={state} />
      </Canvas>
    </div>
  );
}
