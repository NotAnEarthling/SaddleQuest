import Foundation

public enum SQConfig {
    /// Die App lädt die Web-App live von hier (wie die Android-App, mobile/README.md).
    public static let siteURL = URL(string: "https://saddlequest.de")!
    /// Single-Origin: dieselbe Domain, Präfix /api (frontend/nginx.conf strippt es).
    public static let apiBase = URL(string: "https://saddlequest.de/api")!
    /// Name des httponly-Session-Cookies (src/saddlequest/api/routes/common.py).
    public static let sessionCookie = "sq_session"
    public static let cookieDomain = "saddlequest.de"
    /// App-Gruppe ohne das Präfix, das xtool bei kostenlosen Apple-IDs davorsetzt.
    public static let groupSuffix = "net.saddlequest.app"
}

/// Der Login, den die App aus ihrer Web-Ansicht übernimmt.
public struct StoredSession: Codable, Sendable {
    public var token: String
    /// Ablauf laut Cookie. nil = reines Sitzungs-Cookie (ohne „Angemeldet bleiben"),
    /// das der Server nach 12 h verwirft.
    public var expires: Date?
    public var savedAt: Date

    public init(token: String, expires: Date?, savedAt: Date = Date()) {
        self.token = token
        self.expires = expires
        self.savedAt = savedAt
    }
}

/// Ablage im gemeinsamen Container von App und Widget.
///
/// Mit einer kostenlosen Apple-ID benennt xtool beim Signieren Bundle- und
/// Gruppen-IDs um: aus `net.saddlequest.app` wird `XTL-<ID>.net.saddlequest.app`,
/// aus der Gruppe `group.XTL-<ID>.net.saddlequest.app` (xtool,
/// ProvisioningIdentifiers.swift). Das Präfix lesen wir aus der eigenen Bundle-ID,
/// damit App und Widget dieselbe Gruppe finden, egal unter welcher Apple-ID gebaut.
public enum SharedStore {
    public static func groupCandidates(bundleID: String?) -> [String] {
        var ids: [String] = []
        if let bundleID,
           let first = bundleID.split(separator: ".").first,
           first.hasPrefix("XTL-") {
            ids.append("group.\(first).\(SQConfig.groupSuffix)")
        }
        ids.append("group.\(SQConfig.groupSuffix)")
        return ids
    }

    /// nil, wenn keine der Gruppen in den Entitlements steht (iOS liefert dann nil).
    public static func containerURL() -> URL? {
        for id in groupCandidates(bundleID: Bundle.main.bundleIdentifier) {
            if let url = FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: id) {
                return url
            }
        }
        return nil
    }

    private static func fileURL(_ name: String) -> URL? {
        containerURL()?.appendingPathComponent(name)
    }

    private static func write<T: Encodable>(_ value: T, to name: String) {
        guard let url = fileURL(name), let data = try? JSONEncoder().encode(value) else { return }
        // Lesbar nach dem ersten Entsperren seit dem Neustart, damit das Widget
        // auch bei gesperrtem Gerät aktualisieren kann.
        try? data.write(to: url, options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication])
    }

    private static func read<T: Decodable>(_ type: T.Type, from name: String) -> T? {
        guard let url = fileURL(name), let data = try? Data(contentsOf: url) else { return nil }
        return try? JSONDecoder().decode(type, from: data)
    }

    private static func remove(_ name: String) {
        guard let url = fileURL(name) else { return }
        try? FileManager.default.removeItem(at: url)
    }

    // MARK: Login

    public static var session: StoredSession? { read(StoredSession.self, from: "session.json") }

    public static func saveSession(_ session: StoredSession) { write(session, to: "session.json") }

    public static func clearSession() {
        remove("session.json")
        remove("snapshot.json")
        remove("portrait.png")
    }

    // MARK: Letzter guter Stand (falls der Pi gerade nicht erreichbar ist)

    public static var lastSnapshot: WidgetSnapshot? { read(WidgetSnapshot.self, from: "snapshot.json") }

    public static func saveSnapshot(_ snapshot: WidgetSnapshot) { write(snapshot, to: "snapshot.json") }

    // MARK: Porträt (letztes erfolgreich geladenes PNG)

    public static var portrait: Data? {
        guard let url = fileURL("portrait.png") else { return nil }
        return try? Data(contentsOf: url)
    }

    public static func savePortrait(_ data: Data) {
        guard let url = fileURL("portrait.png") else { return }
        try? data.write(to: url, options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication])
    }
}
