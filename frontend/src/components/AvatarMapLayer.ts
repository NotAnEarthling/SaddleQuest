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
        setLookCalls: this.setLookCalls,
        loading: !!this.loadingKey,
        lastLoadError: this.lastLoadError,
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
  // TEMP-DEBUG: letzter Lade-Fehlschlag im Klartext, statt nur hasBuilt:false ohne Grund.
  private setLookCalls = 0;
  private lastLoadError: string | null = null;

  /** Aussehen setzen/ändern — lädt bei Bedarf neu, verwirft alte GLB-Instanzen sauber. */
  setLook(look: AvatarLook | null) {
    this.setLookCalls++;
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
        this.lastLoadError = null;
        this.map?.triggerRepaint();
      })
      .catch((e) => {
        this.lastLoadError = String(e?.message ?? e);
        console.error("[AvatarMapLayer] Avatar konnte nicht geladen werden:", e);
        // Fehlgeschlagen → loadingKey wieder frei, damit ein späterer setLook-Aufruf mit
        // demselben Look (z. B. Re-Render) es erneut versuchen kann statt für immer zu hängen.
        if (this.loadingKey === key) this.loadingKey = "";
      });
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
    // Versuch 1 (Nutzer-Report 02.10.2026, Runde A): reine worldSize-Proportionalität
    // ließ die Figur beim Reinzoomen schneller wachsen als Gebäude nebenan.
    // Versuch 2 (Runde B, verworfen): pro Frame über einen 1-Meter-Testpunkt gegen die
    // echte Kameramatrix gemessen, wie viele Bildschirm-Pixel 1 Meter HIER/JETZT ergibt,
    // und linear auf die volle (viel größere) Modellhöhe hochgerechnet. Das Ergebnis war
    // beim Reinzoomen (Figur nah an der stark gekippten Kamera, pitch 48°) WILD falsch —
    // die lineare Hochrechnung von "Pixel pro Meter an der Bodenlinie" auf die komplette
    // skalierte Modellhöhe bricht in Kameranähe zusammen (Messwert sagte ~70px voraus,
    // real sichtbar waren ~20px) — Live-Matrix-Messung war hier numerisch zu fragil.
    //
    // Jetzt (Runde C): kein Live-Messen mehr — die Welt-Pixel-GRÖSSE wird schlicht ab
    // einem Referenz-Zoom eingefroren (worldSize für die Größenberechnung gekappt, NICHT
    // für die Position — die Figur bleibt an ihrer echten GPS-Position). Bis
    // WORLD_SIZE_CAP_ZOOM wächst/schrumpft sie proportional mit (Nutzerwunsch: kein
    // starres Sprite), danach bleibt ihre Welt-Pixel-Größe konstant statt weiter zu
    // wachsen — monoton, keine Matrix-Messung, kann nicht mehr verkehrt herum reagieren.
    const SIZE_BOOST = 6;
    // Nutzer-Report (02.10.2026, Runde F): zwischen Zoom 17 und 19 wirkte die Figur
    // komplett eingefroren (keine Größenänderung beim Zoomen) UND insgesamt zu klein —
    // "kann gut doppelt so groß sein und wird breiter/schmaler beim raus und rein
    // zoomen". WORLD_SIZE_CAP_ZOOM war mit 17 zu niedrig für den Bereich, in dem
    // tatsächlich getestet wird — auf 19 angehoben, damit die Gesamtgröße über den
    // ganzen typischen Zoom-Bereich hinweg weiter mitwächst/-schrumpft (bei Zoom 19 jetzt
    // automatisch ~4× größer als vorher, mehr als die gewünschte Verdopplung). Erst
    // jenseits von Zoom 19 wird die Welt-Pixel-GRÖSSE eingefroren (verhindert weiterhin,
    // dass die Figur bei extremem Zoom größer als Gebäude wird).
    const WORLD_SIZE_CAP_ZOOM = 19;
    const cappedWorldSize = Math.min(worldSize, TILE_SIZE * Math.pow(2, WORLD_SIZE_CAP_ZOOM));
    const metersToWorld = merc.meterInMercatorCoordinateUnits() * cappedWorldSize * SIZE_BOOST;

    // Höhen-Dämpfung (Runde D) bleibt an Zoom 17 als Referenz hängen, UNABHÄNGIG vom
    // (jetzt höheren) WORLD_SIZE_CAP_ZOOM oben — die Nahfeld-Perspektiv-Verzerrung der
    // gekippten Kamera hängt an der tatsächlichen Kameranähe (= Zoom), nicht daran, ob
    // die Gesamtgröße gerade noch wächst oder schon eingefroren ist. Bei Zoom 17 praktisch
    // keine Dämpfung (vom Nutzer dort bestätigt), bei Zoom 19 Ratio ≈0,25 (ebenfalls dort
    // bestätigt) — das bleibt so, nur die Gesamtgröße (metersToWorld oben) wächst jetzt
    // zusätzlich bis Zoom 19 mit, statt schon bei 17 einzufrieren.
    const HEIGHT_DAMPING_REF_ZOOM = 17;
    const zoomBeyondHeightRef = Math.max(0, this.map.getZoom() - HEIGHT_DAMPING_REF_ZOOM);
    const heightMetersToWorld = metersToWorld * Math.pow(2, -zoomBeyondHeightRef);

    // Y-up (glTF/three) → Z-up (Mercator-Weltraum) + Blickrichtung um die (noch Y-up-)
    // Hochachse des Modells.
    //
    // Nutzer-Report (02.10.2026): Figur wirkt bei starkem Zoom "schmal/2D" — headingDeg
    // war bisher immer 0 (setHeading() wird nirgends aufgerufen), also eine FESTE
    // Welt-Ausrichtung. Dreht sich beim Pinch-Zoomen auf dem Handy nebenbei die
    // Kartenausrichtung (map.getBearing(), auf Touchscreens leicht unbeabsichtigt), zeigt
    // die Kamera die Figur plötzlich von vorne/hinten statt von der Seite — ein Rad wirkt
    // von vorne gesehen extrem schmal. Darum jetzt bearing hier gegenrechnen, damit die
    // Figur dem Betrachter unabhängig von der Kartendrehung immer dieselbe Seite zeigt
    // (bis echte Fahrtrichtung per setHeading() verdrahtet ist). Vorzeichen ungetestet
    // (kein echtes Vektor-Tile-Rendering im Sandbox) — ggf. umdrehen, falls es stattdessen
    // verstärkt statt kompensiert.
    const rotateUp = new THREE.Matrix4().makeRotationAxis(new THREE.Vector3(1, 0, 0), Math.PI / 2);
    const bearing = this.map.getBearing();
    const rotateHeading = new THREE.Matrix4().makeRotationAxis(
      new THREE.Vector3(0, 1, 0),
      THREE.MathUtils.degToRad(this.headingDeg + bearing),
    );

    const modelMatrix = new THREE.Matrix4()
      .makeTranslation(tx, ty, tz)
      .scale(new THREE.Vector3(metersToWorld, -metersToWorld, heightMetersToWorld))
      .multiply(rotateUp)
      .multiply(rotateHeading);

    // TEMP-DEBUG: wo landet die reine Position (ohne Modell-Rotation/-Skalierung) in
    // NDC? Außerhalb [-1,1] x/y → Figur ist schlicht nicht im Bild, egal was sonst
    // stimmt. screenPt = Referenz über die öffentliche map.project()-API.
    const posOnly = new THREE.Vector4(tx, ty, tz, 1).applyMatrix4(cameraMatrix);
    const screenPt = this.map.project({ lng: this.lngLat[0], lat: this.lngLat[1] });
    const canvas = this.map.getCanvas();
    this.debugState = {
      ndc: { x: +(posOnly.x / posOnly.w).toFixed(2), y: +(posOnly.y / posOnly.w).toFixed(2) },
      screenPt: { x: Math.round(screenPt.x), y: Math.round(screenPt.y) },
      canvas: { w: canvas.width, h: canvas.height },
      bearing: +bearing.toFixed(1),
      zoomCapActive: worldSize > cappedWorldSize,
      metersToWorld: +metersToWorld.toExponential(2),
      heightMetersToWorld: +heightMetersToWorld.toExponential(2),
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
