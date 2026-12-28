import CoreLocation
import CoreMotion
import Foundation
import UIKit

/// Erkennt Alltagsfahrten (Arbeit, Uni, Einkauf) von selbst, auch wenn die App
/// im Hintergrund ist.
///
/// Ablauf:
/// 1. Im Ruhezustand läuft eine grobe Standortabfrage (Funkzelle/WLAN, kein
///    GPS). Sie hält die App im Hintergrund wach, damit der Bewegungssensor
///    den Beginn einer Fahrt sofort meldet. Kostet etwas Akku (Wunsch des
///    Nutzers 18.12.: lieber das, als dass der Anfang fehlt). Dazu als Netz die
///    „wesentliche Standortänderung": Sie startet die App wieder, falls iOS sie
///    beendet hat.
/// 2. Meldet der Bewegungssensor „Radfahren" (CoreMotion, auf dem Gerät) und
///    nicht zugleich „Gehen"/„Laufen", beginnt ein stiller Prüflauf: GPS läuft,
///    aber ohne Mitteilung. Erst wenn das GPS in `AutoRide.probeWindow` echtes
///    Radtempo zeigt, wird daraus eine Fahrt; sonst wird er still verworfen.
///    Grund (28.12.2026): Der Sensor meldete bei einem Einkauf zu Fuß „Radfahren".
/// 3. Bestätigt: GPS-Aufzeichnung im Hintergrund (blaue Anzeige oben), die
///    Punkte des Prüflaufs bleiben drin (Fahrtbeginn fehlt nicht).
/// 4. Fünf Minuten ohne Bewegung: Mitteilung „Pausieren oder beenden?". Pause
///    = sparsam orten, weiter ab 150 m Abstand oder wenn der Sensor wieder
///    Radfahren meldet, Ende nach 2 h. Ohne Antwort Ende nach 30 min Stillstand.
///    Drei Minuten im Auto/Zug: sofort Ende. Hält die Aufzeichnung den Grenzen
///    in `AutoRide` stand, kommt „Fahrt speichern?". Hochgeladen wird erst nach dem Ja.
///
/// Die erste Minute einer Fahrt fehlt meist: So lange braucht der Sensor, um
/// das Radfahren zu erkennen. War die Aufzeichnung zu kurz, kommt ein Hinweis.
@MainActor
final class RideDetector: NSObject, ObservableObject {
    static let shared = RideDetector()

    private static let enabledKey = "autoRide.enabled"
    private static let askedKey = "autoRide.asked"

    @Published private(set) var recording = false
    /// Nutzer hat auf die Aufzeichnungs-Mitteilung getippt: App fragt nach.
    @Published var askStop = false
    var isPaused: Bool { pausedAt != nil }
    /// Stiller Prüflauf: für den Nutzer läuft noch keine Fahrt.
    var isProbing: Bool { probing }

    private let location = CLLocationManager()
    private let motion = CMMotionActivityManager()
    private let altimeter = CMAltimeter()
    /// Letzter Barometerwert (relativ zum Start der Messung) und Versatz, damit
    /// nach einem App-Neustart (Messung beginnt wieder bei 0) die Kurve anschließt.
    private var relAlt: Double?
    private var relOffset: Double = 0

    private var points: [TrackPoint] = []
    private var startedAt: Date?
    /// Zuletzt Rad gefahren laut Sensor oder in Bewegung laut GPS (nicht im Auto).
    private var lastActive: Date?
    private var automotiveSince: Date?
    private var inVehicle = false
    private var watchdog: Timer?
    private var lastWakeCheck: Date?
    private var lastPersist: Date?
    /// Bezugspunkt, um Bewegung aus der Ortsveränderung zu erkennen.
    private var moveRef: CLLocation?
    /// Pause (vom Nutzer gewählt): GPS sparsam, keine Punkte, weiter bei Bewegung.
    private var pausedAt: Date?
    private var pauseAnchor: CLLocation?
    /// Wann die Frage „Pausieren oder beenden?" kam (nil = noch nicht gefragt).
    private var askedPauseAt: Date?
    /// Stiller Prüflauf: Sensor meldet Radfahren, das GPS muss es noch bestätigen.
    private var probing = false
    private var probeHits = 0
    /// Letzter verworfener Prüflauf (Sperre gegen ständiges Neustarten beim Gehen).
    private var probeFailedAt: Date?

    var enabled: Bool { UserDefaults.standard.bool(forKey: Self.enabledKey) }
    /// Wurde der Nutzer schon einmal gefragt, ob er das will?
    var asked: Bool { UserDefaults.standard.bool(forKey: Self.askedKey) }

    static var available: Bool { CMMotionActivityManager.isActivityAvailable() }

    override init() {
        super.init()
        location.delegate = self
        location.activityType = .fitness
    }

    /// Beim App-Start, auch beim stillen Start im Hintergrund durch iOS.
    func resume() {
        guard enabled, Self.available else { return }
        switch location.authorizationStatus {
        case .authorizedAlways:
            location.startMonitoringSignificantLocationChanges()
            if !recording { restoreOpenRide() }
            if !recording { startIdleUpdates() }
            startMotionUpdates()
        default:
            // „Beim Verwenden" oder „Nie": So schaltet man die Erkennung in den
            // iPhone-Einstellungen aus (steht so in der Datenschutzerklärung).
            if recording { finish() }
            location.stopUpdatingLocation()
            location.allowsBackgroundLocationUpdates = false
            location.stopMonitoringSignificantLocationChanges()
            motion.stopActivityUpdates()
        }
    }

    /// Nutzer hat „Einschalten" gewählt: Berechtigungen anfragen, dann loslegen.
    func enable() {
        UserDefaults.standard.set(true, forKey: Self.askedKey)
        UserDefaults.standard.set(true, forKey: Self.enabledKey)
        RideNotifications.requestPermission()
        // Erste Abfrage löst die Frage nach „Bewegung & Fitness" aus.
        motion.queryActivityStarting(from: Date().addingTimeInterval(-60), to: Date(), to: .main) { _, _ in }
        switch location.authorizationStatus {
        case .notDetermined, .authorizedWhenInUse:
            // iOS fragt das höchstens einmal. Wer es abgelehnt hat, muss es in den
            // Einstellungen ändern; dann meldet sich locationManagerDidChangeAuthorization.
            location.requestAlwaysAuthorization()
        default:
            resume()
        }
    }

    func decline() {
        UserDefaults.standard.set(true, forKey: Self.askedKey)
        UserDefaults.standard.set(false, forKey: Self.enabledKey)
    }

    // MARK: - Erkennen

    /// Grob und sparsam: hält die App im Hintergrund am Leben, ohne GPS.
    private func startIdleUpdates() {
        location.desiredAccuracy = kCLLocationAccuracyThreeKilometers
        location.distanceFilter = 500
        location.pausesLocationUpdatesAutomatically = false
        location.allowsBackgroundLocationUpdates = true
        location.showsBackgroundLocationIndicator = false
        location.startUpdatingLocation()
    }

    private func startMotionUpdates() {
        motion.startActivityUpdates(to: .main) { [weak self] activity in
            guard let self, let activity else { return }
            MainActor.assumeIsolated { self.handle(activity) }
        }
    }

    private func handle(_ activity: CMMotionActivity) {
        let now = Date()
        inVehicle = activity.automotive && activity.confidence != .low
        if inVehicle {
            if automotiveSince == nil { automotiveSince = now }
        } else {
            automotiveSince = nil
        }
        if Self.looksLikeCycling(activity) {
            lastActive = now
            if !recording { startProbe() } else if pausedAt != nil { resumeFromPause() }
        }
        if recording { checkEnd(now: now) }
    }

    /// „Radfahren" nur, wenn der Sensor nicht zugleich Gehen/Laufen/Stehen meldet.
    private static func looksLikeCycling(_ a: CMMotionActivity) -> Bool {
        a.cycling && !a.walking && !a.running && !a.stationary && a.confidence != .low
    }

    /// Prüflauf starten, außer gerade erst ist einer gescheitert.
    private func startProbe() {
        if let failed = probeFailedAt, Date().timeIntervalSince(failed) < AutoRide.probeCooldown { return }
        beginRecording(probe: true)
    }

    /// Von iOS geweckt (wesentliche Standortänderung): Fährt man gerade Rad?
    private func checkRecentCycling() {
        guard !recording, enabled else { return }
        // Ein paar Sekunden Hintergrundzeit erbitten, bis der Sensor antwortet.
        let task = UIApplication.shared.beginBackgroundTask(withName: "sq.ride-check")
        let since = Date().addingTimeInterval(-5 * 60)
        motion.queryActivityStarting(from: since, to: Date(), to: .main) { [weak self] activities, _ in
            MainActor.assumeIsolated {
                if let self, let last = activities?.last(where: { $0.confidence != .low && !$0.unknown }),
                   Self.looksLikeCycling(last) {
                    self.lastActive = Date()
                    self.startProbe()
                }
                UIApplication.shared.endBackgroundTask(task)
            }
        }
    }

    // MARK: - Aufzeichnen

    /// Nach einem Neustart der App: zwischengespeicherte Fahrt fortsetzen oder,
    /// wenn sie längst vorbei ist, abschließen (Mitteilung wie sonst auch).
    private func restoreOpenRide() {
        guard let open = OpenRide.load() else { return }
        points = open.points
        startedAt = open.startedAt
        lastActive = open.lastActive
        let now = Date()
        let over = open.pausedAt.map { now.timeIntervalSince($0) >= AutoRide.maxPause }
            ?? (now.timeIntervalSince(open.lastActive) >= AutoRide.autoEndAfter)
        if over {
            recording = true // damit finish() sauber durchläuft
            finish()
        } else {
            beginRecording(resume: true)
            if let p = open.pausedAt { enterPause(since: p) }
        }
    }

    private func beginRecording(resume: Bool = false, probe: Bool = false) {
        guard !recording else { return }
        recording = true
        probing = probe
        probeHits = 0
        if !resume {
            points = []
            startedAt = Date()
        }
        if lastActive == nil { lastActive = Date() }
        location.desiredAccuracy = kCLLocationAccuracyBest
        location.distanceFilter = kCLDistanceFilterNone // auch im Stand Fixes, damit das Ende erkannt wird
        location.pausesLocationUpdatesAutomatically = false
        if location.authorizationStatus == .authorizedAlways {
            location.allowsBackgroundLocationUpdates = true
            // Im Prüflauf noch keine blaue Anzeige: Es ist ja noch keine Fahrt.
            location.showsBackgroundLocationIndicator = !probe
        }
        location.startUpdatingLocation()
        startAltimeter(continuing: resume)
        if !probe { RideNotifications.recordingStarted() }
        // Falls im Stand keine Fixes mehr kommen: trotzdem regelmäßig aufs Ende prüfen.
        watchdog = Timer.scheduledTimer(withTimeInterval: 30, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.checkEnd(now: Date()) }
        }
    }

    private func record(_ locations: [CLLocation]) {
        if pausedAt != nil {
            // In der Pause nur schauen, ob man sich weit genug wegbewegt hat.
            if let anchor = pauseAnchor,
               let loc = locations.last(where: { $0.horizontalAccuracy >= 0 && $0.horizontalAccuracy <= 100 }),
               loc.distance(from: anchor) >= AutoRide.resumeDistanceM {
                resumeFromPause()
            }
            checkEnd(now: Date())
            return
        }
        for loc in locations where loc.horizontalAccuracy >= 0 && loc.horizontalAccuracy <= AutoRide.maxAccuracyM {
            var p = TrackPoint(loc)
            p.rel = relAlt.map { $0 + relOffset }
            points.append(p)
            // Nur saubere Fixes zählen als Bewegung: In Gebäuden springt GPS und
            // meldet sonst Tempo, obwohl man steht – dann endet die Fahrt nie.
            let trustedSpeed = loc.speedAccuracy >= 0 && loc.speedAccuracy <= 2.5
                && loc.horizontalAccuracy <= 25 && loc.speed >= AutoRide.movingSpeedMps
            // Zweiter Weg: echte Ortsveränderung gegenüber dem letzten genauen
            // Punkt (≥ 30 s alt), falls das Gerät kein verlässliches Tempo meldet.
            var displaced = false
            var displacedV: Double?
            if loc.horizontalAccuracy <= 25 {
                if let ref = moveRef, loc.timestamp.timeIntervalSince(ref.timestamp) >= 30 {
                    let v = loc.distance(from: ref) / loc.timestamp.timeIntervalSince(ref.timestamp)
                    displaced = v >= AutoRide.movingSpeedMps
                    displacedV = v
                    moveRef = loc
                } else if moveRef == nil {
                    moveRef = loc
                }
            }
            if (trustedSpeed || displaced) && !inVehicle {
                lastActive = max(lastActive ?? loc.timestamp, loc.timestamp)
            }
            if probing && !inVehicle {
                // Radtempo laut GPS: sauberes Tempo je Fix, oder die Ortsveränderung
                // über ≥ 30 s (zählt gleich voll, weil sie über viele Fixes gemittelt ist).
                if loc.speedAccuracy >= 0 && loc.speedAccuracy <= 2.5 && loc.horizontalAccuracy <= 25
                    && loc.speed >= AutoRide.probeSpeedMps {
                    probeHits += 1
                }
                if let v = displacedV, v >= AutoRide.probeSpeedMps { probeHits = AutoRide.probeFixes }
                if probeHits >= AutoRide.probeFixes { confirmProbe() }
            }
        }
        persistIfDue()
        checkEnd(now: Date())
    }

    /// GPS hat Radtempo gezeigt: Aus dem Prüflauf wird eine richtige Fahrt.
    private func confirmProbe() {
        probing = false
        probeFailedAt = nil
        if location.authorizationStatus == .authorizedAlways {
            location.showsBackgroundLocationIndicator = true
        }
        RideNotifications.recordingStarted()
        persistNow()
    }

    private func checkEnd(now: Date) {
        guard recording else { return }
        if probing {
            // Kein Radtempo in der Prüfzeit (Gehen, Einkaufswagen, Sensor-Irrtum): still verwerfen.
            if now.timeIntervalSince(startedAt ?? now) >= AutoRide.probeWindow { abandonProbe() }
            return
        }
        let inCar = automotiveSince.map { now.timeIntervalSince($0) >= AutoRide.automotiveStop } ?? false
        let tooLong = now.timeIntervalSince(startedAt ?? now) >= AutoRide.maxDuration + AutoRide.maxPause
        if inCar || tooLong { finish(); return }
        if let p = pausedAt {
            if now.timeIntervalSince(p) >= AutoRide.maxPause { finish() }
            return
        }
        let idle = now.timeIntervalSince(lastActive ?? now)
        if idle >= AutoRide.autoEndAfter {
            finish()
        } else if idle >= AutoRide.stopAfter {
            if askedPauseAt == nil {
                askedPauseAt = now
                RideNotifications.askPause()
            }
        } else if askedPauseAt != nil {
            // Weitergefahren, bevor jemand geantwortet hat: Frage zurückziehen.
            askedPauseAt = nil
            RideNotifications.clearPauseQuestion()
        }
    }

    /// Knopf „Pausieren".
    func pauseNow() {
        guard recording, pausedAt == nil else { return }
        enterPause(since: Date())
        persistNow()
    }

    private func enterPause(since: Date) {
        pausedAt = since
        askedPauseAt = nil
        pauseAnchor = points.last?.location
        RideNotifications.clearPauseQuestion()
        RideNotifications.paused()
        // Sparsam orten: reicht, um „losgefahren" zu erkennen.
        location.desiredAccuracy = kCLLocationAccuracyHundredMeters
        location.distanceFilter = 50
    }

    private func resumeFromPause() {
        pausedAt = nil
        pauseAnchor = nil
        lastActive = Date()
        location.desiredAccuracy = kCLLocationAccuracyBest
        location.distanceFilter = kCLDistanceFilterNone
        RideNotifications.recordingStarted()
        persistNow()
    }

    private func persistNow() {
        lastPersist = nil
        persistIfDue()
    }

    private func startAltimeter(continuing: Bool) {
        guard CMAltimeter.isRelativeAltitudeAvailable() else { return }
        relAlt = nil
        // Fortgesetzte Fahrt: dort weitermachen, wo der letzte Punkt war.
        relOffset = continuing ? (points.last(where: { $0.rel != nil })?.rel ?? 0) : 0
        altimeter.startRelativeAltitudeUpdates(to: .main) { [weak self] data, _ in
            guard let self, let data else { return }
            MainActor.assumeIsolated { self.relAlt = data.relativeAltitude.doubleValue }
        }
    }

    /// Höchstens alle 15 s schreiben: genug, dass beim Beenden der App fast nichts fehlt.
    /// Im Prüflauf nichts: Nach einem Neustart soll daraus keine Fahrt werden.
    private func persistIfDue() {
        guard !probing else { return }
        let now = Date()
        if let last = lastPersist, now.timeIntervalSince(last) < 15 { return }
        lastPersist = now
        OpenRide(points: points, startedAt: startedAt ?? now, lastActive: lastActive ?? now, pausedAt: pausedAt).save()
    }

    /// Beim Öffnen der App: Ist die Fahrt längst vorbei?
    func checkEndNow() { checkEnd(now: Date()) }

    /// Knopf „Fahrt beenden" in der Mitteilung.
    func stopNow() {
        guard recording else { RideNotifications.recordingEnded(); return }
        finish(manual: true)
    }

    /// Prüflauf ohne Radtempo: alles verwerfen, ohne Mitteilung, zurück in den Wartemodus.
    private func abandonProbe() {
        probeFailedAt = Date()
        stopRecording()
        points = []
        lastActive = nil
        automotiveSince = nil
        startedAt = nil
    }

    private func finish(manual: Bool = false) {
        if probing {
            // Noch keine bestätigte Fahrt (z. B. von Hand beendet): still verwerfen.
            abandonProbe()
            return
        }
        stopRecording()
        finishTrack(manual: manual)
    }

    /// Aufzeichnung abschalten und zurück in den Wartemodus (Punkte bleiben).
    private func stopRecording() {
        recording = false
        probing = false
        probeHits = 0
        lastPersist = nil
        moveRef = nil
        pausedAt = nil
        pauseAnchor = nil
        askedPauseAt = nil
        OpenRide.clear()
        RideNotifications.recordingEnded()
        watchdog?.invalidate()
        watchdog = nil
        altimeter.stopRelativeAltitudeUpdates()
        relAlt = nil
        relOffset = 0
        location.showsBackgroundLocationIndicator = false
        if enabled && location.authorizationStatus == .authorizedAlways {
            startIdleUpdates()
        } else {
            location.stopUpdatingLocation()
            location.allowsBackgroundLocationUpdates = false
        }
    }

    private func finishTrack(manual: Bool) {
        // Wartezeit am Ende (Stehen, Auto) abschneiden: Die Fahrt endet mit der letzten Bewegung.
        let end = lastActive ?? Date()
        // Von Hand beendet: alles nehmen (Herumstehen am Ende zählt in der
        // Bewertung ohnehin nicht als Fahrzeit).
        let track = manual ? points : points.filter { $0.t <= end }
        points = []
        lastActive = nil
        automotiveSince = nil
        startedAt = nil
        switch PendingRide.evaluate(track) {
        case .ride(let ride):
            PendingRides.save(ride)
            RideNotifications.announce(ride)
            RideInbox.shared.refresh()
        case .tooShort(let duration, let distance):
            RideNotifications.tooShort(duration: duration, distanceM: distance)
        case .notCycling(let avg, let duration):
            RideNotifications.info("Keine Radfahrt erkannt",
                "\(Int((duration / 60).rounded())) min mit Ø \(Int(avg.rounded())) km/h. Gespeichert werden Fahrten mit Ø \(Int(AutoRide.minAvgKmh))–\(Int(AutoRide.maxAvgKmh)) km/h.")
        case .none:
            // Von Hand beendet: nie schweigen, sonst wirkt es wie ein Fehler.
            if manual {
                RideNotifications.info("Keine Fahrt gespeichert",
                    "Es kamen zu wenige GPS-Punkte zusammen (\(track.count)).")
            }
        }
    }
}

extension RideDetector: CLLocationManagerDelegate {
    nonisolated func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {
        MainActor.assumeIsolated {
            if recording {
                record(locations)
            } else if lastWakeCheck.map({ Date().timeIntervalSince($0) >= 60 }) ?? true {
                // Von iOS geweckt oder grobe Abfrage: höchstens einmal pro Minute nachsehen.
                lastWakeCheck = Date()
                checkRecentCycling()
            }
        }
    }

    nonisolated func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        MainActor.assumeIsolated { resume() }
    }
}
