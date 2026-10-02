// Echter Welt-Raum-Avatar auf der Home-Karte (MapHome.tsx, showMapAvatar3D) — ein
// MapLibre CustomLayerInterface statt eines DOM-Markers.
//
// Der vorherige Ansatz (maplibregl.Marker + Avatar3D per Portal ins Marker-Element)
// war ein FLACHES Sprite in Bildschirm-Pixeln: MapLibre hält DOM-Marker bewusst auf
// konstanter Pixelgröße, unabhängig vom Zoom — wie jeder Kartenpunkt (Leaflet, Google
// Maps, …). Nutzer-Feedback (02.10.2026): wirkt beim Zoomen "schwebend"/unverankert,
// weil es eben kein echtes Objekt in der 3D-Welt der Karte ist, anders als die
// extrudierten Vektor-Gebäude.
//
// Dieser Layer rendert dieselbe three.js-Szene (geteilte Lade-/Färbe-/Rig-Logik aus
// avatar3dLoader.ts) stattdessen DIREKT mit MapLibres eigener Kamera-/Projektionsmatrix,
// sodass die Figur exakt wie die echten 3D-Gebäude skaliert/perspektiviert — kein
// Sprite mehr.
//
// WICHTIG (02.10.2026, per Playwright gegen map.project() als Referenz nachgemessen):
// die klassische Mapbox-GL-JS-"Add a 3D model"-Anleitung übergibt der Kamera
// `matrix`/`mercatorMatrix` und erwartet dafür NORMIERTE MercatorCoordinate-Einheiten
// ([0,0] nw … [1,1] se) roh, ohne weitere Skalierung. Diese MapLibre-Version (5.x)
// liefert an CustomLayerInterface.render() stattdessen `modelViewProjectionMatrix` —
// die erwartet MapLibres interne Welt-PIXEL-Koordinaten (mercatorFraction × worldSize,
// worldSize = 512 × 2^zoom), NICHT die rohen [0,1]-Werte. Verifiziert, indem der
// Kartenmittelpunkt (map.getCenter() == unsere Position) durch map.project() auf den
// erwarteten Bildschirmmittelpunkt UND durch dieselbe Matrix×worldSize-Rechnung auf
// NDC (0,0) abgebildet wurde — beides deckte sich erst mit der worldSize-Skalierung.
//
// Modell-Konvention: glTF/three.js ist Y-up; Mercator-Weltraum ist Z-up (vgl.
// blenderToThree in avatar3d.ts für die analoge Blender→three-Konvertierung). Die
// Standard-Rotation rotateX=90° dreht Y-up ins Z-up-Weltkoordinatensystem.

import * as THREE from "three";
import * as maplibregl from "maplibre-gl";
import { loadAvatar, type Built } from "../avatar3dLoader";
import type { AvatarLook } from "../avatar3d";

const TILE_SIZE = 512; // MapLibre-Konstante (Transform._tileSize) — worldSize = TILE_SIZE × 2^zoom.

export class AvatarMapLayer implements maplibregl.CustomLayerInterface {
  id = "sq-avatar-3d-layer";
  type = "custom" as const;
  renderingMode = "3d" as const;

  private map: maplibregl.Map | null = null;
  private renderer: THREE.WebGLRenderer | null = null;
  private readonly scene = new THREE.Scene();
  private readonly camera = new THREE.PerspectiveCamera();
  private readonly modelGroup = new THREE.Group();

  private lngLat: [number, number] | null = null; // [lng, lat]
  private headingDeg = 0;
  private built: Built | null = null;
  private pendingLook: AvatarLook | null = null;
  private loadingKey = "";
  // Echte Modellhöhe in Metern (Box3 übers geladene GLB, Y-up/unrotiert) — Fallback
  // bis zum ersten geladenen Modell. Braucht's für die Bildschirm-Pixel-Obergrenze unten.
  private modelHeightMeters = 1.8;

  constructor() {
    this.scene.add(this.modelGroup);
    this.scene.add(new THREE.HemisphereLight("#c9d2ff", "#1a1a24", 1.1));
    const sun = new THREE.DirectionalLight("#fff2e6", 2.2);
    sun.position.set(1.2, 2.2, 1.6);
    this.scene.add(sun);
    const fillCyan = new THREE.DirectionalLight("#34d9ff", 1.4);
    fillCyan.position.set(-1.8, 1.4, -1.2);
    this.scene.add(fillCyan);
    const fillPurple = new THREE.DirectionalLight("#b16bff", 0.6);
    fillPurple.position.set(-0.5, 0.4, 2.5);
    this.scene.add(fillPurple);
  }

  /** Geografische Position (Füße/Rad-Mitte) — bei jedem GPS-Fix aufrufen. */
  setPosition(lngLat: [number, number]) {
    this.lngLat = lngLat;
    this.map?.triggerRepaint();
  }

  /** Fahrtrichtung (° von Nord) fürs spätere Ausrichten der Figur — optional. */
  setHeading(deg: number) {
    this.headingDeg = deg;
    this.map?.triggerRepaint();
  }

  // TEMP-DEBUG (02.10.2026): Figur bleibt auf dem Pi trotz clearDepth() unsichtbar —
  // live sichtbarer Zustand statt weiter blind an Konstanten drehen. Wieder raus,
  // sobald geklärt ist, woran es liegt.
  debugInfo(): string {
    return JSON.stringify(
      {
        lngLat: this.lngLat,
        hasRenderer: !!this.renderer,
        hasBuilt: !!this.built,
        zoom: this.map?.getZoom().toFixed(2) ?? null,
        renderCalls: this.renderCalls,
        lastRenderOk: this.lastRenderOk,
        ...this.debugState,
      },
      null,
      1,
    );
  }
  private renderCalls = 0;
  private lastRenderOk = false;
  private debugState: Record<string, unknown> = {};

  /** Aussehen setzen/ändern — lädt bei Bedarf neu, verwirft alte GLB-Instanzen sauber. */
  setLook(look: AvatarLook | null) {
    if (!look) return;
    const key = JSON.stringify(look);
    if (key === this.loadingKey) return;
    this.loadingKey = key;
    this.pendingLook = look;
    void loadAvatar(look)
      .then((built) => {
        // Zwischenzeitlich nochmal geändert (schnelles Umkleiden) → dieses Ergebnis verwerfen.
        if (this.pendingLook !== look) {
          built.dispose();
          return;
        }
        this.built?.dispose();
        this.built = built;
        this.modelGroup.clear();
        this.modelGroup.add(built.root);
        const height = new THREE.Box3().setFromObject(built.root).getSize(new THREE.Vector3()).y;
        if (height > 0) this.modelHeightMeters = height;
        this.map?.triggerRepaint();
      })
      .catch((e) => console.error("[AvatarMapLayer] Avatar konnte nicht geladen werden:", e));
  }

  onAdd(map: maplibregl.Map, gl: WebGLRenderingContext | WebGL2RenderingContext) {
    this.map = map;
    this.renderer = new THREE.WebGLRenderer({
      canvas: map.getCanvas(),
      context: gl,
      antialias: true,
    });
    this.renderer.autoClear = false;
    this.renderer.toneMapping = THREE.NeutralToneMapping;
  }

  onRemove() {
    this.built?.dispose();
    this.built = null;
    this.renderer = null;
    this.map = null;
  }

  render(_gl: WebGLRenderingContext | WebGL2RenderingContext, options: maplibregl.CustomRenderMethodInput) {
    this.renderCalls++;
    if (!this.renderer || !this.lngLat || !this.built || !this.map) {
      this.lastRenderOk = false;
      return;
    }
    this.lastRenderOk = true;

    const merc = maplibregl.MercatorCoordinate.fromLngLat(
      { lng: this.lngLat[0], lat: this.lngLat[1] },
      0,
    );
    // modelViewProjectionMatrix erwartet Welt-PIXEL-Koordinaten, keine normierten
    // [0,1]-MercatorCoordinate-Werte (s. Kopfkommentar) — darum × worldSize.
    const worldSize = TILE_SIZE * Math.pow(2, this.map.getZoom());
    const tx = merc.x * worldSize;
    const ty = merc.y * worldSize;
    const tz = (merc.z ?? 0) * worldSize;
    const cameraMatrix = new THREE.Matrix4().fromArray(options.modelViewProjectionMatrix);

    // Meter → Welt-Pixel an dieser Breite: macht die Figur in jedem Zoom real-weltgroß
    // (skaliert korrekt mit), statt auf eine feste Bildschirmgröße geklammert zu sein.
    // 1:1 real-weltgroß ist bei Stadt-Zoom (~16-18) nur 2-3 Bildschirmpixel hoch —
    // technisch korrekt, aber als Spielfigur unbrauchbar klein. ×SIZE_BOOST vergrößert
    // sie dafür.
    //
    // Problem (Nutzer-Report 02.10.2026): weil SIZE_BOOST strikt proportional zu
    // worldSize (also zu 2^zoom) skaliert, wuchs die Figur beim Reinzoomen auf dem
    // Bildschirm SCHNELLER als Gebäude nebenan — die gekippte Kamera (pitch 48°)
    // vergrößert ein hohes, aufrecht stehendes Objekt beim Näherrücken überproportional
    // stärker als einen flachen Gebäude-Grundriss (Perspektiv-/Dolly-Effekt). Statt das
    // über eine weitere geratene Konstante zu kompensieren: wir messen direkt aus der
    // echten Kameramatrix, wie viele Bildschirm-Pixel ein Meter HIER/JETZT ergibt
    // (lokale Ableitung der Projektion über einen 1-Meter-Testpunkt) und kappen danach
    // hart auf eine Bildschirm-Pixel-Obergrenze — das greift unabhängig davon, warum die
    // Perspektive nichtlinear ist, und bleibt beim Rauszoomen weiterhin proportional
    // kleiner (SIZE_BOOST bleibt dann meist unter der Kappung).
    const SIZE_BOOST = 6;
    const oneMeterWorld = merc.meterInMercatorCoordinateUnits() * worldSize;
    const probeBase = new THREE.Vector4(tx, ty, tz, 1).applyMatrix4(cameraMatrix);
    const probeUp = new THREE.Vector4(tx, ty, tz + oneMeterWorld, 1).applyMatrix4(cameraMatrix);
    const canvas = this.map.getCanvas();
    const ndcYBase = probeBase.w !== 0 ? probeBase.y / probeBase.w : 0;
    const ndcYUp = probeUp.w !== 0 ? probeUp.y / probeUp.w : 0;
    const pxPerMeter = Math.abs(ndcYUp - ndcYBase) * 0.5 * canvas.height;

    const MAX_AVATAR_PX = 70; // höchstens so groß wie das Gebäude daneben (Nutzervorgabe 02.10.2026) — Startwert, bei Bedarf nachjustieren.
    const estimatedPx = this.modelHeightMeters * SIZE_BOOST * pxPerMeter;
    const effectiveBoost = estimatedPx > MAX_AVATAR_PX ? SIZE_BOOST * (MAX_AVATAR_PX / estimatedPx) : SIZE_BOOST;
    const metersToWorld = oneMeterWorld * effectiveBoost;

    // Y-up (glTF/three) → Z-up (Mercator-Weltraum) + optionale Blickrichtung um die
    // (noch Y-up-) Hochachse des Modells.
    const rotateUp = new THREE.Matrix4().makeRotationAxis(new THREE.Vector3(1, 0, 0), Math.PI / 2);
    const rotateHeading = new THREE.Matrix4().makeRotationAxis(
      new THREE.Vector3(0, 1, 0),
      THREE.MathUtils.degToRad(this.headingDeg),
    );

    const modelMatrix = new THREE.Matrix4()
      .makeTranslation(tx, ty, tz)
      .scale(new THREE.Vector3(metersToWorld, -metersToWorld, metersToWorld))
      .multiply(rotateUp)
      .multiply(rotateHeading);

    // TEMP-DEBUG: wo landet die reine Position (ohne Modell-Rotation/-Skalierung) in
    // NDC? Außerhalb [-1,1] x/y → Figur ist schlicht nicht im Bild, egal was sonst
    // stimmt. screenPt = Referenz über die öffentliche map.project()-API.
    const screenPt = this.map.project({ lng: this.lngLat[0], lat: this.lngLat[1] });
    this.debugState = {
      ndcY: +ndcYBase.toFixed(2),
      screenPt: { x: Math.round(screenPt.x), y: Math.round(screenPt.y) },
      canvas: { w: canvas.width, h: canvas.height },
      pxPerMeter: +pxPerMeter.toFixed(2),
      estimatedPx: +estimatedPx.toFixed(1),
      effectiveBoost: +effectiveBoost.toFixed(2),
      metersToWorld: +metersToWorld.toExponential(2),
    };

    this.camera.projectionMatrix = cameraMatrix.multiply(modelMatrix);

    this.renderer.resetState();
    // clearDepth() wieder drin (02.10.2026, zweite Runde): kurz rausgenommen, weil es
    // die Figur über nähere Gebäude legte — aber ohne das ist sie auf dem Pi mit
    // echten Gebäude-Tiles komplett unsichtbar (vom Nutzer gegengetestet: raus → weg,
    // rein → sichtbar, zweimal reproduziert). Tiefenpuffer-Verdeckung ist also ein
    // echter Faktor, nicht nur das frühere Deploy-Timing-Problem — vermutlich liegt
    // unsere errechnete Tiefe nicht exakt genug auf den echten Gebäude-/Boden-Ebenen,
    // um normal dagegen zu testen. "Immer sichtbar" ist für eine Spielfigur wichtiger
    // als korrekt verdeckt — mit SIZE_BOOST jetzt bei 6 statt 20 fällt das Obenauf-
    // Liegen deutlich weniger auf, weil sie Gebäude nicht mehr überragt.
    this.renderer.clearDepth();
    this.renderer.render(this.scene, this.camera);
    this.map.triggerRepaint();
  }
}
