import SwiftUI
import UIKit
import WebKit
import SaddleQuestShared

/// Die Web-App von saddlequest.de, wie in der Android-App live geladen
/// (Frontend-Änderungen kommen damit ohne neue App an).
struct WebView: UIViewRepresentable {
    let bridge: SessionBridge

    func makeCoordinator() -> Coordinator { Coordinator(bridge: bridge) }

    func makeUIView(context: Context) -> WKWebView {
        let config = WKWebViewConfiguration()
        // Persistenter Speicher: Login und Einstellungen überleben einen App-Neustart.
        config.websiteDataStore = .default()
        config.allowsInlineMediaPlayback = true
        // Erkennungszeichen für die Web-App: Hier ist der Standort schon freigegeben,
        // die Karte darf sich ohne Tipp selbst verorten (MapHome.tsx).
        config.applicationNameForUserAgent = "Mobile/15E148 SaddleQuestiOS"

        let web = WKWebView(frame: .zero, configuration: config)
        web.navigationDelegate = context.coordinator
        web.uiDelegate = context.coordinator
        web.allowsBackForwardNavigationGestures = true
        web.isInspectable = true

        // Randlos wie die Web-App: Die Seite nutzt viewport-fit=cover und
        // env(safe-area-inset-*) selbst. Ohne das hält die WebView Abstand zu
        // Aussparung und Home-Indikator, und dort bleibt ein weißer Balken.
        web.scrollView.contentInsetAdjustmentBehavior = .never
        // Kein Nachfedern und kein Pull-to-Refresh: sonst zieht ein Wischen
        // auf der Karte oder der Kopfleiste die ganze Seite mit.
        web.scrollView.bounces = false
        web.isOpaque = false
        web.backgroundColor = SQTheme.background
        web.scrollView.backgroundColor = SQTheme.background

        context.coordinator.webView = web
        bridge.attach(config.websiteDataStore.httpCookieStore)
        // Kaltstart per Tipp auf eine Mitteilung: gleich die richtige Seite laden.
        web.load(URLRequest(url: WebNavigator.shared.take() ?? SQConfig.siteURL))
        context.coordinator.observeNavigator()
        return web
    }

    func updateUIView(_ uiView: WKWebView, context: Context) {}

    @MainActor
    final class Coordinator: NSObject, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate {
        let bridge: SessionBridge
        weak var webView: WKWebView?
        /// Zielpfad je laufendem Download (FIT/ZWO-Workout, GPX-Export …).
        private var downloads: [ObjectIdentifier: URL] = [:]

        init(bridge: SessionBridge) { self.bridge = bridge }

        /// Tipp auf eine Werkstatt-Mitteilung bei laufender App: Seite wechseln.
        func observeNavigator() {
            NotificationCenter.default.addObserver(
                forName: WebNavigator.notification, object: nil, queue: .main
            ) { [weak self] _ in
                MainActor.assumeIsolated {
                    guard let url = WebNavigator.shared.take() else { return }
                    self?.webView?.load(URLRequest(url: url))
                }
            }
        }

        func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
            bridge.pageDidLoad(webView.configuration.websiteDataStore.httpCookieStore)
        }

        private static func isOwnSite(_ url: URL) -> Bool {
            guard let host = url.host?.lowercased() else { return false }
            return host == SQConfig.cookieDomain || host.hasSuffix("." + SQConfig.cookieDomain)
        }

        /// Fremde Seiten (Strava, Komoot, Karten-Quellen, mailto: …) öffnen im
        /// System statt in der App. Eingebettete Frames bleiben unberührt.
        func webView(
            _ webView: WKWebView,
            decidePolicyFor navigationAction: WKNavigationAction
        ) async -> WKNavigationActionPolicy {
            // <a download> (Web-Pfad des Workout- und GPX-Exports): als Datei holen,
            // nicht als Seite anzeigen.
            if navigationAction.shouldPerformDownload {
                return .download
            }
            guard let url = navigationAction.request.url,
                  navigationAction.targetFrame?.isMainFrame ?? true else {
                return .allow
            }
            let scheme = url.scheme?.lowercased() ?? ""
            if ["about", "blob", "data"].contains(scheme) || Self.isOwnSite(url) {
                return .allow
            }
            UIApplication.shared.open(url, options: [:], completionHandler: nil)
            return .cancel
        }

        /// Antworten mit „Content-Disposition: attachment" (oder einem Typ, den die
        /// WebView nicht anzeigen kann) werden heruntergeladen. Sonst zeigt WebKit
        /// z. B. die ZWO-Datei (XML) als schwarze Seite an, und man steckt fest.
        func webView(
            _ webView: WKWebView,
            decidePolicyFor navigationResponse: WKNavigationResponse
        ) async -> WKNavigationResponsePolicy {
            if let http = navigationResponse.response as? HTTPURLResponse,
               let disposition = http.value(forHTTPHeaderField: "Content-Disposition"),
               disposition.lowercased().hasPrefix("attachment") {
                return .download
            }
            return navigationResponse.canShowMIMEType ? .allow : .download
        }

        func webView(
            _ webView: WKWebView,
            navigationAction: WKNavigationAction,
            didBecome download: WKDownload
        ) {
            download.delegate = self
        }

        func webView(
            _ webView: WKWebView,
            navigationResponse: WKNavigationResponse,
            didBecome download: WKDownload
        ) {
            download.delegate = self
        }

        // MARK: Downloads → Teilen-Menü („In Dateien sichern", Zwift, Radcomputer-App …)

        func download(
            _ download: WKDownload,
            decideDestinationUsing response: URLResponse,
            suggestedFilename: String
        ) async -> URL? {
            let dir = FileManager.default.temporaryDirectory
                .appendingPathComponent("Downloads", isDirectory: true)
            try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
            let name = (suggestedFilename as NSString).lastPathComponent
            let target = dir.appendingPathComponent(name.isEmpty ? "saddlequest-download" : name)
            try? FileManager.default.removeItem(at: target)
            downloads[ObjectIdentifier(download)] = target
            return target
        }

        func downloadDidFinish(_ download: WKDownload) {
            guard let file = downloads.removeValue(forKey: ObjectIdentifier(download)) else { return }
            share(file)
        }

        func download(_ download: WKDownload, didFailWithError error: any Error, resumeData: Data?) {
            downloads.removeValue(forKey: ObjectIdentifier(download))
        }

        private func share(_ file: URL) {
            guard let web = webView, var top = web.window?.rootViewController else { return }
            while let presented = top.presentedViewController { top = presented }
            let sheet = UIActivityViewController(activityItems: [file], applicationActivities: nil)
            // iPad: Das Teilen-Menü braucht einen Anker.
            sheet.popoverPresentationController?.sourceView = web
            sheet.popoverPresentationController?.sourceRect = CGRect(
                x: web.bounds.midX, y: web.bounds.midY, width: 1, height: 1
            )
            top.present(sheet, animated: true)
        }

        /// Links mit target="_blank": eigene Seite in der Ansicht, fremde im System.
        func webView(
            _ webView: WKWebView,
            createWebViewWith configuration: WKWebViewConfiguration,
            for navigationAction: WKNavigationAction,
            windowFeatures: WKWindowFeatures
        ) -> WKWebView? {
            if let url = navigationAction.request.url {
                if Self.isOwnSite(url) {
                    webView.load(navigationAction.request)
                } else {
                    UIApplication.shared.open(url, options: [:], completionHandler: nil)
                }
            }
            return nil
        }
    }
}

/// Hintergrund der Web-App (theme-color in frontend/index.html), damit beim
/// Laden und an den Rändern kein Weiß aufblitzt.
enum SQTheme {
    static let background = UIColor(red: 0x07 / 255, green: 0x0B / 255, blue: 0x12 / 255, alpha: 1)
}
