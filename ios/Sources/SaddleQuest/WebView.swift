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

        let web = WKWebView(frame: .zero, configuration: config)
        web.navigationDelegate = context.coordinator
        web.uiDelegate = context.coordinator
        web.allowsBackForwardNavigationGestures = true
        web.isInspectable = true

        let refresh = UIRefreshControl()
        refresh.addTarget(context.coordinator, action: #selector(Coordinator.reload(_:)), for: .valueChanged)
        web.scrollView.refreshControl = refresh

        context.coordinator.webView = web
        bridge.attach(config.websiteDataStore.httpCookieStore)
        web.load(URLRequest(url: SQConfig.siteURL))
        return web
    }

    func updateUIView(_ uiView: WKWebView, context: Context) {}

    @MainActor
    final class Coordinator: NSObject, WKNavigationDelegate, WKUIDelegate {
        let bridge: SessionBridge
        weak var webView: WKWebView?

        init(bridge: SessionBridge) { self.bridge = bridge }

        @objc func reload(_ sender: UIRefreshControl) {
            webView?.reload()
            sender.endRefreshing()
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
