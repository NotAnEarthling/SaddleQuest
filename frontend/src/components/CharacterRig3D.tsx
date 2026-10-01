// 3D-Charakter-Rig (Baustelle hinter showMapAvatar3D, §features.ts) — ersetzt
// später den Punkt auf der Karte: steigt aufs Rad beim Fahren, schiebt es beim
// Laufen (Nutzerwunsch, 01.10.2026).
//
// Der Rumpf ist noch ein Platzhalter-Primitiv (Kapsel + Kugel + Gliedmaßen aus
// Zylindern) — kein echtes Mesh. Er wird ersetzt, sobald die Ready-Player-Me-
// Subdomain steht: dann lädt dieselbe Gruppe ein <primitive object={gltf.scene}/>
// statt der Platzhalter-Meshes, Rad + Zustandsmaschine bleiben unverändert.
// Absichtlich schon jetzt gebaut, obwohl der Avatar fehlt — Rad-Geometrie,
// Pose-Anwendung und Karten-Integration sind unabhängig davon klärbar.
//
// Bewegung kommt aus characterRigMotion.ts (reine Funktion, eigene Tests) —
// hier wird nur noch auf Three.js-Objekte angewendet. Farben/Glow bewusst aus
// den bestehenden Design-Tokens (styles.css: --color-accent/--color-accent-2,
// „cyber cycling") — keine neue Palette.
//
// Performance (Pi-Build + schwächere Handys, CLAUDE.md): kein Postprocessing/
// Bloom-Pass — der Neon-Effekt kommt rein aus emissiven Materialien. dpr
// gedeckelt, Geometrie bewusst grobschlächtig (das Rig wird klein auf der
// Karte dargestellt, Details fielen ohnehin weg).

import { useMemo, useRef } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import * as THREE from "three";
import { isSeated, poseFor, type RiderState } from "../characterRigMotion";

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

// Ein Glied (Ober-/Unterschenkel bzw. Arm vereinfacht zu EINEM Segment — das
// Rig wird klein dargestellt, ein Kniegelenk fiele optisch ohnehin nicht auf).
function Limb({ length, radius = 0.028 }: { length: number; radius?: number }) {
  return (
    <mesh position={[0, -length / 2, 0]}>
      <cylinderGeometry args={[radius, radius * 0.8, length, 6]} />
      {neonMat("#e9ecfb", 0.15)}
    </mesh>
  );
}

function Rider({ state }: { state: RiderState }) {
  const hipsRef = useRef<THREE.Group>(null);
  const leftLegRef = useRef<THREE.Group>(null);
  const rightLegRef = useRef<THREE.Group>(null);
  const leftArmRef = useRef<THREE.Group>(null);
  const rightArmRef = useRef<THREE.Group>(null);

  const seatOffset = useMemo(
    () => (isSeated(state) ? new THREE.Vector3(-0.05, 0.56, 0) : new THREE.Vector3(0.46, 0.34, 0)),
    [state],
  );

  useFrame(({ clock }) => {
    const pose = poseFor(state, clock.elapsedTime);
    if (leftLegRef.current) leftLegRef.current.rotation.x = DEG(pose.leftLegDeg);
    if (rightLegRef.current) rightLegRef.current.rotation.x = DEG(pose.rightLegDeg);
    if (leftArmRef.current) leftArmRef.current.rotation.x = DEG(pose.leftArmDeg);
    if (rightArmRef.current) rightArmRef.current.rotation.x = DEG(pose.rightArmDeg);
    if (hipsRef.current) {
      hipsRef.current.position.set(seatOffset.x, seatOffset.y + pose.bob, seatOffset.z);
      hipsRef.current.rotation.z = DEG(-pose.lean);
    }
  });

  return (
    <group ref={hipsRef}>
      {/* Rumpf — Platzhalter, wird durch den RPM-Avatar ersetzt */}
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
      <group ref={leftLegRef} position={[-0.05, 0.02, 0.03]}>
        <Limb length={0.26} radius={0.032} />
      </group>
      <group ref={rightLegRef} position={[0.05, 0.02, -0.03]}>
        <Limb length={0.26} radius={0.032} />
      </group>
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
