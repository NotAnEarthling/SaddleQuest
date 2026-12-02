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
import { approachAngle, mapYawRad, nextMotion, sunLight, sunPosition, type AvatarLook, type Motion } from "../avatar3d";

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
  private headingDeg: number | null = null;
  private motion: Motion = "idle";
  private speed = 0;
  private yaw: number | null = null; // aktuelle (geglättete) Modell-Drehung, rad
  private readonly clock = new THREE.Clock();
  private readonly sun = new THREE.DirectionalLight("#fff2e6", 2.2);
  private sunShadow = 0; // 0..1, aus sunLight()
  private sunDirModel = new THREE.Vector3(0, 1, 0); // Richtung zur Sonne im Modellraum (y oben)
  private sunCheckedAt = -Infinity;
  // Schatten am Boden: die Figur ein zweites Mal, entlang des Sonnenlichts auf den Boden
  // gequetscht und halbdurchsichtig schwarz (planarer Schatten — billig, kein Schatten-
  // Durchlauf im mit MapLibre geteilten GL-Kontext). depthWrite + gleiche Tiefe auf dem Boden
  // verhindern, dass sich überlappende Dreiecke doppelt abdunkeln.
  private readonly shadowMaterial = new THREE.MeshBasicMaterial({
    color: 0x000000,
    transparent: true,
    opacity: 0.3,
    depthWrite: true,
    // Alle Schatten-Dreiecke liegen in derselben Ebene: nur das erste je Pixel zählt,
    // sonst addiert sich die Deckkraft überlappender Teile zu Streifen.
    depthFunc: THREE.LessDepth,
  });
  // Weicher Kontaktschatten direkt unter Rad und Füßen — erdet die Figur auch dann, wenn
  // der Sonnenschatten hinter ihr liegt (Sonne im Rücken der Kamera) oder nachts ganz fehlt.
  private readonly contact = contactShadow();
  private built: Built | null = null;
  private pendingLook: AvatarLook | null = null;
  private loadingKey = "";

  constructor() {
    this.scene.add(this.modelGroup);
    this.scene.add(this.contact);
    this.scene.add(new THREE.HemisphereLight("#c9d2ff", "#1a1a24", 1.1));
    // Sonne nach echter Uhrzeit und Position (sunLight in avatar3d.ts), je Bild nachgeführt
    this.scene.add(this.sun);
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

  /** Fahrtrichtung (° von Nord, im Uhrzeigersinn) — null = unbekannt. In Bewegung zeigt das
   *  Rad dorthin; im Stand schaut die Figur zur Kamera (mapYawRad in avatar3d.ts). */
  setHeading(deg: number | null) {
    this.headingDeg = deg;
    this.map?.triggerRepaint();
  }

  /** GPS-Tempo (m/s) → Stehen / Schieben / Fahren (mit Hysterese) + Clip-Tempo. */
  setSpeed(speed: number) {
    this.speed = Number.isFinite(speed) ? Math.max(0, speed) : 0;
    this.motion = nextMotion(this.motion, this.speed);
    this.built?.setMotion(this.motion, this.speed);
    this.map?.triggerRepaint();
  }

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
        // Drehpunkt = Tretlager: so dreht sich das Rad um sich selbst statt um die Füße
        // der Standpose (die stehen ~30 cm daneben, mit SIZE_BOOST fast 2 m).
        this.modelGroup.position.set(-built.pivot.x, 0, -built.pivot.z); // Höhe bleibt: Räder am Boden
        // Kontaktschatten unter die Mitte von Rad + Figur und so groß wie deren Grundfläche
        this.modelGroup.updateMatrixWorld(true);
        const box = new THREE.Box3().setFromObject(this.modelGroup);
        const c = box.getCenter(new THREE.Vector3());
        const size = box.getSize(new THREE.Vector3());
        this.contact.position.set(c.x, 0.001, c.z);
        this.contact.scale.set(size.x * 1.15, 1, size.z * 1.4);
        built.setMotion(this.motion, this.speed);
        this.map?.triggerRepaint();
      })
      .catch((e) => {
        console.error("[AvatarMapLayer] Avatar konnte nicht geladen werden:", e);
        // Fehlgeschlagen → loadingKey wieder frei, damit ein späterer setLook-Aufruf mit
        // demselben Look (z. B. Re-Render) es erneut versuchen kann statt für immer zu hängen.
        if (this.loadingKey === key) this.loadingKey = "";
      });
  }

  /** Sonnenstand höchstens alle 30 s neu rechnen (ändert sich langsam). */
  private updateSun() {
    const now = performance.now();
    if (!this.lngLat || now - this.sunCheckedAt < 30_000) return;
    this.sunCheckedAt = now;
    const light = sunLight(sunPosition(new Date(), this.lngLat[1], this.lngLat[0]));
    const [east, north, up] = light.dir;
    // Ost/Nord/Oben → Modellraum: x = Ost, y = Oben, z = Süd (siehe modelMatrix: rotateUp +
    // Spiegelung der Mercator-y-Achse, die nach Süden zeigt)
    this.sunDirModel.set(east, up, -north).normalize();
    this.sun.color.set(light.color);
    this.sun.intensity = light.intensity;
    this.sunShadow = light.shadow;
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

  render(gl: WebGLRenderingContext | WebGL2RenderingContext, options: maplibregl.CustomRenderMethodInput) {
    if (!this.renderer || !this.lngLat || !this.built || !this.map) return;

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
    //
    // 06.10.2026: Mit den Bewegungs-Clips gibt es jetzt echte Fahrtrichtung (setHeading aus
    // MapHome). In Bewegung zeigt das Rad in Fahrtrichtung (welt-fest), im Stand schaut die
    // Figur zur Kamera — Vorzeichen nachgerechnet statt geraten (mapYawRad in avatar3d.ts:
    // die Spiegelung S(m,−m,h) dreht den Drehsinn um, darum −bearing statt +bearing).
    // Zwischen beiden wird weich übergeblendet, sonst springt die Figur beim Anhalten.
    const dt = Math.min(0.1, this.clock.getDelta());
    this.built.update(dt);
    const rotateUp = new THREE.Matrix4().makeRotationAxis(new THREE.Vector3(1, 0, 0), Math.PI / 2);
    const target = mapYawRad(this.motion, this.headingDeg, this.map.getBearing());
    this.yaw = this.yaw === null ? target : approachAngle(this.yaw, target, 1 - Math.exp(-dt * 6));
    const rotateHeading = new THREE.Matrix4().makeRotationAxis(new THREE.Vector3(0, 1, 0), this.yaw);

    this.updateSun();
    // Die Szene dreht sich mit der Figur (rotateHeading) — die Sonne steht aber fest am Himmel:
    // Richtung in Modell-Koordinaten gegen die Drehung zurückrechnen.
    this.sun.position.copy(this.sunDirModel).applyAxisAngle(new THREE.Vector3(0, 1, 0), -this.yaw).multiplyScalar(5);

    const modelMatrix = new THREE.Matrix4()
      .makeTranslation(tx, ty, tz)
      .scale(new THREE.Vector3(metersToWorld, -metersToWorld, heightMetersToWorld))
      .multiply(rotateUp)
      .multiply(rotateHeading);

    this.camera.projectionMatrix = cameraMatrix.multiply(modelMatrix);

    this.renderer.resetState();
    // Nutzer-Report (02.10.2026, Runde G): mit clearDepth() wird die Figur IMMER
    // obenauf gezeichnet, auch über Gebäuden, die eigentlich davor liegen — "scheint
    // durch die Gebäude". clearDepth() löscht den gesamten Tiefenpuffer kurz vor dem
    // Zeichnen, inklusive der von MapLibre bereits geschriebenen Gebäude-Tiefenwerte,
    // wodurch die Figur jeden Tiefenvergleich automatisch gewinnt.
    //
    // clearDepth() wurde ursprünglich eingeführt, weil die Figur OHNE es komplett
    // unsichtbar war (zweimal vom Nutzer bestätigt) — vermutlich war Tiefentest/-schreiben
    // dabei nicht sauber aktiv (resetState() synchronisiert nur three.js' eigenen
    // State-Cache mit dem echten GL-State, setzt aber nichts explizit). Jetzt also kein
    // clearDepth() mehr, dafür Tiefentest/-schreiben explizit über den rohen GL-Kontext
    // erzwingen, statt uns auf den impliziten State zu verlassen — falls das die
    // eigentliche Ursache war, bleibt die Verdeckung durch Gebäude jetzt korrekt UND die
    // Figur bleibt trotzdem sichtbar. Ungetestet gegen echte Gebäude-Tiles (Sandbox ohne
    // PMTiles) — falls die Figur wieder unsichtbar wird, sofort zurückmelden.
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LEQUAL);
    gl.depthMask(true);
    if (this.sunShadow > 0) {
      // Planarer Schatten: Punkt p → p − L · (p.y / L.y), knapp über dem Boden (y = 2 mm).
      // L im Modellraum ohne Fahrtrichtung → gegen die Figuren-Drehung zurückdrehen.
      const L = this.sun.position.clone().normalize();
      const flatten = new THREE.Matrix4().set(
        1, -L.x / L.y, 0, 0,
        0, 0, 0, 0.002,
        0, -L.z / L.y, 1, 0,
        0, 0, 0, 1,
      );
      const proj = this.camera.projectionMatrix.clone();
      this.camera.projectionMatrix.multiply(flatten);
      this.shadowMaterial.opacity = this.sunShadow;
      this.scene.overrideMaterial = this.shadowMaterial;
      const lights = this.scene.children.filter((c) => (c as THREE.Light).isLight);
      lights.forEach((l) => (l.visible = false));
      this.contact.visible = false;
      // Die abgeflachte Matrix ergibt ein entartetes Sichtvolumen — three würde damit
      // einzelne Teile wegschneiden. Für diesen Durchgang Frustum-Culling aus.
      const culled: THREE.Object3D[] = [];
      this.scene.traverse((o) => {
        if (o.frustumCulled) {
          o.frustumCulled = false;
          culled.push(o);
        }
      });
      this.renderer.render(this.scene, this.camera);
      culled.forEach((o) => (o.frustumCulled = true));
      lights.forEach((l) => (l.visible = true));
      this.contact.visible = true;
      this.scene.overrideMaterial = null;
      this.camera.projectionMatrix.copy(proj);
    }
    this.renderer.render(this.scene, this.camera);
    this.map.triggerRepaint();
  }
}

/** Ovaler, weich auslaufender Fleck am Boden (y knapp über 0), längs zum Rad. */
function contactShadow(): THREE.Mesh {
  const size = 64;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext("2d")!;
  const g = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  g.addColorStop(0, "rgba(0,0,0,1)");
  g.addColorStop(0.5, "rgba(0,0,0,0.55)");
  g.addColorStop(1, "rgba(0,0,0,0)");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, size, size);
  const mesh = new THREE.Mesh(
    new THREE.PlaneGeometry(1, 1).rotateX(-Math.PI / 2),
    new THREE.MeshBasicMaterial({
      map: new THREE.CanvasTexture(canvas),
      transparent: true,
      opacity: 0.4,
      depthWrite: false,
    }),
  );
  mesh.position.y = 0.001; // Größe und Lage setzt das Laden der Figur (Grundfläche)
  mesh.renderOrder = -1;
  return mesh;
}
