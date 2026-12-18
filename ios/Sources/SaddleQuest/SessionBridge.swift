import Foundation
import WebKit
import WidgetKit
import SaddleQuestShared

/// Übernimmt den Login aus der Web-Ansicht für das Widget.
///
/// Die Web-App meldet sich wie im Browser an: Der Server setzt das httponly-Cookie
/// `sq_session`. JavaScript kommt da bewusst nicht heran, nativer Code über den
/// Cookie-Speicher der Web-Ansicht schon. Wir legen den Wert im gemeinsamen Schlüsselbund ab,
/// das Widget schickt ihn als Cookie an dieselbe API. Am Server ändert sich nichts.
@MainActor
final class SessionBridge: NSObject, ObservableObject, WKHTTPCookieStoreObserver {
    @Published private(set) var notice: String?

    private var knownToken: String? = SharedStore.session?.token
    private var pageLoaded = false
    private var hideTask: Task<Void, Never>?

    override init() {
        super.init()
        if SharedStore.accessGroup == nil {
            // Ohne Team-Präfix kein gemeinsamer Schlüsselbund (Signier-Problem).
            show("Widget-Speicher nicht erreichbar. Das Widget bleibt leer.", seconds: 8)
        }
    }

    func attach(_ store: WKHTTPCookieStore) {
        store.add(self)
    }

    /// Nach jedem fertig geladenen Seitenaufruf: Erst dann ist ein fehlendes
    /// Cookie ein echtes Abmelden und kein „noch nicht geladen".
    func pageDidLoad(_ store: WKHTTPCookieStore) {
        pageLoaded = true
        sync(store)
    }

    func cookiesDidChange(in cookieStore: WKHTTPCookieStore) {
        sync(cookieStore)
    }

    private func sync(_ store: WKHTTPCookieStore) {
        Task { @MainActor in
            let cookies = await store.allCookies()
            apply(cookies)
        }
    }

    private func apply(_ cookies: [HTTPCookie]) {
        let cookie = cookies.first {
            $0.name == SQConfig.sessionCookie && $0.domain.hasSuffix(SQConfig.cookieDomain)
        }

        if let cookie {
            guard cookie.value != knownToken else { return }
            guard SharedStore.saveSession(StoredSession(token: cookie.value, expires: cookie.expiresDate)) else {
                // Meist fehlt die Schlüsselbund-Gruppe in der Signatur (xtool ohne PR 482).
                show("Login konnte nicht ans Widget übergeben werden (Schlüsselbund-Gruppe fehlt).", seconds: 8)
                return
            }
            knownToken = cookie.value
            WidgetCenter.shared.reloadAllTimelines()
            if cookie.expiresDate == nil {
                // Ohne „Angemeldet bleiben" verwirft der Server die Sitzung nach 12 h.
                show("Widget verbunden, aber nur für 12 Stunden. Melde dich mit „Angemeldet bleiben“ an, dann hält es 30 Tage.", seconds: 8)
            } else {
                show("Widget verbunden ✓")
            }
        } else if pageLoaded, knownToken != nil {
            knownToken = nil
            SharedStore.clearSession()
            WidgetCenter.shared.reloadAllTimelines()
            show("Abgemeldet. Das Widget zeigt nichts mehr an.")
        }
    }

    private func show(_ text: String, seconds: Double = 3) {
        notice = text
        hideTask?.cancel()
        hideTask = Task { @MainActor [weak self] in
            try? await Task.sleep(for: .seconds(seconds))
            guard !Task.isCancelled else { return }
            self?.notice = nil
        }
    }
}
