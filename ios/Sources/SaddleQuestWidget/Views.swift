import SwiftUI
import UIKit
import WidgetKit
import SaddleQuestShared

/// Farben wie im Spiel (frontend/src/styles.css): fast schwarzer Grund,
/// Neon-Lila als Hauptakzent (--color-accent #b16bff).
enum Theme {
    static let accent = Color(red: 0xB1 / 255, green: 0x6B / 255, blue: 0xFF / 255)
    static let accentDim = accent.opacity(0.25)
    static let text = Color.white
    static let muted = Color.white.opacity(0.7)

    /// Hintergrund siehe WidgetBackground.
    static var glass: some View { WidgetBackground() }

    static func formLabel(_ stufe: String?, division: Int?) -> String? {
        guard let stufe else { return nil }
        let names = [
            "NEULING": "Neuling", "WANDERER": "Wanderer", "PFADFINDER": "Pfadfinder",
            "VETERAN": "Veteran", "GRENZGAENGER": "Grenzgänger", "LEGENDE": "Legende",
        ]
        let name = names[stufe] ?? stufe.capitalized
        let roman = [1: "I", 2: "II", 3: "III"]
        if let division, let r = roman[division] { return "\(name) \(r)" }
        return name
    }
}

// MARK: - Bausteine

struct ProgressBar: View {
    let value: Double
    var height: CGFloat = 6

    var body: some View {
        GeometryReader { geo in
            ZStack(alignment: .leading) {
                Capsule().fill(Theme.accentDim)
                Capsule().fill(Theme.accent).frame(width: max(height, geo.size.width * value))
            }
        }
        .frame(height: height)
    }
}

struct Portrait: View {
    var image: UIImage?
    var size: CGFloat

    var body: some View {
        // Porträt der 3D-Figur (GET /api/me/widget/portrait.png); solange es
        // keins gibt (404), das Rad-Symbol.
        ZStack {
            Circle().fill(Theme.accentDim)
            if let image {
                Image(uiImage: image)
                    .resizable()
                    .fullColorInTintedModes()
                    .scaledToFit()
                    .clipShape(Circle())
            } else {
                Image(systemName: "figure.outdoor.cycle")
                    .font(.system(size: size * 0.5, weight: .semibold))
                    .foregroundStyle(Theme.accent)
            }
            Circle().stroke(Theme.accent, lineWidth: 2)
        }
        .frame(width: size, height: size)
    }
}

struct ProblemView: View {
    let text: String

    var body: some View {
        VStack(spacing: 6) {
            Image(systemName: "bicycle").font(.title2).foregroundStyle(Theme.accent)
            Text(text)
                .font(.caption)
                .multilineTextAlignment(.center)
                .foregroundStyle(Theme.text)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

struct StaleMark: View {
    let date: Date

    var body: some View {
        HStack(spacing: 3) {
            Image(systemName: "wifi.slash")
            Text(date, style: .time)
        }
        .font(.system(size: 9))
        .foregroundStyle(Theme.muted)
    }
}

// MARK: - Seite 1: Figur

struct FigurView: View {
    let entry: Entry
    @Environment(\.widgetFamily) private var family

    var body: some View {
        if let snap = entry.snapshot {
            switch family {
            case .systemSmall: small(snap)
            default: medium(snap)
            }
        } else {
            ProblemView(text: entry.problem ?? "")
        }
    }

    private func small(_ snap: WidgetSnapshot) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(alignment: .top) {
                Portrait(image: entry.portrait, size: 44)
                Spacer()
                if entry.stale { StaleMark(date: snap.fetchedAt) }
            }
            Spacer(minLength: 0)
            Text("Level \(snap.status.level)")
                .font(.title3.weight(.bold))
                .foregroundStyle(Theme.accent)
                .neonGlow()
            ProgressBar(value: snap.status.levelProgress)
            Text("\(Int(snap.status.xpIntoLevel)) / \(Int(snap.status.xpForNextLevel)) XP")
                .font(.caption2)
                .foregroundStyle(Theme.muted)
        }
    }

    private func medium(_ snap: WidgetSnapshot) -> some View {
        HStack(spacing: 14) {
            Portrait(image: entry.portrait, size: 84)
            VStack(alignment: .leading, spacing: 5) {
                HStack {
                    Text(snap.user.name)
                        .font(.headline)
                        .foregroundStyle(Theme.text)
                        .lineLimit(1)
                    Spacer()
                    if entry.stale { StaleMark(date: snap.fetchedAt) }
                }
                Text("Level \(snap.status.level)")
                    .font(.title2.weight(.bold))
                    .foregroundStyle(Theme.accent)
                    .neonGlow()
                ProgressBar(value: snap.status.levelProgress)
                Text("\(Int(snap.status.xpIntoLevel)) / \(Int(snap.status.xpForNextLevel)) XP")
                    .font(.caption2)
                    .foregroundStyle(Theme.muted)
                if let form = Theme.formLabel(snap.status.formStufe, division: snap.status.formDivision) {
                    HStack(spacing: 6) {
                        Text(form).font(.caption.weight(.semibold)).foregroundStyle(Theme.text)
                        if let mana = snap.status.mana {
                            Image(systemName: "drop.fill").font(.caption2).foregroundStyle(Theme.accent)
                            ProgressBar(value: mana, height: 4).frame(width: 50)
                        }
                    }
                }
            }
        }
    }
}

// MARK: - Seite 2: Quests

struct QuestsView: View {
    let entry: Entry
    @Environment(\.widgetFamily) private var family

    var body: some View {
        if let snap = entry.snapshot {
            if let quests = snap.quests {
                content(snap, quests)
            } else {
                ProblemView(text: "Quests gerade nicht abrufbar.")
            }
        } else {
            ProblemView(text: entry.problem ?? "")
        }
    }

    private func content(_ snap: WidgetSnapshot, _ q: SQQuests) -> some View {
        VStack(alignment: .leading, spacing: family == .systemLarge ? 12 : 7) {
            HStack {
                Text("Quests").font(.caption.weight(.bold)).foregroundStyle(Theme.accent).neonGlow()
                Spacer()
                if entry.stale { StaleMark(date: snap.fetchedAt) }
            }
            daily(q)
            if let weekly = q.weekly { weeklyRow(weekly) }
            if family == .systemLarge {
                if let ex = q.exploration { exploration(ex) }
                if let c = q.campaign { campaign(c) }
            }
            Spacer(minLength: 0)
        }
    }

    private func daily(_ q: SQQuests) -> some View {
        let done = q.dailyDone ?? false
        return HStack(alignment: .top, spacing: 8) {
            Image(systemName: done ? "checkmark.seal.fill" : "flag.fill")
                .foregroundStyle(Theme.accent)
            VStack(alignment: .leading, spacing: 2) {
                Text(q.daily.title)
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(Theme.text)
                    .strikethrough(done)
                    .lineLimit(1)
                Text(dailyDetail(q.daily, done: done))
                    .font(.caption)
                    .foregroundStyle(Theme.muted)
                    .lineLimit(family == .systemLarge ? 3 : 1)
            }
        }
    }

    private func dailyDetail(_ quest: SQQuest, done: Bool) -> String {
        if done { return "Erledigt. Jetzt zählt die Erholung." }
        if let min = quest.durationMin { return "\(quest.workout) · \(min) min" }
        return quest.workout
    }

    private func weeklyRow(_ w: SQWeekly) -> some View {
        let total = max(w.ridesTarget, 1)
        return VStack(alignment: .leading, spacing: 3) {
            HStack {
                Image(systemName: "calendar").foregroundStyle(Theme.accent)
                Text(w.title).font(.caption.weight(.semibold)).foregroundStyle(Theme.text).lineLimit(1)
                Spacer()
                Text("\(w.ridesDone)/\(w.ridesTarget) Fahrten")
                    .font(.caption2)
                    .foregroundStyle(Theme.muted)
            }
            ProgressBar(value: min(Double(w.ridesDone) / Double(total), 1), height: 4)
        }
    }

    private func exploration(_ ex: SQExploration) -> some View {
        HStack(alignment: .top, spacing: 8) {
            Image(systemName: ex.completed ? "checkmark.seal.fill" : "map.fill").foregroundStyle(Theme.accent)
            VStack(alignment: .leading, spacing: 2) {
                Text(ex.quest.title).font(.subheadline.weight(.semibold)).foregroundStyle(Theme.text).lineLimit(1)
                Text("\(ex.exploredCellCount) Schotter-Felder entdeckt")
                    .font(.caption)
                    .foregroundStyle(Theme.muted)
            }
        }
    }

    private func campaign(_ c: SQCampaign) -> some View {
        HStack(alignment: .top, spacing: 8) {
            Image(systemName: "book.fill").foregroundStyle(Theme.accent)
            VStack(alignment: .leading, spacing: 2) {
                Text(c.title).font(.subheadline.weight(.semibold)).foregroundStyle(Theme.text).lineLimit(1)
                Text("Kapitel \(c.chapterIndex + 1)/\(c.chapterCount): \(c.chapterTitle)")
                    .font(.caption)
                    .foregroundStyle(Theme.muted)
                    .lineLimit(1)
            }
        }
    }
}

private extension Image {
    /// In den Designs „Transparent“ und „Eingefärbt“ macht iOS aus jedem Bild
    /// sonst eine einfarbige Silhouette. So bleibt die Figur erkennbar (iOS
    /// entsättigt sie dort nur).
    @ViewBuilder
    func fullColorInTintedModes() -> some View {
        if #available(iOS 18.0, *) {
            self.widgetAccentedRenderingMode(.fullColor)
        } else {
            self
        }
    }
}

/// Hintergrund der Widgets.
/// - „Standard“/„Dunkel“ (fullColor): iOS zeigt dort nie das Hintergrundbild,
///   auch nicht bei Apple-Widgets. Darum dunkles Grau/Schwarz wie im Spiel.
/// - „Transparent“/„Eingefärbt“ (accented): gar kein eigener Hintergrund, damit
///   das Glas bzw. die Farbe des Systems durchkommt.
struct WidgetBackground: View {
    @Environment(\.widgetRenderingMode) private var renderingMode

    var body: some View {
        if renderingMode == .fullColor {
            // Dunkles Grau bis Schwarz, wie der Spielhintergrund (--color-page).
            LinearGradient(
                colors: [Color(red: 0.11, green: 0.11, blue: 0.14), Color(red: 0.03, green: 0.035, blue: 0.07)],
                startPoint: .topLeading,
                endPoint: .bottomTrailing
            )
        } else {
            Color.clear
        }
    }
}

extension View {
    /// Neon-Leuchten wie die Überschriften im Spiel (text-shadow in styles.css).
    func neonGlow() -> some View {
        shadow(color: Theme.accent.opacity(0.8), radius: 6)
    }
}
