import AppKit
import SwiftUI

enum Brand {
    static let desk = NSColor(srgbRed: 0.043, green: 0.067, blue: 0.188, alpha: 1)
    static let navy = NSColor(srgbRed: 0.078, green: 0.118, blue: 0.275, alpha: 1)
    static let green = Color(red: 0.255, green: 0.690, blue: 0.431)
    static let cream = Color(red: 1, green: 0.961, blue: 0.878)
}

@main
struct TBNCutApp: App {
    @NSApplicationDelegateAdaptor(Delegate.self) private var delegate

    var body: some Scene {
        Window("TBN Cut", id: "main") {
            RootView(engine: delegate.engine)
                .frame(minWidth: 1000, minHeight: 680)
                .background(WindowLook())
                .toolbarBackground(Color(nsColor: Brand.navy), for: .windowToolbar)
                .toolbarBackground(.visible, for: .windowToolbar)
        }
        .defaultSize(width: 1440, height: 900)
    }
}

@MainActor
final class Delegate: NSObject, NSApplicationDelegate {
    let engine = Engine()

    func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { true }

    func applicationShouldTerminate(_ app: NSApplication) -> NSApplication.TerminateReply {
        Task {
            await engine.quit()
            app.reply(toApplicationShouldTerminate: true)
        }
        return .terminateLater
    }
}

struct RootView: View {
    @ObservedObject var engine: Engine

    var body: some View {
        ZStack {
            Color(nsColor: Brand.desk).ignoresSafeArea()
            switch engine.state {
            case .ready: WebPage(url: Engine.page)
            case .starting:
                VStack(spacing: 16) {
                    ProgressView().controlSize(.large)
                    Text("Opening TBN Cut…").font(.title3.weight(.semibold))
                }
            case .failed(let why):
                VStack(spacing: 16) {
                    Text(why).font(.title3.weight(.semibold)).multilineTextAlignment(.center).frame(maxWidth: 460)
                    Button("Try again") { Task { await engine.retry() } }.buttonStyle(.borderedProminent).tint(Brand.green).controlSize(.large)
                }
            }
        }
        .foregroundStyle(Brand.cream)
        .preferredColorScheme(.dark)
        .task { await engine.start() }
    }
}

/// The title bar in TBN's navy, like the rest of the app.
private struct WindowLook: NSViewRepresentable {
    final class Probe: NSView {
        override func viewDidMoveToWindow() {
            window?.titlebarAppearsTransparent = true
            window?.backgroundColor = Brand.navy
        }
    }
    func makeNSView(context: Context) -> Probe { Probe() }
    func updateNSView(_ view: Probe, context: Context) {}
}
