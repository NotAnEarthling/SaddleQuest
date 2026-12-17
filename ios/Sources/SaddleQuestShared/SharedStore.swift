import Foundation
import Security

public enum SQConfig {
    /// Die App lädt die Web-App live von hier (wie die Android-App, mobile/README.md).
    public static let siteURL = URL(string: "https://saddlequest.de")!
    /// Single-Origin: dieselbe Domain, Präfix /api (frontend/nginx.conf strippt es).
    public static let apiBase = URL(string: "https://saddlequest.de/api")!
    /// Name des httponly-Session-Cookies (src/saddlequest/api/routes/common.py).
    public static let sessionCookie = "sq_session"
    public static let cookieDomain = "saddlequest.de"
    /// Gemeinsame Schlüsselbund-Gruppe von App und Widget, ohne Team-Präfix
    /// (steht so in Support/*.entitlements hinter $(AppIdentifierPrefix)).
    public static let keychainGroupSuffix = "net.saddlequest.shared"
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

/// Wie App und Widget den Login teilen: über eine gemeinsame Schlüsselbund-Gruppe.
///
/// Eigentlich wäre das eine App-Gruppe. Apple lässt kostenlose Apple-IDs aber
/// keine neuen App-Gruppen mehr anlegen („Application Group … is not available",
/// siehe xtool PR 482). Schlüsselbund-Gruppen unter dem eigenen Team-Präfix
/// erlauben Entwicklungsprofile dagegen (`<TeamID>.*`). Das Team-Präfix kennt
/// erst die signierte App; wir lesen es zur Laufzeit aus dem Schlüsselbund.
///
/// Der Rest (letzter Stand, Porträt) ist nur Zwischenspeicher des Widgets und
/// liegt in dessen eigenem Caches-Ordner, nicht geteilt.
public enum SharedStore {
    private static let service = "net.saddlequest.session"
    private static let account = "sq_session"

    /// Team-Präfix (z. B. „ABCDE12345"), ausgelesen über einen Hilfseintrag:
    /// Ohne angegebene Gruppe landet er in der Standardgruppe `<Präfix>.<BundleID>`.
    public static let teamPrefix: String? = {
        let probe: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: "net.saddlequest.prefix-probe",
            kSecAttrAccount as String: "probe",
        ]
        var query = probe
        query[kSecReturnAttributes as String] = true
        var result: CFTypeRef?
        var status = SecItemCopyMatching(query as CFDictionary, &result)
        if status == errSecItemNotFound {
            var add = probe
            add[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlock
            add[kSecReturnAttributes as String] = true
            status = SecItemAdd(add as CFDictionary, &result)
        }
        guard status == errSecSuccess,
              let attrs = result as? [String: Any],
              let group = attrs[kSecAttrAccessGroup as String] as? String,
              let prefix = group.split(separator: ".").first else { return nil }
        return String(prefix)
    }()

    public static var accessGroup: String? {
        teamPrefix.map { "\($0).\(SQConfig.keychainGroupSuffix)" }
    }

    private static func baseQuery() -> [String: Any]? {
        guard let accessGroup else { return nil }
        return [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: account,
            kSecAttrAccessGroup as String: accessGroup,
        ]
    }

    // MARK: Login

    public static var session: StoredSession? {
        guard var query = baseQuery() else { return nil }
        query[kSecReturnData as String] = true
        query[kSecMatchLimit as String] = kSecMatchLimitOne
        var result: CFTypeRef?
        guard SecItemCopyMatching(query as CFDictionary, &result) == errSecSuccess,
              let data = result as? Data else { return nil }
        return try? JSONDecoder().decode(StoredSession.self, from: data)
    }

    /// true, wenn der Login im gemeinsamen Schlüsselbund liegt.
    @discardableResult
    public static func saveSession(_ session: StoredSession) -> Bool {
        guard let query = baseQuery(), let data = try? JSONEncoder().encode(session) else { return false }
        let update: [String: Any] = [kSecValueData as String: data]
        var status = SecItemUpdate(query as CFDictionary, update as CFDictionary)
        if status == errSecItemNotFound {
            var add = query
            add[kSecValueData as String] = data
            // Lesbar nach dem ersten Entsperren seit dem Neustart, damit das
            // Widget auch bei gesperrtem Gerät aktualisieren kann. Nicht in Backups.
            add[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
            status = SecItemAdd(add as CFDictionary, nil)
        }
        return status == errSecSuccess
    }

    public static func clearSession() {
        guard let query = baseQuery() else { return }
        SecItemDelete(query as CFDictionary)
    }

    // MARK: Zwischenspeicher des Widgets (letzter guter Stand, Porträt)

    private static func cacheURL(_ name: String) -> URL? {
        FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask).first?
            .appendingPathComponent(name)
    }

    public static var lastSnapshot: WidgetSnapshot? {
        guard let url = cacheURL("snapshot.json"), let data = try? Data(contentsOf: url) else { return nil }
        return try? JSONDecoder().decode(WidgetSnapshot.self, from: data)
    }

    public static func saveSnapshot(_ snapshot: WidgetSnapshot) {
        guard let url = cacheURL("snapshot.json"), let data = try? JSONEncoder().encode(snapshot) else { return }
        try? data.write(to: url, options: .atomic)
    }

    public static var portrait: Data? {
        guard let url = cacheURL("portrait.png") else { return nil }
        return try? Data(contentsOf: url)
    }

    public static func savePortrait(_ data: Data) {
        guard let url = cacheURL("portrait.png") else { return }
        try? data.write(to: url, options: .atomic)
    }
}
