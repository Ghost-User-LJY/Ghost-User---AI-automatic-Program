import AppKit
import Darwin
import Foundation
import WebKit

final class Launcher: NSObject, NSApplicationDelegate, WKUIDelegate, WKNavigationDelegate, WKScriptMessageHandler {
    private var port = 8765
    private var buildID: String? { Bundle.main.object(forInfoDictionaryKey: "GhostUserBuildID") as? String }
    private var dashboard: URL { URL(string: "http://127.0.0.1:\(port)/")! }
    private var health: URL { dashboard.appendingPathComponent("api/health") }

    private var window: NSWindow!
    private var splashView: NSView!
    private var webView: WKWebView!
    private var dashboardLoadID: UUID?
    private var statusItem: NSStatusItem!
    private var statusMenuItem: NSMenuItem!

    private let statusDot = NSView()
    private let spinner = NSProgressIndicator()
    private let status = NSTextField(wrappingLabelWithString: "서버에 연결하는 중입니다.")
    private let retryButton = NSButton(title: "다시 연결", target: nil, action: nil)
    private let browserButton = NSButton(title: "외부 브라우저로 열기", target: nil, action: nil)

    private var server: Process?
    private var terminating = false
    private var connecting = false
    private var systemTermination = false
    private var terminationSource: DispatchSourceSignal?
    private let openExternalOnReady = CommandLine.arguments.contains("--external-browser")
    private var logHandle: FileHandle?

    func applicationDidFinishLaunching(_ notification: Notification) {
        signal(SIGTERM, SIG_IGN)
        let source = DispatchSource.makeSignalSource(signal: SIGTERM, queue: .main)
        source.setEventHandler { [weak self] in
            self?.systemTermination = true
            NSApp.terminate(nil)
        }
        source.resume()
        terminationSource = source

        setupMainMenu()
        setupStatusItem()
        makeWindow()
        connect()
    }

    private func setupMainMenu() {
        let menu = NSMenu()

        let appItem = NSMenuItem()
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "대시보드 창 열기", action: #selector(showDashboardWindow), keyEquivalent: "o")
        appMenu.addItem(withTitle: "새로고침", action: #selector(reloadDashboard), keyEquivalent: "r")
        appMenu.addItem(withTitle: "외부 브라우저로 열기", action: #selector(openExternalBrowser), keyEquivalent: "")
        appMenu.addItem(.separator())
        appMenu.addItem(withTitle: "창 닫기", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        appMenu.addItem(.separator())
        appMenu.addItem(withTitle: "Ghost User 종료", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appItem.submenu = appMenu
        menu.addItem(appItem)

        let editItem = NSMenuItem()
        let editMenu = NSMenu(title: "편집")
        editMenu.addItem(withTitle: "실행 취소", action: Selector(("undo:")), keyEquivalent: "z")
        editMenu.addItem(withTitle: "다시 실행", action: Selector(("redo:")), keyEquivalent: "Z")
        editMenu.addItem(.separator())
        editMenu.addItem(withTitle: "오려두기", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        editMenu.addItem(withTitle: "복사", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        editMenu.addItem(withTitle: "붙여넣기", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        editMenu.addItem(withTitle: "전체 선택", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editItem.submenu = editMenu
        menu.addItem(editItem)

        NSApp.mainMenu = menu
    }

    private func makeMenuBarIcon() -> NSImage {
        let size = NSSize(width: 18, height: 18)
        let image = NSImage(size: size, flipped: false) { _ in
            NSColor.black.setFill()
            let body = NSBezierPath()
            body.move(to: NSPoint(x: 3.5, y: 3.0))
            body.line(to: NSPoint(x: 3.5, y: 10.0))
            body.curve(
                to: NSPoint(x: 9.0, y: 15.5),
                controlPoint1: NSPoint(x: 3.5, y: 13.3),
                controlPoint2: NSPoint(x: 5.8, y: 15.5)
            )
            body.curve(
                to: NSPoint(x: 14.5, y: 10.0),
                controlPoint1: NSPoint(x: 12.2, y: 15.5),
                controlPoint2: NSPoint(x: 14.5, y: 13.3)
            )
            body.line(to: NSPoint(x: 14.5, y: 3.0))
            body.curve(
                to: NSPoint(x: 12.0, y: 4.6),
                controlPoint1: NSPoint(x: 13.8, y: 3.6),
                controlPoint2: NSPoint(x: 12.8, y: 4.6)
            )
            body.curve(
                to: NSPoint(x: 9.0, y: 3.0),
                controlPoint1: NSPoint(x: 11.2, y: 4.6),
                controlPoint2: NSPoint(x: 10.2, y: 3.6)
            )
            body.curve(
                to: NSPoint(x: 6.0, y: 4.6),
                controlPoint1: NSPoint(x: 7.8, y: 3.6),
                controlPoint2: NSPoint(x: 6.8, y: 4.6)
            )
            body.curve(
                to: NSPoint(x: 3.5, y: 3.0),
                controlPoint1: NSPoint(x: 5.2, y: 4.6),
                controlPoint2: NSPoint(x: 4.2, y: 3.6)
            )
            body.close()

            let leftEye = NSBezierPath(ovalIn: NSRect(x: 6.0, y: 8.6, width: 2.0, height: 2.2))
            let rightEye = NSBezierPath(ovalIn: NSRect(x: 10.0, y: 8.6, width: 2.0, height: 2.2))
            body.append(leftEye.reversed)
            body.append(rightEye.reversed)
            body.fill()
            return true
        }
        image.isTemplate = true
        return image
    }

    private func setupStatusItem() {
        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        if let button = statusItem.button {
            button.image = makeMenuBarIcon()
            button.toolTip = "Ghost User"
        }

        let menu = NSMenu()
        statusMenuItem = NSMenuItem(title: "서버 연결 중…", action: nil, keyEquivalent: "")
        statusMenuItem.isEnabled = false
        menu.addItem(statusMenuItem)
        menu.addItem(.separator())
        menu.addItem(withTitle: "대시보드 창 열기", action: #selector(showDashboardWindow), keyEquivalent: "")
        menu.addItem(withTitle: "새로고침", action: #selector(reloadDashboard), keyEquivalent: "")
        menu.addItem(withTitle: "외부 브라우저로 열기", action: #selector(openExternalBrowser), keyEquivalent: "")
        menu.addItem(.separator())
        menu.addItem(withTitle: "Ghost User 종료", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        statusItem.menu = menu
    }

    private func makeWindow() {
        window = NSWindow(
            contentRect: NSRect(x: 0, y: 0, width: 1240, height: 820),
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered,
            defer: false
        )
        window.title = "Ghost User"
        window.titleVisibility = .hidden
        window.titlebarAppearsTransparent = true
        window.backgroundColor = .windowBackgroundColor
        window.minSize = NSSize(width: 430, height: 620)
        window.isReleasedWhenClosed = false

        let root = NSView()
        root.translatesAutoresizingMaskIntoConstraints = false

        let config = WKWebViewConfiguration()
        config.preferences.setValue(true, forKey: "developerExtrasEnabled")
        config.userContentController.add(self, name: "dashboardReady")
        config.userContentController.addUserScript(WKUserScript(
            source: """
            window.ghostUserNativeDashboard = true;
            window.addEventListener('flutter-first-frame', () => {
                window.webkit.messageHandlers.dashboardReady.postMessage(true);
            }, { once: true });
            """,
            injectionTime: .atDocumentStart,
            forMainFrameOnly: true
        ))
        webView = WKWebView(frame: .zero, configuration: config)
        webView.translatesAutoresizingMaskIntoConstraints = false
        webView.uiDelegate = self
        webView.navigationDelegate = self
        webView.isHidden = true

        splashView = makeSplashView()
        splashView.translatesAutoresizingMaskIntoConstraints = false

        root.addSubview(webView)
        root.addSubview(splashView)
        NSLayoutConstraint.activate([
            webView.leadingAnchor.constraint(equalTo: root.leadingAnchor),
            webView.trailingAnchor.constraint(equalTo: root.trailingAnchor),
            webView.topAnchor.constraint(equalTo: root.topAnchor),
            webView.bottomAnchor.constraint(equalTo: root.bottomAnchor),
            splashView.leadingAnchor.constraint(equalTo: root.leadingAnchor),
            splashView.trailingAnchor.constraint(equalTo: root.trailingAnchor),
            splashView.topAnchor.constraint(equalTo: root.topAnchor),
            splashView.bottomAnchor.constraint(equalTo: root.bottomAnchor),
        ])

        window.contentView = root
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    private func makeSplashView() -> NSView {
        let container = NSView()
        container.wantsLayer = true
        container.layer?.backgroundColor = NSColor.windowBackgroundColor.cgColor
        let card = NSStackView()
        card.orientation = .vertical
        card.alignment = .leading
        card.spacing = 14
        card.translatesAutoresizingMaskIntoConstraints = false

        let header = NSStackView()
        header.orientation = .horizontal
        header.alignment = .centerY
        header.spacing = 12

        if let iconURL = Bundle.main.resourceURL?.appendingPathComponent("GhostUser.icns"),
           let icon = NSImage(contentsOf: iconURL) {
            let imageView = NSImageView(image: icon)
            imageView.translatesAutoresizingMaskIntoConstraints = false
            NSLayoutConstraint.activate([
                imageView.widthAnchor.constraint(equalToConstant: 48),
                imageView.heightAnchor.constraint(equalToConstant: 48),
            ])
            header.addArrangedSubview(imageView)
        }

        let heading = NSTextField(labelWithString: "Ghost User")
        heading.font = .systemFont(ofSize: 23, weight: .bold)
        header.addArrangedSubview(heading)

        statusDot.wantsLayer = true
        statusDot.layer?.cornerRadius = 5
        statusDot.layer?.backgroundColor = NSColor.systemOrange.cgColor
        statusDot.translatesAutoresizingMaskIntoConstraints = false
        NSLayoutConstraint.activate([
            statusDot.widthAnchor.constraint(equalToConstant: 10),
            statusDot.heightAnchor.constraint(equalToConstant: 10),
        ])

        spinner.style = .spinning
        spinner.controlSize = .small
        spinner.isDisplayedWhenStopped = false
        spinner.startAnimation(nil)

        status.textColor = .secondaryLabelColor
        let statusRow = NSStackView(views: [statusDot, spinner, status])
        statusRow.orientation = .horizontal
        statusRow.alignment = .centerY
        statusRow.spacing = 8

        retryButton.bezelStyle = .rounded
        retryButton.target = self
        retryButton.action = #selector(connect)
        browserButton.bezelStyle = .rounded
        browserButton.target = self
        browserButton.action = #selector(openExternalBrowser)
        browserButton.isEnabled = false

        let buttons = NSStackView(views: [retryButton, browserButton])
        buttons.spacing = 8

        card.addArrangedSubview(header)
        card.addArrangedSubview(statusRow)
        card.addArrangedSubview(buttons)

        container.addSubview(card)
        NSLayoutConstraint.activate([
            card.centerXAnchor.constraint(equalTo: container.centerXAnchor),
            card.centerYAnchor.constraint(equalTo: container.centerYAnchor),
            card.widthAnchor.constraint(lessThanOrEqualToConstant: 420),
            status.widthAnchor.constraint(lessThanOrEqualToConstant: 360),
        ])
        return container
    }

    private func setIndicator(color: NSColor, text: String, menuText: String, spinning: Bool = false) {
        statusDot.layer?.backgroundColor = color.cgColor
        if spinning {
            spinner.startAnimation(nil)
        } else {
            spinner.stopAnimation(nil)
        }
        status.stringValue = text
        statusMenuItem?.title = menuText
    }

    private func probe(port candidate: Int, _ completion: @escaping ([String: Any]?) -> Void) {
        var request = URLRequest(url: URL(string: "http://127.0.0.1:\(candidate)/api/health")!)
        request.timeoutInterval = 1
        request.cachePolicy = .reloadIgnoringLocalCacheData
        URLSession.shared.dataTask(with: request) { data, _, _ in
            let json = data.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
            DispatchQueue.main.async { completion(json ?? nil) }
        }.resume()
    }

    private func probe(_ completion: @escaping ([String: Any]?) -> Void) {
        probe(port: port, completion)
    }

    private func isCompatibleServer(_ result: [String: Any]?) -> Bool {
        guard let buildID = buildID, !buildID.isEmpty else { return false }
        return result?["service"] as? String == "ghost-user" && result?["build_id"] as? String == buildID
    }

    private func findExistingServer(port candidate: Int = 8765, completion: @escaping (Int, [String: Any]?) -> Void) {
        guard candidate <= 8775 else {
            completion(8765, nil)
            return
        }
        probe(port: candidate) { [weak self] result in
            guard let self = self else { return }
            if self.isCompatibleServer(result) {
                completion(candidate, result)
            } else {
                self.findExistingServer(port: candidate + 1, completion: completion)
            }
        }
    }

    @objc private func connect() {
        guard !connecting else { return }
        guard let buildID = buildID, !buildID.isEmpty else {
            failed("앱 빌드 식별자가 없습니다. 최신 DMG에서 다시 설치하세요.")
            return
        }
        dashboardLoadID = nil
        connecting = true
        retryButton.isEnabled = false
        browserButton.isEnabled = false
        webView.isHidden = true
        splashView.isHidden = false
        setIndicator(color: .systemOrange, text: "서버에 연결하는 중입니다.", menuText: "서버 연결 중…", spinning: true)
        findExistingServer { [weak self] foundPort, result in
            guard let self = self else { return }
            if result != nil {
                self.port = foundPort
                self.ready(result)
            } else {
                self.startServer()
            }
        }
    }

    private func startServer() {
        if let server = server, server.isRunning {
            waitForServer(remaining: 35)
            return
        }
        guard let resources = Bundle.main.resourceURL else {
            failed("앱 리소스를 찾을 수 없습니다.")
            return
        }
        guard let available = availablePort() else {
            failed("포트 8765~8775를 사용할 수 없습니다. 포트 사용 상태를 확인하세요.")
            return
        }
        port = available
        let executable = resources.appendingPathComponent("engine/ghost-user-server/ghost-user-server")
        let process = Process()
        process.executableURL = executable
        process.arguments = ["--port", String(port)]
        do {
            let logs = FileManager.default.homeDirectoryForCurrentUser
                .appendingPathComponent("Library/Logs/Ghost User", isDirectory: true)
            try FileManager.default.createDirectory(at: logs, withIntermediateDirectories: true)
            let log = logs.appendingPathComponent("server.log")
            if !FileManager.default.fileExists(atPath: log.path) {
                FileManager.default.createFile(atPath: log.path, contents: nil)
            }
            let handle = try FileHandle(forWritingTo: log)
            try handle.seekToEnd()
            logHandle = handle
            process.standardOutput = handle
            process.standardError = handle
            process.terminationHandler = { [weak self] child in
                DispatchQueue.main.async {
                    guard let self = self, self.server === child else { return }
                    self.server = nil
                    try? self.logHandle?.close()
                    self.logHandle = nil
                    if self.terminating {
                        NSApp.terminate(nil)
                    } else if !self.connecting {
                        self.failed("서버가 종료되었습니다. 로그를 확인하세요.")
                    }
                }
            }
            try process.run()
            server = process
            waitForServer(remaining: 35)
        } catch {
            failed("서버를 시작하지 못했습니다. 앱의 서버 로그를 확인하세요.")
        }
    }

    private func availablePort() -> Int? {
        for candidate in 8765...8775 {
            let descriptor = socket(AF_INET, SOCK_STREAM, 0)
            guard descriptor >= 0 else { return nil }
            var address = sockaddr_in()
            address.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
            address.sin_family = sa_family_t(AF_INET)
            address.sin_port = in_port_t(candidate).bigEndian
            address.sin_addr = in_addr(s_addr: inet_addr("127.0.0.1"))
            let result = withUnsafePointer(to: &address) { pointer in
                pointer.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                    Darwin.bind(descriptor, $0, socklen_t(MemoryLayout<sockaddr_in>.size))
                }
            }
            close(descriptor)
            if result == 0 { return candidate }
        }
        return nil
    }

    private func waitForServer(remaining: Int) {
        guard remaining > 0, server?.isRunning == true else {
            failed("서버 연결에 실패했습니다. ~/Library/Logs/Ghost User/server.log를 확인하세요.")
            return
        }
        probe { [weak self] result in
            guard let self = self else { return }
            if self.isCompatibleServer(result) {
                self.ready(result)
            } else {
                DispatchQueue.main.asyncAfter(deadline: .now() + 1) {
                    self.waitForServer(remaining: remaining - 1)
                }
            }
        }
    }

    private func ready(_ result: [String: Any]?) {
        connecting = false
        retryButton.isEnabled = true
        browserButton.isEnabled = true
        let adbAvailable = result?["adb_available"] as? Bool == true
        let statusText = adbAvailable
            ? "서버 연결 완료 · ADB 사용 가능 · \(port)"
            : "서버 연결 완료 · ADB 미설치 (Android Studio SDK Platform-Tools 필요)"
        setIndicator(
            color: adbAvailable ? .systemGreen : .systemOrange,
            text: statusText,
            menuText: "실행 중 · 포트 \(port)"
        )
        if openExternalOnReady {
            openExternalBrowser()
        } else {
            loadDashboard()
        }
    }

    private func loadDashboard(reload: Bool = false) {
        let loadID = UUID()
        dashboardLoadID = loadID
        splashView.isHidden = false
        webView.isHidden = false
        retryButton.isEnabled = false
        setIndicator(color: .systemOrange, text: "대시보드 화면을 불러오는 중입니다.", menuText: "실행 중 · 포트 \(port)", spinning: true)
        if reload {
            webView.reload()
        } else {
            webView.load(URLRequest(url: dashboard))
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 15) { [weak self] in
            guard let self = self, self.dashboardLoadID == loadID else { return }
            self.dashboardLoadID = nil
            self.webView.isHidden = true
            self.retryButton.isEnabled = true
            self.setIndicator(color: .systemOrange, text: "화면 초기화가 지연됩니다. 다시 연결하거나 외부 브라우저로 열어 주세요.", menuText: "대시보드 화면 초기화 지연")
        }
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.name == "dashboardReady", message.frameInfo.isMainFrame,
              message.frameInfo.request.url?.host == dashboard.host,
              dashboardLoadID != nil else { return }
        dashboardLoadID = nil
        retryButton.isEnabled = true
        spinner.stopAnimation(nil)
        splashView.isHidden = true
    }

    private func failed(_ message: String) {
        dashboardLoadID = nil
        connecting = false
        retryButton.isEnabled = true
        browserButton.isEnabled = false
        webView.isHidden = true
        splashView.isHidden = false
        setIndicator(color: .systemRed, text: message, menuText: "서버 연결 실패")
    }

    @objc private func showDashboardWindow() {
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    @objc private func reloadDashboard() {
        if !webView.isHidden {
            loadDashboard(reload: true)
        } else {
            connect()
        }
    }

    @objc private func openExternalBrowser() {
        NSWorkspace.shared.open(dashboard)
    }

    func webView(
        _ webView: WKWebView,
        createWebViewWith configuration: WKWebViewConfiguration,
        for navigationAction: WKNavigationAction,
        windowFeatures: WKWindowFeatures
    ) -> WKWebView? {
        if let url = navigationAction.request.url {
            NSWorkspace.shared.open(url)
        }
        return nil
    }

    func webView(
        _ webView: WKWebView,
        decidePolicyFor navigationAction: WKNavigationAction,
        decisionHandler: @escaping (WKNavigationActionPolicy) -> Void
    ) {
        if let url = navigationAction.request.url {
            let path = url.path
            let query = url.query ?? ""
            // WKWebView cannot complete attachment downloads (ZIP, HTML report,
            // screenshot). Hand them to the default browser instead.
            if path == "/api/export" || path == "/api/report/html" || query.contains("download=1") {
                NSWorkspace.shared.open(url)
                decisionHandler(.cancel)
                return
            }
            if url.host != "127.0.0.1" && url.host != "localhost" {
                NSWorkspace.shared.open(url)
                decisionHandler(.cancel)
                return
            }
        }
        decisionHandler(.allow)
    }

    func webView(
        _ webView: WKWebView,
        runOpenPanelWith parameters: WKOpenPanelParameters,
        initiatedByFrame frame: WKFrameInfo,
        completionHandler: @escaping ([URL]?) -> Void
    ) {
        let panel = NSOpenPanel()
        panel.canChooseFiles = true
        panel.canChooseDirectories = false
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.beginSheetModal(for: window) { response in
            completionHandler(response == .OK ? panel.urls : nil)
        }
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows: Bool) -> Bool {
        showDashboardWindow()
        return true
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { false }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        guard let server = server, server.isRunning else { return .terminateNow }
        if terminating { return .terminateCancel }
        if !systemTermination {
            let alert = NSAlert()
            alert.messageText = "Ghost User를 종료할까요?"
            alert.informativeText = "이 앱이 시작한 서버와 진행 중인 탐색이 중지됩니다."
            alert.addButton(withTitle: "종료")
            alert.addButton(withTitle: "취소")
            guard alert.runModal() == .alertFirstButtonReturn else { return .terminateCancel }
        }
        terminating = true
        webView.isHidden = true
        splashView.isHidden = false
        setIndicator(color: .systemOrange, text: "탐색 환경을 복원하고 서버를 종료하는 중입니다.", menuText: "종료 중…")
        server.terminate()
        return .terminateCancel
    }
}

let app = NSApplication.shared
let launcher = Launcher()
app.delegate = launcher
app.setActivationPolicy(.regular)
app.run()
