import Foundation

// Nur die Felder, die das Widget zeigt. Die vollständigen Schemas stehen in
// src/saddlequest/api/schemas.py (UserOut, StatusOut, QuestsOut). Alles, was
// fehlen könnte, ist optional, damit eine spätere API-Erweiterung das Widget
// nicht bricht.

public struct SQUser: Codable, Sendable {
    public var name: String
    public var username: String?

    public init(name: String, username: String?) {
        self.name = name
        self.username = username
    }
}

public struct SQStatus: Codable, Sendable {
    public var level: Int
    public var totalXp: Double
    public var xpIntoLevel: Double
    public var xpForNextLevel: Double
    public var formStufe: String?
    public var formDivision: Int?
    public var mana: Double?
    public var recoveryAdvised: Bool?

    /// Anteil 0…1 am aktuellen Level.
    public var levelProgress: Double {
        guard xpForNextLevel > 0 else { return 0 }
        return min(max(xpIntoLevel / xpForNextLevel, 0), 1)
    }

    public init(level: Int, totalXp: Double, xpIntoLevel: Double, xpForNextLevel: Double, formStufe: String?, formDivision: Int?, mana: Double?, recoveryAdvised: Bool?) {
        self.level = level
        self.totalXp = totalXp
        self.xpIntoLevel = xpIntoLevel
        self.xpForNextLevel = xpForNextLevel
        self.formStufe = formStufe
        self.formDivision = formDivision
        self.mana = mana
        self.recoveryAdvised = recoveryAdvised
    }
}

public struct SQQuest: Codable, Sendable {
    public var title: String
    public var workout: String
    public var durationMin: Int?

    public init(title: String, workout: String, durationMin: Int?) {
        self.title = title
        self.workout = workout
        self.durationMin = durationMin
    }
}

public struct SQWeekly: Codable, Sendable {
    public var title: String
    public var ridesTarget: Int
    public var hardRidesTarget: Int
    public var ridesDone: Int
    public var hardRidesDone: Int

    public init(title: String, ridesTarget: Int, hardRidesTarget: Int, ridesDone: Int, hardRidesDone: Int) {
        self.title = title
        self.ridesTarget = ridesTarget
        self.hardRidesTarget = hardRidesTarget
        self.ridesDone = ridesDone
        self.hardRidesDone = hardRidesDone
    }
}

public struct SQExploration: Codable, Sendable {
    public var quest: SQQuest
    public var exploredCellCount: Int
    public var completed: Bool

    public init(quest: SQQuest, exploredCellCount: Int, completed: Bool) {
        self.quest = quest
        self.exploredCellCount = exploredCellCount
        self.completed = completed
    }
}

public struct SQCampaign: Codable, Sendable {
    public var title: String
    public var chapterIndex: Int
    public var chapterCount: Int
    public var chapterTitle: String

    public init(title: String, chapterIndex: Int, chapterCount: Int, chapterTitle: String) {
        self.title = title
        self.chapterIndex = chapterIndex
        self.chapterCount = chapterCount
        self.chapterTitle = chapterTitle
    }
}

public struct SQQuests: Codable, Sendable {
    public var daily: SQQuest
    public var dailyDone: Bool?
    public var weekly: SQWeekly?
    public var exploration: SQExploration?
    public var campaign: SQCampaign?

    public init(daily: SQQuest, dailyDone: Bool?, weekly: SQWeekly?, exploration: SQExploration?, campaign: SQCampaign?) {
        self.daily = daily
        self.dailyDone = dailyDone
        self.weekly = weekly
        self.exploration = exploration
        self.campaign = campaign
    }
}

/// Alles, was eine Widget-Ansicht braucht, in einem Stück.
public struct WidgetSnapshot: Codable, Sendable {
    public var user: SQUser
    public var status: SQStatus
    /// Die Quests hängen von Wetter/OSM ab und können länger dauern; fehlen sie,
    /// zeigt das Figur-Widget trotzdem Level und XP.
    public var quests: SQQuests?
    public var fetchedAt: Date

    public init(user: SQUser, status: SQStatus, quests: SQQuests?, fetchedAt: Date) {
        self.user = user
        self.status = status
        self.quests = quests
        self.fetchedAt = fetchedAt
    }
}

public enum SQError: Error, Sendable {
    /// In der App noch nicht angemeldet (kein Login im gemeinsamen Schlüsselbund).
    case notLoggedIn
    /// Der Server kennt die Sitzung nicht mehr (abgelaufen, abgemeldet, Passwort geändert).
    case sessionExpired
    /// 403: z. B. neue Rechtstexte zustimmen oder E-Mail bestätigen, das geht nur in der App.
    case actionRequired
    case http(Int)
    case network

    public var message: String {
        switch self {
        case .notLoggedIn: return "Öffne die SaddleQuest-App und melde dich an."
        case .sessionExpired: return "Anmeldung abgelaufen. Öffne die App und melde dich neu an."
        case .actionRequired: return "Öffne die App, dort wartet etwas auf dich."
        case .http(let code): return "Server antwortet mit \(code)."
        case .network: return "Keine Verbindung zu saddlequest.de."
        }
    }
}

public struct SQClient: Sendable {
    public let token: String

    public init(token: String) { self.token = token }

    /// Nimmt den Login aus dem gemeinsamen Schlüsselbund.
    public static func fromSharedStore() throws -> SQClient {
        guard let session = SharedStore.session else { throw SQError.notLoggedIn }
        return SQClient(token: session.token)
    }

    private static let decoder: JSONDecoder = {
        let d = JSONDecoder()
        d.keyDecodingStrategy = .convertFromSnakeCase
        return d
    }()

    public func get<T: Decodable>(_ path: String, as type: T.Type, timeout: TimeInterval = 15) async throws -> T {
        var request = URLRequest(url: SQConfig.apiBase.appendingPathComponent(path))
        request.timeoutInterval = timeout
        // Das Cookie von Hand setzen, nicht über den geteilten Cookie-Speicher:
        // Das Widget hat keinen Zugriff auf den der Web-Ansicht.
        request.httpShouldHandleCookies = false
        request.setValue("\(SQConfig.sessionCookie)=\(token)", forHTTPHeaderField: "Cookie")
        request.setValue("application/json", forHTTPHeaderField: "Accept")

        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await URLSession.shared.data(for: request)
        } catch {
            throw SQError.network
        }
        let code = (response as? HTTPURLResponse)?.statusCode ?? 0
        switch code {
        case 200..<300: break
        case 401: throw SQError.sessionExpired
        case 403: throw SQError.actionRequired
        default: throw SQError.http(code)
        }
        return try Self.decoder.decode(T.self, from: data)
    }

    /// Porträt der eigenen 3D-Figur (PNG, rendert die Web-App und lädt es hoch).
    /// nil bei 404 (noch keins hochgeladen) oder Fehler: dann zeigt das Widget das Symbol.
    public func fetchPortrait() async -> Data? {
        var request = URLRequest(url: SQConfig.apiBase.appendingPathComponent("me/widget/portrait.png"))
        request.timeoutInterval = 15
        request.httpShouldHandleCookies = false
        request.setValue("\(SQConfig.sessionCookie)=\(token)", forHTTPHeaderField: "Cookie")
        guard let result = try? await URLSession.shared.data(for: request),
              (result.1 as? HTTPURLResponse)?.statusCode == 200,
              !result.0.isEmpty else { return nil }
        return result.0
    }

    /// Ergebnis eines Fahrt-Uploads (POST /api/me/rides).
    public enum UploadResult: Sendable {
        case saved
        /// 409: Die Fahrt kennt der Server schon. Für uns dasselbe wie gespeichert.
        case duplicate
        /// 422: Der Server lehnt die Fahrt ab (keine Radfahrt, unplausibel). Nicht erneut versuchen.
        case rejected(String)
        /// Netz, 5xx, abgelaufener Login: später erneut versuchen.
        case failed(SQError)
    }

    /// Lädt eine Fahrt als GPX hoch, genau wie ein Datei-Import in der Web-App.
    public func uploadRide(gpx: Data, filename: String) async -> UploadResult {
        let boundary = "sq-\(UUID().uuidString)"
        var body = Data()
        body.append(Data("--\(boundary)\r\n".utf8))
        body.append(Data("Content-Disposition: form-data; name=\"file\"; filename=\"\(filename)\"\r\n".utf8))
        body.append(Data("Content-Type: application/gpx+xml\r\n\r\n".utf8))
        body.append(gpx)
        body.append(Data("\r\n--\(boundary)--\r\n".utf8))

        var request = URLRequest(url: SQConfig.apiBase.appendingPathComponent("me/rides"))
        request.httpMethod = "POST"
        // Der Server rechnet Untergrund und Höhe nach, das dauert auf dem Pi.
        request.timeoutInterval = 120
        request.httpShouldHandleCookies = false
        request.setValue("\(SQConfig.sessionCookie)=\(token)", forHTTPHeaderField: "Cookie")
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        request.setValue("application/json", forHTTPHeaderField: "Accept")

        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await URLSession.shared.upload(for: request, from: body)
        } catch {
            return .failed(.network)
        }
        switch (response as? HTTPURLResponse)?.statusCode ?? 0 {
        case 200..<300: return .saved
        case 409: return .duplicate
        case 401: return .failed(.sessionExpired)
        case 403: return .failed(.actionRequired)
        case 422:
            // detail = {code, message[, params]} (routes/common.py: _api_error)
            struct Body: Decodable { struct Detail: Decodable { let message: String? }; let detail: Detail? }
            let text = (try? JSONDecoder().decode(Body.self, from: data))?.detail?.message
            return .rejected(text ?? "Der Server hat die Fahrt nicht angenommen.")
        case let code: return .failed(.http(code))
        }
    }

    private func optionalQuests() async -> SQQuests? {
        try? await get("me/quests/today", as: SQQuests.self, timeout: 20)
    }

    /// Holt Nutzer, Status und Quests. Die Quests dürfen scheitern (dann ohne).
    public func fetchSnapshot() async throws -> WidgetSnapshot {
        async let user = get("auth/me", as: SQUser.self)
        async let status = get("me/status", as: SQStatus.self)
        async let quests = optionalQuests()
        return WidgetSnapshot(
            user: try await user,
            status: try await status,
            quests: await quests,
            fetchedAt: Date()
        )
    }
}
