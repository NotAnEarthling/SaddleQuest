import Foundation
import UserNotifications
import WidgetKit
import SaddleQuestShared

/// Mitteilungen rund um erkannte Fahrten: „Fahrt speichern?" mit zwei Knöpfen
/// direkt in der Mitteilung, ohne die App öffnen zu müssen.
enum RideNotifications {
    static let category = "SQ_RIDE"
    static let saveAction = "SQ_RIDE_SAVE"
    static let discardAction = "SQ_RIDE_DISCARD"
    static let computerAction = "SQ_RIDE_COMPUTER"
    static let rideKey = "rideID"
    static let recordingCategory = "SQ_RECORDING"
    static let stopAction = "SQ_RECORDING_STOP"
    static let recordingID = "sq.recording"
    static let pauseCategory = "SQ_PAUSE"
    static let pauseAction = "SQ_PAUSE_PAUSE"
    static let pauseID = "sq.pause"

    static func register() {
        let save = UNNotificationAction(identifier: saveAction, title: "Speichern", options: [])
        // Lief ein Radcomputer/eine Uhr mit, ist dessen Datei besser (Puls,
        // Trittfrequenz, Watt). Beide hochladen ergäbe eine Doppelfahrt: Die
        // Handy-Aufzeichnung startet 1–2 min später, der Server erkennt Dubletten
        // nur an gleicher Startzeit (services/rides.py, Stufe 2).
        let computer = UNNotificationAction(identifier: computerAction, title: "Radcomputer lief mit", options: [])
        let discard = UNNotificationAction(identifier: discardAction, title: "Verwerfen", options: [.destructive])
        let cat = UNNotificationCategory(identifier: category, actions: [save, computer, discard], intentIdentifiers: [])
        let stop = UNNotificationAction(identifier: stopAction, title: "Fahrt beenden", options: [])
        let rec = UNNotificationCategory(identifier: recordingCategory, actions: [stop], intentIdentifiers: [])
        let pause = UNNotificationAction(identifier: pauseAction, title: "Pausieren", options: [])
        let ask = UNNotificationCategory(identifier: pauseCategory, actions: [pause, stop], intentIdentifiers: [])
        UNUserNotificationCenter.current().setNotificationCategories([cat, rec, ask])
    }

    static func requestPermission() {
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { _, _ in }
    }

    static func announce(_ ride: PendingRide) {
        let content = UNMutableNotificationContent()
        content.title = "Fahrt erkannt 🚲"
        content.body = "\(ride.startText): \(ride.summary). Speichern?"
        content.sound = .default
        content.categoryIdentifier = category
        content.userInfo = [rideKey: ride.id.uuidString]
        post(id: ride.id.uuidString, content)
    }

    /// Still (ohne Ton): Aufzeichnung läuft. Mit Knopf zum Beenden, falls die
    /// App das Ende einmal nicht von selbst erkennt (18.12.: blaue Anzeige blieb).
    static func recordingStarted() {
        let content = UNMutableNotificationContent()
        content.title = "Fahrt wird aufgezeichnet 🚲"
        content.body = "Gedrückt halten zum Beenden oder Pausieren. Nach 5 Minuten Stillstand fragt die App."
        content.categoryIdentifier = recordingCategory
        content.interruptionLevel = .passive
        post(id: recordingID, content)
    }

    static func recordingEnded() {
        UNUserNotificationCenter.current().removeDeliveredNotifications(withIdentifiers: [recordingID, pauseID])
    }

    /// Nach `AutoRide.stopAfter` ohne Bewegung: Pause oder Ende?
    static func askPause() {
        let content = UNMutableNotificationContent()
        content.title = "Du stehst seit \(Int(AutoRide.stopAfter / 60)) Minuten"
        content.body = "Gedrückt halten: pausieren oder beenden. Ohne Antwort endet sie nach \(Int(AutoRide.autoEndAfter / 60)) Minuten Stillstand."
        content.sound = .default
        content.categoryIdentifier = pauseCategory
        post(id: pauseID, content)
    }

    static func clearPauseQuestion() {
        UNUserNotificationCenter.current().removeDeliveredNotifications(withIdentifiers: [pauseID])
    }

    static func paused() {
        let content = UNMutableNotificationContent()
        content.title = "Fahrt pausiert ⏸"
        content.body = "Geht von selbst weiter, sobald du losfährst. Nach \(Int(AutoRide.maxPause / 3600)) Stunden Pause endet sie."
        content.categoryIdentifier = recordingCategory
        content.interruptionLevel = .passive
        post(id: recordingID, content)
    }

    /// Aufzeichnung lief, war aber zu kurz für eine Fahrt: lieber sagen als schweigen.
    static func tooShort(duration: TimeInterval, distanceM: Double) {
        let min = Int((duration / 60).rounded())
        let km = String(format: "%.1f", distanceM / 1000).replacingOccurrences(of: ".", with: ",")
        let needMin = Int(AutoRide.minDuration / 60)
        let needKm = String(format: "%.0f", AutoRide.minDistanceM / 1000)
        info("Fahrt zu kurz",
             "Aufgezeichnet: \(min) min, \(km) km. Gespeichert wird ab \(needMin) min und \(needKm) km.")
    }

    static func info(_ title: String, _ body: String, id: String = UUID().uuidString) {
        let content = UNMutableNotificationContent()
        content.title = title
        content.body = body
        post(id: id, content)
    }

    static func clear(_ id: UUID) {
        UNUserNotificationCenter.current().removeDeliveredNotifications(withIdentifiers: [id.uuidString])
    }

    private static func post(id: String, _ content: UNNotificationContent) {
        let request = UNNotificationRequest(identifier: id, content: content, trigger: nil)
        UNUserNotificationCenter.current().add(request)
    }
}

/// Die wartenden Fahrten für die App: zeigt beim Öffnen „Fahrt speichern?",
/// lädt freigegebene Fahrten hoch und versucht Fehlgeschlagenes später erneut.
@MainActor
final class RideInbox: ObservableObject {
    static let shared = RideInbox()

    /// Die nächste Fahrt, über die der Nutzer noch entscheiden muss.
    @Published private(set) var next: PendingRide?

    private var uploading = Set<UUID>()

    func refresh() {
        next = PendingRides.all().first { !$0.approved }
    }

    func discard(_ id: UUID) {
        PendingRides.remove(id)
        RideNotifications.clear(id)
        refresh()
    }

    /// Radcomputer/Uhr lief mit: Handy-Fahrt verwerfen, an die Datei erinnern.
    func useComputerFile(_ id: UUID) {
        discard(id)
        RideNotifications.info(
            "Lade die Datei deines Radcomputers hoch",
            "Mit Puls, Trittfrequenz und Watt ist sie genauer. In SaddleQuest unter „Fahrt hochladen“ (.fit, .gpx oder .tcx)."
        )
    }

    /// „Speichern": merken, dann hochladen. Klappt der Upload nicht, bleibt die
    /// Fahrt freigegeben liegen und geht beim nächsten Öffnen der App raus.
    func save(_ id: UUID) async {
        guard var ride = PendingRides.load(id) else { return }
        ride.approved = true
        PendingRides.save(ride)
        RideNotifications.clear(id)
        refresh()
        await upload(ride, quiet: false)
    }

    /// Beim Öffnen der App: alles Freigegebene, das noch nicht oben ist.
    func retryApproved() async {
        for ride in PendingRides.all() where ride.approved {
            await upload(ride, quiet: true)
        }
    }

    private func upload(_ ride: PendingRide, quiet: Bool) async {
        guard !uploading.contains(ride.id) else { return }
        uploading.insert(ride.id)
        defer { uploading.remove(ride.id) }

        guard let client = try? SQClient.fromSharedStore() else {
            report("Fahrt wartet", SQError.notLoggedIn.message, quiet: quiet)
            return
        }
        // Erst beim Hochladen holen: Die Uhr gleicht ihre Werte oft erst Minuten
        // nach der Fahrt mit dem iPhone ab.
        let watch = await WatchData.series(from: ride.start, to: ride.points.last?.t ?? ride.start)
        switch await client.uploadRide(gpx: ride.gpx(watch: watch), filename: ride.filename) {
        case .saved:
            PendingRides.remove(ride.id)
            WidgetCenter.shared.reloadAllTimelines()
            // Die neue Fahrt kann ein Verschleißteil fällig machen.
            Task { await WorkshopReminders.check() }
            // Ehrlich sagen, ob der Puls mitkam. Werte da, aber zu selten (Ring,
            // Uhr ohne Training): Fahrt zählt als GPS-Fahrt.
            var note = ride.summary
            if !watch.hr.isEmpty {
                note += ride.hrCoverage(watch) >= WatchData.minHrCoverage
                    ? " · mit Puls ❤️"
                    : ". Puls zu selten gemessen, zählt als GPS-Fahrt. Tipp: Training auf der Uhr starten."
            }
            report("Fahrt gespeichert ✓", note, quiet: false)
        case .duplicate:
            PendingRides.remove(ride.id)
        case .rejected(let reason):
            PendingRides.remove(ride.id)
            report("Fahrt nicht gespeichert", reason, quiet: false)
        case .failed(let error):
            report("Fahrt wartet", "\(error.message) Sie wird beim nächsten Öffnen der App gespeichert.", quiet: quiet)
        }
        refresh()
    }

    private func report(_ title: String, _ body: String, quiet: Bool) {
        if quiet { return }
        RideNotifications.info(title, body)
    }
}
