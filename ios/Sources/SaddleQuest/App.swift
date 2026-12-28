import SwiftUI
import WidgetKit
import SaddleQuestShared

@main
struct SaddleQuestApp: App {
    @UIApplicationDelegateAdaptor(AppDelegate.self) private var appDelegate
    @StateObject private var bridge = SessionBridge()
    @StateObject private var rides = RideInbox.shared
    @StateObject private var detector = RideDetector.shared
    @State private var askAutoRide = false
    @Environment(\.scenePhase) private var scenePhase

    var body: some Scene {
        WindowGroup {
            WebView(bridge: bridge)
                .ignoresSafeArea()
                .background(Color(SQTheme.background).ignoresSafeArea())
                .overlay(alignment: .bottom) {
                    if let notice = bridge.notice {
                        NoticeBanner(text: notice)
                            .padding(.bottom, 24)
                            .transition(.move(edge: .bottom).combined(with: .opacity))
                    }
                }
                .animation(.easeInOut(duration: 0.25), value: bridge.notice)
                .alert("Fahrten automatisch erkennen?", isPresented: $askAutoRide) {
                    Button("Einschalten") { RideDetector.shared.enable() }
                    Button("Nicht jetzt", role: .cancel) { RideDetector.shared.decline() }
                } message: {
                    Text("""
                    Fährst du Rad, zeichnet SaddleQuest die Fahrt im Hintergrund auf \
                    und fragt danach, ob sie gespeichert werden soll. Ideal für den \
                    Weg zur Arbeit oder Uni. Dafür braucht die App „Standort: Immer“ \
                    und „Bewegung & Fitness“. Hochgeladen wird nur, was du bestätigst.
                    """)
                }
                .background(
                    // Eigene View für den zweiten Dialog, damit sich die beiden nicht in die Quere kommen.
                    Color.clear.alert(
                        "Fahrt erkannt 🚲",
                        isPresented: Binding(
                            get: { rides.next != nil && !askAutoRide },
                            set: { _ in }
                        ),
                        presenting: rides.next
                    ) { ride in
                        Button("Speichern") { Task { await rides.save(ride.id) } }
                        Button("Radcomputer lief mit") { rides.useComputerFile(ride.id) }
                        Button("Verwerfen", role: .destructive) { rides.discard(ride.id) }
                    } message: { ride in
                        Text("\(ride.startText): \(ride.summary)\n\nLief ein Radcomputer oder eine Uhr mit? Dann nimm lieber deren Datei, sie hat Puls, Trittfrequenz und Watt.")
                    }
                )
                .background(
                    Color.clear.alert(
                        detector.isPaused ? "Fahrt pausiert ⏸" : "Fahrt läuft 🚲",
                        isPresented: $detector.askStop
                    ) {
                        Button("Fahrt beenden") { detector.stopNow() }
                        if !detector.isPaused {
                            Button("Pausieren") { detector.pauseNow() }
                        }
                        Button("Weiter", role: .cancel) {}
                    } message: {
                        Text("Beim Beenden wird die Fahrt ausgewertet. Passt sie zu einer Radfahrt, kommt „Fahrt speichern?“, sonst eine kurze Mitteilung.")
                    }
                )
        }
        .onChange(of: scenePhase) { _, phase in
            if phase == .background {
                // Werkstatt: Fälliges melden, nächsten Hintergrund-Abruf anmelden.
                WorkshopReminders.scheduleRefresh()
                Task { await WorkshopReminders.check() }
                return
            }
            guard phase == .active else { return }
            // App geöffnet: das Widget gleich mit frischen Zahlen versorgen.
            WidgetCenter.shared.reloadAllTimelines()
            RideDetector.shared.checkEndNow()
            if RideDetector.shared.enabled { Task { await WatchData.requestAccess() } }
            rides.refresh()
            Task { await rides.retryApproved() }
            if !RideDetector.shared.asked && RideDetector.available {
                askAutoRide = true
            } else {
                // Erst fragen, wenn in der Werkstatt wirklich etwas fällig ist.
                Task { await WorkshopReminders.check(askPermission: true) }
            }
        }
    }
}

private struct NoticeBanner: View {
    let text: String

    var body: some View {
        Text(text)
            .font(.footnote.weight(.semibold))
            .multilineTextAlignment(.center)
            .foregroundStyle(.white)
            .padding(.horizontal, 16)
            .padding(.vertical, 10)
            .background(Color(red: 0.45, green: 0.08, blue: 0.10).opacity(0.95), in: Capsule())
            .overlay(Capsule().stroke(Color(red: 0.95, green: 0.75, blue: 0.30), lineWidth: 1))
            .padding(.horizontal, 20)
    }
}
