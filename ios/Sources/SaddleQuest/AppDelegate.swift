import UIKit
import UserNotifications

/// Für das, was SwiftUI allein nicht kann: den stillen Start im Hintergrund
/// (iOS weckt die App bei Bewegung, siehe RideDetector) und die Knöpfe in der
/// Mitteilung „Fahrt speichern?".
final class AppDelegate: NSObject, UIApplicationDelegate, UNUserNotificationCenterDelegate {
    func application(
        _ application: UIApplication,
        didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]? = nil
    ) -> Bool {
        UNUserNotificationCenter.current().delegate = self
        RideNotifications.register()
        WorkshopReminders.registerBackgroundTask()
        // Auch beim Start durch eine Standortänderung (launchOptions[.location]):
        // Die Überwachung muss sofort wieder laufen, sonst verpasst die App die Fahrt.
        MainActor.assumeIsolated { RideDetector.shared.resume() }
        return true
    }

    /// Mitteilungen auch zeigen, während die App offen ist.
    func userNotificationCenter(
        _ center: UNUserNotificationCenter,
        willPresent notification: UNNotification
    ) async -> UNNotificationPresentationOptions {
        // .list: auch bei offener App in der Mitteilungszentrale liegen lassen
        // (sonst ist z. B. „Keine Radfahrt erkannt“ nach ein paar Sekunden weg).
        [.banner, .list, .sound]
    }

    func userNotificationCenter(
        _ center: UNUserNotificationCenter,
        didReceive response: UNNotificationResponse
    ) async {
        let cat = response.notification.request.content.categoryIdentifier
        if cat == WorkshopReminders.category {
            // Werkstatt-Erinnerung: direkt in die Werkstatt des Rads.
            if let path = response.notification.request.content.userInfo[WorkshopReminders.pathKey] as? String {
                await WebNavigator.shared.open(path)
            }
            return
        }
        if cat == RideNotifications.recordingCategory || cat == RideNotifications.pauseCategory {
            switch response.actionIdentifier {
            case RideNotifications.stopAction: RideDetector.shared.stopNow()
            case RideNotifications.pauseAction: RideDetector.shared.pauseNow()
            default:
                // Nur angetippt (Knöpfe gibt es erst beim Gedrückthalten):
                // In der App direkt fragen.
                RideDetector.shared.askStop = RideDetector.shared.recording && !RideDetector.shared.isProbing
            }
            return
        }
        guard let raw = response.notification.request.content.userInfo[RideNotifications.rideKey] as? String,
              let id = UUID(uuidString: raw) else { return }
        switch response.actionIdentifier {
        case RideNotifications.saveAction:
            await RideInbox.shared.save(id)
        case RideNotifications.computerAction:
            await RideInbox.shared.useComputerFile(id)
        case RideNotifications.discardAction:
            await RideInbox.shared.discard(id)
        default:
            // Auf die Mitteilung selbst getippt: Die App fragt beim Öffnen nach.
            await RideInbox.shared.refresh()
        }
    }
}
