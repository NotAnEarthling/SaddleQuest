import CoreLocation
import Foundation

/// Grenzen der automatischen Fahrterkennung. Fundierte Startwerte, keine
/// Endwahrheiten: Was sich im Alltag als zu streng oder zu locker zeigt, hier drehen.
enum AutoRide {
    /// Kürzer zählt nicht als Fahrt. Erst 10 min; am 18.12. auf 5 min gesenkt,
    /// weil kurze Alltagswege (13 min laut Uhr) sonst durchfielen.
    static let minDuration: TimeInterval = 5 * 60
    /// Mindeststrecke, damit ein langes Herumstehen mit Rad keine Fahrt wird.
    static let minDistanceM: Double = 1_000
    /// Ab so viel Aufzeichnung gibt es einen Hinweis, wenn sie zu kurz war.
    /// Darunter war es wohl nur ein Fehlalarm des Sensors.
    static let shortNoticeAfter: TimeInterval = 60
    /// Ø-Tempo über die bewegte Zeit. Darunter eher Schieben/Gehen, darüber eher Auto/Bahn.
    static let minAvgKmh: Double = 8
    static let maxAvgKmh: Double = 40
    /// Ab diesem GPS-Tempo gilt man als „in Bewegung" (7,2 km/h).
    static let movingSpeedMps: Double = 2.0
    /// So lange ohne Bewegung (Ampel, Bäcker) läuft die Aufzeichnung still weiter.
    /// Danach fragt eine Mitteilung: „Pausieren" oder „Fahrt beenden"?
    static let stopAfter: TimeInterval = 5 * 60
    /// Keine Antwort auf die Frage und weiter keine Bewegung: Fahrt endet von selbst.
    static let autoEndAfter: TimeInterval = 30 * 60
    /// Pausierte Fahrt geht weiter, sobald man sich so weit vom Pausenort entfernt
    /// (oder der Sensor wieder Radfahren meldet). Größer als die Ungenauigkeit
    /// der sparsamen Ortung in der Pause (~100 m).
    static let resumeDistanceM: Double = 150
    /// Länger pausiert: Fahrt endet von selbst.
    static let maxPause: TimeInterval = 2 * 3600
    /// Lücken zwischen zwei Punkten über so viel zählen nicht als Fahrzeit (Pause).
    static let gapS: TimeInterval = 60
    /// Sitzt man so lange im Auto/Zug, ist die Fahrt vorbei.
    static let automotiveStop: TimeInterval = 3 * 60
    /// Fixes, die ungenauer sind, verwerfen (wie MAX_ACCURACY_M der Web-Aufzeichnung).
    static let maxAccuracyM: Double = 50
    /// Prüflauf (28.12.2026: Fußweg zum Einkauf wurde als Fahrt aufgezeichnet):
    /// Meldet der Sensor Radfahren, muss das GPS binnen dieser Zeit Radtempo zeigen.
    static let probeWindow: TimeInterval = 3 * 60
    /// Radtempo für den Prüflauf (10,8 km/h): zügiges Gehen kommt auf ~6 km/h.
    static let probeSpeedMps: Double = 3.0
    /// So viele saubere Fixes mit Radtempo bestätigen die Fahrt (oder einmal die
    /// Ortsveränderung über ≥ 30 s), damit ein einzelner GPS-Sprung nicht reicht.
    static let probeFixes = 5
    /// Nach einem verworfenen Prüflauf so lange keinen neuen starten (spart Akku beim Gehen).
    static let probeCooldown: TimeInterval = 2 * 60
    /// Notbremse: länger zeichnet die App am Stück nicht auf.
    static let maxDuration: TimeInterval = 8 * 3600
    /// Unbeantwortete Fahrten nach so vielen Tagen wegwerfen.
    static let keepPendingDays: Double = 7
}

struct TrackPoint: Codable, Sendable {
    var lat: Double
    var lon: Double
    var ele: Double?
    var t: Date
    /// Höhenänderung laut Barometer seit Aufzeichnungsbeginn [m]. Viel ruhiger
    /// als die GPS-Höhe, die auf dem iPhone um 10–20 m springt (19.12.: 318 Hm
    /// auf 5,3 km Flachland, Effort dadurch viel zu hoch).
    var rel: Double?

    init(_ loc: CLLocation) {
        lat = loc.coordinate.latitude
        lon = loc.coordinate.longitude
        ele = loc.verticalAccuracy >= 0 ? loc.altitude : nil
        t = loc.timestamp
    }

    var location: CLLocation { CLLocation(latitude: lat, longitude: lon) }
}

/// Eine erkannte Fahrt, die auf „Speichern?" wartet (oder auf den Upload).
struct PendingRide: Codable, Identifiable, Sendable {
    var id: UUID
    var points: [TrackPoint]
    var distanceM: Double
    var detectedAt: Date
    /// Nutzer hat „Speichern" gesagt, der Upload steht aber noch aus (offline, Login abgelaufen).
    var approved: Bool = false

    var start: Date { points.first?.t ?? detectedAt }
    var end: Date { points.last?.t ?? detectedAt }
    var duration: TimeInterval { end.timeIntervalSince(start) }
    var avgKmh: Double { duration > 0 ? distanceM / duration * 3.6 : 0 }

    /// „8,4 km in 24 min (Ø 21 km/h)"
    var summary: String {
        let km = String(format: "%.1f", distanceM / 1000).replacingOccurrences(of: ".", with: ",")
        let minutes = Int((duration / 60).rounded())
        return "\(km) km in \(minutes) min (Ø \(Int(avgKmh.rounded())) km/h)"
    }

    var startText: String {
        let f = DateFormatter()
        f.locale = Locale(identifier: "de_DE")
        f.dateFormat = "EEEE, HH:mm"
        return f.string(from: start)
    }

    /// Prüft eine Aufzeichnung gegen die Grenzen oben. nil = keine Fahrt.
    enum Verdict {
        case ride(PendingRide)
        /// Sah nach Radfahren aus, reicht aber nicht für eine Fahrt.
        case tooShort(duration: TimeInterval, distanceM: Double)
        /// Kein Radfahren (zu langsam/schnell) oder fast nichts aufgezeichnet.
        /// Bewegung aufgezeichnet, aber Tempo passt nicht zu Radfahren.
        case notCycling(avgKmh: Double, duration: TimeInterval)
        case none
    }

    static func evaluate(_ points: [TrackPoint]) -> Verdict {
        guard points.count >= 2, let first = points.first, let last = points.last else { return .none }
        guard last.t.timeIntervalSince(first.t) <= AutoRide.maxDuration + AutoRide.maxPause + 600 else { return .none }
        // Fahrzeit = Zeit in Bewegung: Pausen (Lücken) und Herumstehen zählen nicht,
        // sonst drückt eine Kaffeepause den Schnitt unter 8 km/h.
        var distance = 0.0
        var moving: TimeInterval = 0
        for (a, b) in zip(points, points.dropFirst()) {
            let d = b.location.distance(from: a.location)
            let dt = b.t.timeIntervalSince(a.t)
            guard dt > 0, dt <= AutoRide.gapS else { continue }
            distance += d
            if d / dt >= 1.0 { moving += dt }
        }
        guard moving > 0 else { return .none }
        let avg = distance / moving * 3.6
        guard avg >= AutoRide.minAvgKmh, avg <= AutoRide.maxAvgKmh else {
            return moving >= AutoRide.shortNoticeAfter ? .notCycling(avgKmh: avg, duration: moving) : .none
        }
        guard moving >= AutoRide.minDuration, distance >= AutoRide.minDistanceM else {
            return moving >= AutoRide.shortNoticeAfter
                ? .tooShort(duration: moving, distanceM: distance) : .none
        }
        return .ride(PendingRide(id: UUID(), points: points, distanceM: distance, detectedAt: Date()))
    }

    /// GPX 1.1 mit <type>cycling</type>: Der Server (core/activity.py) nimmt
    /// die Datei damit ohne Tempo-Rätselraten als Radfahrt an.
    /// Anteil der Punkte mit Pulswert in der Nähe (0…1).
    func hrCoverage(_ watch: WatchData.Series) -> Double {
        let n = points.filter { WatchData.nearest(watch.hr, to: $0.t, within: WatchData.hrWindow) != nil }.count
        return Double(n) / Double(max(points.count, 1))
    }

    func gpx(watch: WatchData.Series = .init()) -> Data {
        let iso = ISO8601DateFormatter()
        // Puls nur, wenn er dicht genug ist (Uhr hat ein Training aufgezeichnet).
        let elevations = smoothedElevations()
        var hr = points.map { WatchData.nearest(watch.hr, to: $0.t, within: WatchData.hrWindow) }
        if hrCoverage(watch) < WatchData.minHrCoverage { hr = Array(repeating: nil, count: points.count) }
        let power = points.map { WatchData.nearest(watch.power, to: $0.t, within: WatchData.powerWindow) }
        var s = """
        <?xml version="1.0" encoding="UTF-8"?>
        <gpx version="1.1" creator="SaddleQuest iOS (automatisch erkannt)" xmlns="http://www.topografix.com/GPX/1/1" xmlns:gpxtpx="http://www.garmin.com/xmlschemas/TrackPointExtension/v1">
        <trk><name>Alltagsfahrt</name><type>cycling</type><trkseg>

        """
        for (i, p) in points.enumerated() {
            s += "<trkpt lat=\"\(p.lat)\" lon=\"\(p.lon)\">"
            if let ele = elevations[i] { s += "<ele>\(String(format: "%.1f", ele))</ele>" }
            s += "<time>\(iso.string(from: p.t))</time>"
            if hr[i] != nil || power[i] != nil {
                // Server (core/parsers.py) liest die lokalen Tag-Namen hr und power.
                s += "<extensions>"
                if let h = hr[i] {
                    s += "<gpxtpx:TrackPointExtension><gpxtpx:hr>\(Int(h.rounded()))</gpxtpx:hr></gpxtpx:TrackPointExtension>"
                }
                if let w = power[i] { s += "<power>\(Int(w.rounded()))</power>" }
                s += "</extensions>"
            }
            s += "</trkpt>\n"
        }
        s += "</trkseg></trk></gpx>\n"
        return Data(s.utf8)
    }

    /// Höhe je Punkt: Barometer-Verlauf, auf GPS-Niveau gehoben (Median des
    /// Abstands, damit einzelne GPS-Sprünge nichts verschieben). Ohne genug
    /// Barometerwerte die rohe GPS-Höhe.
    func smoothedElevations() -> [Double?] {
        let withRel = points.filter { $0.rel != nil }
        guard Double(withRel.count) >= Double(points.count) * 0.5, !withRel.isEmpty else {
            return points.map(\.ele)
        }
        let offsets = withRel.compactMap { p in p.ele.map { $0 - p.rel! } }.sorted()
        let base = offsets.isEmpty ? 0 : offsets[offsets.count / 2]
        return points.map { $0.rel.map { base + $0 } }
    }

    var filename: String {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd_HHmm"
        return "alltag_\(f.string(from: start)).gpx"
    }
}

/// Ablage der wartenden Fahrten: eine JSON-Datei je Fahrt im App-Ordner.
/// Verlässt das Gerät erst, wenn der Nutzer „Speichern" sagt.
enum PendingRides {
    private static var dir: URL {
        let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        let url = base.appendingPathComponent("pending-rides", isDirectory: true)
        try? FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
        return url
    }

    private static func file(_ id: UUID) -> URL { dir.appendingPathComponent("\(id.uuidString).json") }

    static func save(_ ride: PendingRide) {
        guard let data = try? JSONEncoder().encode(ride) else { return }
        try? data.write(to: file(ride.id), options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication])
    }

    static func load(_ id: UUID) -> PendingRide? {
        guard let data = try? Data(contentsOf: file(id)) else { return nil }
        return try? JSONDecoder().decode(PendingRide.self, from: data)
    }

    static func remove(_ id: UUID) {
        try? FileManager.default.removeItem(at: file(id))
    }

    /// Alle wartenden Fahrten, älteste zuerst. Räumt dabei Uraltes weg.
    static func all() -> [PendingRide] {
        let files = (try? FileManager.default.contentsOfDirectory(at: dir, includingPropertiesForKeys: nil)) ?? []
        let cutoff = Date().addingTimeInterval(-AutoRide.keepPendingDays * 86_400)
        var rides: [PendingRide] = []
        for url in files where url.pathExtension == "json" {
            guard let data = try? Data(contentsOf: url),
                  let ride = try? JSONDecoder().decode(PendingRide.self, from: data) else { continue }
            if ride.detectedAt < cutoff && !ride.approved {
                try? FileManager.default.removeItem(at: url)
            } else {
                rides.append(ride)
            }
        }
        return rides.sorted { $0.start < $1.start }
    }
}

/// Laufende Aufzeichnung, alle paar Sekunden auf dem Gerät zwischengespeichert.
/// Wird die App beendet (Wegwischen, Absturz, iOS räumt auf), ist die Fahrt so
/// nicht verloren: Beim nächsten Start setzt RideDetector sie fort oder schließt
/// sie ab (18.12.: Rückweg ging beim Wegwischen verloren).
struct OpenRide: Codable {
    var points: [TrackPoint]
    var startedAt: Date
    var lastActive: Date
    /// Gesetzt, solange die Fahrt pausiert ist.
    var pausedAt: Date?

    private static var file: URL {
        let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        try? FileManager.default.createDirectory(at: base, withIntermediateDirectories: true)
        return base.appendingPathComponent("open-ride.json")
    }

    func save() {
        guard let data = try? JSONEncoder().encode(self) else { return }
        try? data.write(to: Self.file, options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication])
    }

    static func load() -> OpenRide? {
        guard let data = try? Data(contentsOf: file) else { return nil }
        return try? JSONDecoder().decode(OpenRide.self, from: data)
    }

    static func clear() {
        try? FileManager.default.removeItem(at: file)
    }
}
