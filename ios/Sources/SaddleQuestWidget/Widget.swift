import SwiftUI
import UIKit
import WidgetKit
import SaddleQuestShared

// Zwei Widgets statt zwei „Seiten": WidgetKit kennt kein Blättern innerhalb
// eines Widgets. Beide übereinander in einen Stapel gelegt (Smart Stack), wischt
// man zwischen Seite 1 (Figur) und Seite 2 (Quests).

@main
struct SaddleQuestWidgets: WidgetBundle {
    var body: some Widget {
        FigurWidget()
        QuestsWidget()
    }
}

struct FigurWidget: Widget {
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: "SaddleQuestFigur", provider: Provider()) { entry in
            FigurView(entry: entry)
                .containerBackground(for: .widget) { Theme.background }
        }
        .configurationDisplayName("SaddleQuest: Figur")
        .description("Deine Figur mit Level, XP und Form.")
        .supportedFamilies([.systemSmall, .systemMedium])
    }
}

struct QuestsWidget: Widget {
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: "SaddleQuestQuests", provider: Provider()) { entry in
            QuestsView(entry: entry)
                .containerBackground(for: .widget) { Theme.background }
        }
        .configurationDisplayName("SaddleQuest: Quests")
        .description("Deine Quests für heute und diese Woche.")
        .supportedFamilies([.systemMedium, .systemLarge])
    }
}

// MARK: - Daten

struct Entry: TimelineEntry {
    let date: Date
    let snapshot: WidgetSnapshot?
    /// Text statt Daten (nicht angemeldet, abgelaufen …).
    let problem: String?
    /// Daten vom letzten erfolgreichen Abruf, weil der Server gerade nicht antwortet.
    let stale: Bool
    /// Porträt der 3D-Figur; nil → Symbol.
    var portrait: UIImage? = nil
}

struct Provider: TimelineProvider {
    func placeholder(in context: Context) -> Entry {
        Entry(date: Date(), snapshot: .preview, problem: nil, stale: false)
    }

    func getSnapshot(in context: Context, completion: @escaping (Entry) -> Void) {
        if context.isPreview {
            completion(placeholder(in: context))
            return
        }
        Task { completion(await load()) }
    }

    func getTimeline(in context: Context, completion: @escaping (Timeline<Entry>) -> Void) {
        Task {
            let entry = await load()
            // iOS gibt Widgets ein Tagesbudget an Aktualisierungen; alle 30 min
            // liegt sicher darin. Öffnen der App aktualisiert zusätzlich sofort.
            let minutes: Double = entry.problem == nil && !entry.stale ? 30 : 15
            completion(Timeline(entries: [entry], policy: .after(Date().addingTimeInterval(minutes * 60))))
        }
    }

    private func load() async -> Entry {
        do {
            let client = try SQClient.fromSharedStore()
            async let portraitData = client.fetchPortrait()
            let snapshot = try await client.fetchSnapshot()
            SharedStore.saveSnapshot(snapshot)
            if let data = await portraitData { SharedStore.savePortrait(data) }
            return Entry(date: Date(), snapshot: snapshot, problem: nil, stale: false, portrait: Self.cachedPortrait())
        } catch let error as SQError {
            switch error {
            case .network, .http:
                // Pi kurz weg: lieber den letzten Stand zeigen als eine leere Kachel.
                if let last = SharedStore.lastSnapshot {
                    return Entry(date: Date(), snapshot: last, problem: nil, stale: true, portrait: Self.cachedPortrait())
                }
                return Entry(date: Date(), snapshot: nil, problem: error.message, stale: false)
            case .notLoggedIn, .sessionExpired, .actionRequired:
                return Entry(date: Date(), snapshot: nil, problem: error.message, stale: false)
            }
        } catch {
            if let last = SharedStore.lastSnapshot {
                return Entry(date: Date(), snapshot: last, problem: nil, stale: true, portrait: Self.cachedPortrait())
            }
            return Entry(date: Date(), snapshot: nil, problem: "Unerwartete Antwort vom Server.", stale: false)
        }
    }
}

extension Provider {
    /// Das 512er-PNG auf Widget-Größe verkleinern: Widgets haben ein knappes
    /// Speicherlimit, und mehr als ~200 px zeigt keine Kachel.
    static func cachedPortrait() -> UIImage? {
        guard let data = SharedStore.portrait, let image = UIImage(data: data) else { return nil }
        let side: CGFloat = 200
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1
        return UIGraphicsImageRenderer(size: CGSize(width: side, height: side), format: format).image { _ in
            image.draw(in: CGRect(x: 0, y: 0, width: side, height: side))
        }
    }
}

extension WidgetSnapshot {
    static let preview = WidgetSnapshot(
        user: SQUser(name: "MaxMuster", username: "maxmuster"),
        status: SQStatus(
            level: 12, totalXp: 8_340, xpIntoLevel: 340, xpForNextLevel: 800,
            formStufe: "PFADFINDER", formDivision: 2, mana: 0.7, recoveryAdvised: false
        ),
        quests: SQQuests(
            daily: SQQuest(title: "Der Ruf der Hügel", workout: "4 × 5 min an der Schwelle", durationMin: 75),
            dailyDone: false,
            weekly: SQWeekly(title: "Wochenreise", ridesTarget: 3, hardRidesTarget: 1, ridesDone: 2, hardRidesDone: 1),
            exploration: SQExploration(
                quest: SQQuest(title: "Unbekannter Schotter", workout: "Neue Wege erkunden", durationMin: nil),
                exploredCellCount: 42, completed: false
            ),
            campaign: nil
        ),
        fetchedAt: Date()
    )
}
