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
/// 2. Meldet der Bewegungssensor „Radfahren" (CoreMotion, auf dem Gerät),
///    beginnt die Aufzeichnung.
/// 3. Wenn ja: GPS-Aufzeichnung im Hintergrund (blaue Anzeige oben).
/// 4. Fünf Minuten ohne Bewegung, oder drei Minuten im Auto/Zug: Ende. Hält die
///    Aufzeichnung den Grenzen in `AutoRide` stand, kommt die Mitteilung
///    „Fahrt speichern?". Hochgeladen wird erst nach dem Ja.
///
/// Die erste Minute einer Fahrt fehlt meist: So lange braucht der Sensor, um
/// das Radfahren zu erkennen. War die Aufzeichnung zu kurz, kommt ein Hinweis.
@MainActor
final class RideDetector: NSObject, ObservableObject {
    static let shared = RideDetector()

    private static let enabledKey = "autoRide.enabled"
    private static let askedKey = "autoRide.asked"

    @Published private(set) var recording = false

    private let location = CLLocationManager()
    private let motion = CMMotionActivityManager()

    private var points: [TrackPoint] = []
    private var startedAt: Date?
    /// Zuletzt Rad gefahren laut Sensor oder in Bewegung laut GPS (nicht im Auto).
    private var lastActive: Date?
    private var automotiveSince: Date?
    private var inVehicle = false
    private var watchdog: Timer?
    private var lastWakeCheck: Date?
    private var lastPersist: Date?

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
        if activity.cycling && !activity.stationary && activity.confidence != .low {
            lastActive = now
            if !recording { beginRecording() }
        }
        if recording { checkEnd(now: now) }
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
                   last.cycling {
                    self.lastActive = Date()
                    self.beginRecording()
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
        if Date().timeIntervalSince(open.lastActive) >= AutoRide.stopAfter {
            recording = true // damit finish() sauber durchläuft
            finish()
        } else {
            beginRecording(resume: true)
        }
    }

    private func beginRecording(resume: Bool = false) {
        guard !recording else { return }
        recording = true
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
            location.showsBackgroundLocationIndicator = true
        }
        location.startUpdatingLocation()
        RideNotifications.recordingStarted()
        // Falls im Stand keine Fixes mehr kommen: trotzdem regelmäßig aufs Ende prüfen.
        watchdog = Timer.scheduledTimer(withTimeInterval: 30, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.checkEnd(now: Date()) }
        }
    }

    private func record(_ locations: [CLLocation]) {
        for loc in locations where loc.horizontalAccuracy >= 0 && loc.horizontalAccuracy <= AutoRide.maxAccuracyM {
            points.append(TrackPoint(loc))
            // Nur saubere Fixes zählen als Bewegung: In Gebäuden springt GPS und
            // meldet sonst Tempo, obwohl man steht – dann endet die Fahrt nie.
            let trustedSpeed = loc.speedAccuracy >= 0 && loc.speedAccuracy <= 1.5
                && loc.horizontalAccuracy <= 25
            if trustedSpeed && loc.speed >= AutoRide.movingSpeedMps && !inVehicle {
                lastActive = max(lastActive ?? loc.timestamp, loc.timestamp)
            }
        }
        persistIfDue()
        checkEnd(now: Date())
    }

    private func checkEnd(now: Date) {
        guard recording else { return }
        let idle = now.timeIntervalSince(lastActive ?? now)
        let inCar = automotiveSince.map { now.timeIntervalSince($0) >= AutoRide.automotiveStop } ?? false
        let tooLong = now.timeIntervalSince(startedAt ?? now) >= AutoRide.maxDuration
        if idle >= AutoRide.stopAfter || inCar || tooLong {
            finish()
        }
    }

    /// Höchstens alle 15 s schreiben: genug, dass beim Beenden der App fast nichts fehlt.
    private func persistIfDue() {
        let now = Date()
        if let last = lastPersist, now.timeIntervalSince(last) < 15 { return }
        lastPersist = now
        OpenRide(points: points, startedAt: startedAt ?? now, lastActive: lastActive ?? now).save()
    }

    /// Beim Öffnen der App: Ist die Fahrt längst vorbei?
    func checkEndNow() { checkEnd(now: Date()) }

    /// Knopf „Fahrt beenden" in der Mitteilung.
    func stopNow() {
        guard recording else { RideNotifications.recordingEnded(); return }
        finish()
    }

    private func finish() {
        recording = false
        lastPersist = nil
        OpenRide.clear()
        RideNotifications.recordingEnded()
        watchdog?.invalidate()
        watchdog = nil
        location.showsBackgroundLocationIndicator = false
        if enabled && location.authorizationStatus == .authorizedAlways {
            startIdleUpdates()
        } else {
            location.stopUpdatingLocation()
            location.allowsBackgroundLocationUpdates = false
        }
        // Wartezeit am Ende (Stehen, Auto) abschneiden: Die Fahrt endet mit der letzten Bewegung.
        let end = lastActive ?? Date()
        let track = points.filter { $0.t <= end }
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
        case .none:
            break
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
