import AppKit
import SwiftUI
import WebKit

/// Shows TBN Cut's own page. Other websites open in the browser, and downloads land in Downloads.
struct WebPage: NSViewRepresentable {
    let url: URL

    func makeCoordinator() -> Guide { Guide() }

    func makeNSView(context: Context) -> WKWebView {
        let settings = WKWebViewConfiguration()
        settings.mediaTypesRequiringUserActionForPlayback = []
        settings.preferences.isElementFullscreenEnabled = true
        let view = WKWebView(frame: .zero, configuration: settings)
        view.navigationDelegate = context.coordinator
        view.uiDelegate = context.coordinator
        view.underPageBackgroundColor = Brand.desk
        view.load(URLRequest(url: url))
        return view
    }

    func updateNSView(_ view: WKWebView, context: Context) {}

    @MainActor
    final class Guide: NSObject, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate {
        private var files: [ObjectIdentifier: URL] = [:]

        private func isOurs(_ url: URL?) -> Bool {
            guard let url else { return false }
            return url.scheme == "about" || (url.host == Engine.page.host && url.port == Engine.page.port)
        }

        func webView(_ view: WKWebView, decidePolicyFor action: WKNavigationAction) async -> WKNavigationActionPolicy {
            guard isOurs(action.request.url) else {
                if let url = action.request.url, ["http", "https"].contains(url.scheme), action.navigationType == .linkActivated { NSWorkspace.shared.open(url) }
                return .cancel
            }
            return action.shouldPerformDownload ? .download : .allow
        }

        func webView(_ view: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) { download.delegate = self }

        func webView(_ view: WKWebView, createWebViewWith configuration: WKWebViewConfiguration, for action: WKNavigationAction,
                     windowFeatures: WKWindowFeatures) -> WKWebView? {
            if let url = action.request.url, ["http", "https"].contains(url.scheme) { NSWorkspace.shared.open(url) }
            return nil
        }

        func webViewWebContentProcessDidTerminate(_ view: WKWebView) { view.reload() }

        // MARK: downloads

        func download(_ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename: String) async -> URL? {
            let folder = FileManager.default.urls(for: .downloadsDirectory, in: .userDomainMask)[0]
            let name = suggestedFilename as NSString
            var place = folder.appendingPathComponent(suggestedFilename), copy = 2
            while FileManager.default.fileExists(atPath: place.path) {
                place = folder.appendingPathComponent("\(name.deletingPathExtension) \(copy).\(name.pathExtension)")
                copy += 1
            }
            files[ObjectIdentifier(download)] = place
            return place
        }

        func downloadDidFinish(_ download: WKDownload) {
            guard let file = files.removeValue(forKey: ObjectIdentifier(download)) else { return }
            NSWorkspace.shared.activateFileViewerSelecting([file])
        }

        func download(_ download: WKDownload, didFailWithError error: any Error, resumeData: Data?) {
            files.removeValue(forKey: ObjectIdentifier(download))
            show("The download didn't work. \(error.localizedDescription)")
        }

        // MARK: boxes the page asks for

        func webView(_ view: WKWebView, runJavaScriptAlertPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo) async { show(message) }

        func webView(_ view: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters, initiatedByFrame frame: WKFrameInfo) async -> [URL]? {
            let panel = NSOpenPanel()
            panel.allowsMultipleSelection = parameters.allowsMultipleSelection
            panel.canChooseDirectories = parameters.allowsDirectories
            return panel.runModal() == .OK ? panel.urls : nil
        }

        private func show(_ message: String) {
            let alert = NSAlert()
            alert.messageText = message
            alert.runModal()
        }
    }
}
