import Foundation
import HealthKit

/// Puls (und, falls vorhanden, Leistung) aus Apple Health für eine automatisch
/// erkannte Fahrt. Die Apple Watch schreibt dort mit; hängt man die Werte an
/// das GPX, wertet der Server die Fahrt als Pulsfahrt (score_source „hr“) und
/// prüft Zonen-Quests echt (Wunsch des Nutzers 19.12.).
///
/// Dicht genug ist der Puls nur, wenn die Uhr ein Training aufzeichnet: Sie
/// erkennt Radfahren selbst und fragt „Training starten?“. Ohne Training misst
/// sie nur alle paar Minuten; dann lassen wir den Puls lieber weg, statt den
/// Server mit Lücken zu füttern.
enum WatchData {
    struct Sample: Sendable {
        var t: Date
        var v: Double
    }

    struct Series: Sendable {
        var hr: [Sample] = []
        var power: [Sample] = []
    }

    /// Anteil der Trackpunkte, die einen Pulswert in der Nähe haben müssen.
    static let minHrCoverage = 0.5
    /// So weit darf ein Pulswert zeitlich vom Trackpunkt weg sein.
    static let hrWindow: TimeInterval = 15
    static let powerWindow: TimeInterval = 5

    private static let store = HKHealthStore()
    private static let hrType = HKQuantityType(.heartRate)
    private static let powerType = HKQuantityType(.cyclingPower)

    static var available: Bool { HKHealthStore.isHealthDataAvailable() }

    /// Fragt einmal nach Lesezugriff. iOS zeigt den Dialog nur, solange noch
    /// nicht entschieden ist; danach ist der Aufruf stumm.
    static func requestAccess() async {
        guard available else { return }
        try? await store.requestAuthorization(toShare: [], read: [hrType, powerType])
    }

    static func series(from start: Date, to end: Date) async -> Series {
        guard available else { return Series() }
        async let hr = samples(hrType, unit: HKUnit.count().unitDivided(by: .minute()), from: start, to: end)
        async let power = samples(powerType, unit: .watt(), from: start, to: end)
        return await Series(hr: hr, power: power)
    }

    private static func samples(_ type: HKQuantityType, unit: HKUnit, from start: Date, to end: Date) async -> [Sample] {
        let predicate = HKQuery.predicateForSamples(withStart: start.addingTimeInterval(-60),
                                                    end: end.addingTimeInterval(60))
        let query = HKSampleQueryDescriptor(
            predicates: [.quantitySample(type: type, predicate: predicate)],
            sortDescriptors: [SortDescriptor(\.startDate)]
        )
        guard let results = try? await query.result(for: store) else { return [] }
        return results.map { Sample(t: $0.startDate, v: $0.quantity.doubleValue(for: unit)) }
    }

    /// Nächster Wert innerhalb des Fensters (Samples sind nach Zeit sortiert).
    static func nearest(_ samples: [Sample], to t: Date, within window: TimeInterval) -> Double? {
        guard !samples.isEmpty else { return nil }
        var lo = 0, hi = samples.count - 1
        while lo < hi {
            let mid = (lo + hi) / 2
            if samples[mid].t < t { lo = mid + 1 } else { hi = mid }
        }
        var best: Sample?
        for i in [lo - 1, lo] where i >= 0 && i < samples.count {
            let s = samples[i]
            if abs(s.t.timeIntervalSince(t)) <= window,
               best.map({ abs(s.t.timeIntervalSince(t)) < abs($0.t.timeIntervalSince(t)) }) ?? true {
                best = s
            }
        }
        return best?.v
    }
}
