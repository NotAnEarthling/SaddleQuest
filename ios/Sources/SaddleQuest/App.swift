import SwiftUI
import WidgetKit
import SaddleQuestShared

@main
struct SaddleQuestApp: App {
    @StateObject private var bridge = SessionBridge()
    @Environment(\.scenePhase) private var scenePhase

    var body: some Scene {
        WindowGroup {
            WebView(bridge: bridge)
                .ignoresSafeArea()
                .background(Color(SQTheme.background).ignoresSafeArea())
                .overlay(alignment: .bottom) {
                    if let notice = bridge.notice {
                        NoticeBanner(text: notice)
                            .padding(.bottom, 24)
                            .transition(.move(edge: .bottom).combined(with: .opacity))
                    }
                }
                .animation(.easeInOut(duration: 0.25), value: bridge.notice)
        }
        .onChange(of: scenePhase) { _, phase in
            // App geöffnet: das Widget gleich mit frischen Zahlen versorgen.
            if phase == .active { WidgetCenter.shared.reloadAllTimelines() }
        }
    }
}

private struct NoticeBanner: View {
    let text: String

    var body: some View {
        Text(text)
            .font(.footnote.weight(.semibold))
            .multilineTextAlignment(.center)
            .foregroundStyle(.white)
            .padding(.horizontal, 16)
            .padding(.vertical, 10)
            .background(Color(red: 0.45, green: 0.08, blue: 0.10).opacity(0.95), in: Capsule())
            .overlay(Capsule().stroke(Color(red: 0.95, green: 0.75, blue: 0.30), lineWidth: 1))
            .padding(.horizontal, 20)
    }
}
