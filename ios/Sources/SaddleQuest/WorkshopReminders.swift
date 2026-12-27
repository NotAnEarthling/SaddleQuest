import BackgroundTasks
import Foundation
import UIKit
import UserNotifications
import SaddleQuestShared

/// Werkstatt-Erinnerungen aufs Handy (Werkstatt-Ausbau 27.12.2026).
///
/// Kein Push-Dienst (keine APNs, kein Firebase): Mit der kostenlosen Apple-ID gibt
/// es keine Push-Mitteilungen, und der Pi soll ohnehin nur ausgehend reden. Die App
/// fragt darum selbst `GET /api/me/workshop/reminders` ab und zeigt eine LOKALE
/// Mitteilung:
/// - nach jeder hochgeladenen Fahrt (RideInbox),
/// - wenn die App in den Hintergrund geht,
/// - im Hintergrund per BGAppRefreshTask (iOS entscheidet, wann; grob alle paar Stunden).
///
/// Jede Aufgabe meldet sich höchstens zweimal: bei „fällig" und bei „überfällig"
/// (Schlüssel vom Server, core/maintenance.reminder_key). Das Gerät merkt sich die
/// gemeldeten Schlüssel. Zwischen 21 und 8 Uhr wartet die Mitteilung bis 8 Uhr.
/// Android macht dasselbe (mobile/native/android/.../workshop/WorkshopReminders.java).
enum WorkshopReminders {
    static let category = "SQ_WORKSHOP"
    static let pathKey = "path"
    static let notificationID = "sq.workshop"
    /// Muss in SaddleQuest-Info.plist unter BGTaskSchedulerPermittedIdentifiers stehen.
    static let refreshTaskID = "net.saddlequest.app.workshop-refresh"
    private static let seenKey = "sq.workshop.notified"
    private static let quietFrom = 21
    private static let quietUntil = 8

    struct Response: Decodable {
        struct Item: Decodable { let key: String }
        let enabled: Bool
        let items: [Item]
        let title: String?
        let body: String?
        let path: String?
    }

    /// Beim Start registrieren (vor Ende von didFinishLaunching, sonst stürzt iOS ab).
    static func registerBackgroundTask() {
        BGTaskScheduler.shared.register(forTaskWithIdentifier: refreshTaskID, using: nil) { task in
            guard let task = task as? BGAppRefreshTask else { return }
            scheduleRefresh()
            let work = Task {
                await check()
                task.setTaskCompleted(success: true)
            }
            task.expirationHandler = { work.cancel() }
        }
    }

    /// Nächsten Hintergrund-Abruf frühestens in 6 Stunden anmelden.
    static func scheduleRefresh() {
        let request = BGAppRefreshTaskRequest(identifier: refreshTaskID)
        request.earliestBeginDate = Date(timeIntervalSinceNow: 6 * 3600)
        try? BGTaskScheduler.shared.submit(request)
    }

    /// Fragt den Server und meldet Neues. `askPermission`: Nur im Vordergrund und
    /// nur, wenn wirklich etwas fällig ist, nach der Mitteilungs-Erlaubnis fragen.
    static func check(askPermission: Bool = false) async {
        guard let client = try? SQClient.fromSharedStore(),
              let state = try? await client.get("me/workshop/reminders", as: Response.self, timeout: 30)
        else { return }

        let current = Set(state.items.map(\.key))
        let defaults = UserDefaults.standard
        // Vergessen, was nicht mehr fällig ist (erledigt, „später erinnern"):
        // Kommt es wieder, hat es ohnehin einen neuen Schlüssel.
        let seen = Set(defaults.stringArray(forKey: seenKey) ?? []).intersection(current)
        let fresh = current.subtracting(seen)
        guard state.enabled, !fresh.isEmpty, let title = state.title, let body = state.body else {
            defaults.set(Array(seen), forKey: seenKey)
            return
        }

        let center = UNUserNotificationCenter.current()
        var status = await center.notificationSettings().authorizationStatus
        if status == .notDetermined && askPermission {
            _ = try? await center.requestAuthorization(options: [.alert, .sound])
            status = await center.notificationSettings().authorizationStatus
        }
        // Ohne Erlaubnis nichts als gemeldet merken: Kommt sie später, meldet sich
        // das Fällige dann.
        guard status == .authorized || status == .provisional else { return }

        let content = UNMutableNotificationContent()
        content.title = title
        content.body = body
        content.sound = .default
        content.categoryIdentifier = category
        content.threadIdentifier = notificationID
        if let path = state.path { content.userInfo = [pathKey: path] }
        // Eine Mitteilung für alles, die alte wird ersetzt.
        let request = UNNotificationRequest(identifier: notificationID, content: content, trigger: quietTrigger())
        do {
            try await center.add(request)
            defaults.set(Array(current), forKey: seenKey)
        } catch {
            // Nicht gemeldet: beim nächsten Abruf erneut versuchen.
        }
    }

    /// Nachts nicht stören: zwischen 21 und 8 Uhr auf 8 Uhr verschieben.
    private static func quietTrigger(now: Date = Date()) -> UNNotificationTrigger? {
        let hour = Calendar.current.component(.hour, from: now)
        guard hour >= quietFrom || hour < quietUntil else { return nil }
        return UNCalendarNotificationTrigger(dateMatching: DateComponents(hour: quietUntil, minute: 0), repeats: false)
    }
}

/// Bringt die Web-Ansicht auf eine Seite der Web-App (Tipp auf eine Mitteilung).
/// Startet die App gerade erst, merkt sich das Ziel, bis die Web-Ansicht steht.
@MainActor
final class WebNavigator {
    static let shared = WebNavigator()
    static let notification = Notification.Name("SQOpenPath")
    private(set) var pending: String?

    func open(_ path: String) {
        guard path.hasPrefix("/") else { return }
        pending = path
        NotificationCenter.default.post(name: Self.notification, object: nil)
    }

    /// Holt das Ziel ab (einmal).
    func take() -> URL? {
        guard let path = pending else { return nil }
        pending = nil
        return URL(string: path, relativeTo: SQConfig.siteURL)?.absoluteURL
    }
}
