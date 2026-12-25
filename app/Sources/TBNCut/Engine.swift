import Foundation

/// The part of TBN Cut that does the editing (`python -m tbncut.dashboard`). The app starts it when it isn't running
/// yet, starts it again if it stops by accident, and closes it on quit unless a video is still being made.
@MainActor
final class Engine: ObservableObject {
    enum State: Equatable { case starting, ready, failed(String) }

    static let page = URL(string: "http://127.0.0.1:4321/app")!
    private static let jobs = URL(string: "http://127.0.0.1:4321/api/jobs")!
    private static let tries = 60
    private static let mostRestarts = 3

    @Published private(set) var state = State.starting
    private var process: Process?
    private var restarts = 0
    private var isQuitting = false

    /// Written into the app when it's built.
    private var project: URL? {
        (Bundle.main.object(forInfoDictionaryKey: "TBNCutProject") as? String).map { URL(fileURLWithPath: $0, isDirectory: true) }
    }

    func start() async {
        state = .starting
        askForDrives()
        if await answers() { state = .ready; return }
        do { try launch() } catch { state = .failed(error.localizedDescription); return }
        for _ in 0..<Self.tries {
            try? await Task.sleep(for: .milliseconds(500))
            if await answers() { state = .ready; return }
            if process?.isRunning != true { break }
        }
        state = .failed("TBN Cut couldn't start. The details are in output/_dashboard.log.")
    }

    /// The clips live on external drives. The first look makes macOS ask right away, not in the middle of an edit,
    /// and its answer counts for the engine too. Nothing is read or changed here.
    private func askForDrives() {
        Task.detached {
            let drives = FileManager.default.mountedVolumeURLs(includingResourceValuesForKeys: [.volumeIsInternalKey], options: .skipHiddenVolumes) ?? []
            for drive in drives where (try? drive.resourceValues(forKeys: [.volumeIsInternalKey]))?.volumeIsInternal != true {
                _ = try? FileManager.default.contentsOfDirectory(atPath: drive.path)
            }
        }
    }

    func retry() async {
        restarts = 0
        await start()
    }

    private func launch() throws {
        guard let project, FileManager.default.fileExists(atPath: project.appendingPathComponent("tbncut").path) else {
            throw CocoaError(.fileNoSuchFile, userInfo: [NSLocalizedDescriptionKey:
                "TBN Cut's folder has moved. Build the app again with app/scripts/make-app.sh."])
        }
        try FileManager.default.createDirectory(at: project.appendingPathComponent("output"), withIntermediateDirectories: true)
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/bin/bash")
        process.arguments = ["-c", """
            [ -f ~/.tbn-cut.env ] && . ~/.tbn-cut.env
            PYTHONPATH= OPENCV_LOG_LEVEL=ERROR exec ~/.ai-video-editor/venv/bin/python -m tbncut.dashboard > output/_dashboard.log 2>&1
            """]
        process.currentDirectoryURL = project
        process.standardInput = FileHandle.nullDevice
        process.terminationHandler = { [weak self] _ in Task { @MainActor in await self?.stopped() } }
        try process.run()
        self.process = process
    }

    private func stopped() async {
        guard !isQuitting, state == .ready else { return }
        guard restarts < Self.mostRestarts else {
            state = .failed("TBN Cut keeps stopping. The details are in output/_dashboard.log.")
            return
        }
        restarts += 1
        await start()
    }

    private func answers() async -> Bool {
        var request = URLRequest(url: Self.page, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 2)
        request.httpMethod = "GET"
        guard let (_, reply) = try? await URLSession.shared.data(for: request) else { return false }
        return (reply as? HTTPURLResponse)?.statusCode == 200
    }

    private func isMakingVideo() async -> Bool {
        let request = URLRequest(url: Self.jobs, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 5)
        guard let (data, _) = try? await URLSession.shared.data(for: request),
              let jobs = try? JSONSerialization.jsonObject(with: data) as? [[String: Any]] else { return false }
        return jobs.contains { ["queued", "running"].contains($0["status"] as? String ?? "") }
    }

    /// A video that's being made carries on after the window closes.
    func quit() async {
        isQuitting = true
        guard let process, process.isRunning, await !isMakingVideo() else { return }
        process.terminate()
    }
}
