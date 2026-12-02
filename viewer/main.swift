// Hyper-Übersicht: zeigt eine HTML-Datei in einem großen, randlosen Fenster.
//
// Aufruf: hyper-uebersicht <datei.html> [gruppe]
//   gruppe = Starttaste (o, u, b, d …), deren Karte hervorgehoben wird.
// Schließen: Esc, Leertaste, Q oder Klick neben das Fenster.
//
// Bauen: viewer/build.sh (nur Bordmittel: swiftc aus den Command Line Tools).

import Cocoa
import WebKit

let args = CommandLine.arguments
guard args.count >= 2 else {
    FileHandle.standardError.write("Aufruf: hyper-uebersicht <datei.html> [gruppe]\n".data(using: .utf8)!)
    exit(1)
}
let fileURL = URL(fileURLWithPath: args[1])
let group = args.count >= 3 ? args[2].filter { $0.isLetter || $0 == "_" } : ""

/// Randlose Fenster dürfen sonst keine Tastatureingaben annehmen.
final class OverlayWindow: NSWindow {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }
}

final class Delegate: NSObject, NSApplicationDelegate, WKNavigationDelegate, NSWindowDelegate {
    var window: OverlayWindow!

    func applicationDidFinishLaunching(_ notification: Notification) {
        let screen = (NSScreen.main ?? NSScreen.screens[0]).visibleFrame
        let w = min(screen.width * 0.9, 1600), h = min(screen.height * 0.88, 1050)
        let rect = NSRect(x: screen.midX - w / 2, y: screen.midY - h / 2, width: w, height: h)

        window = OverlayWindow(contentRect: rect, styleMask: [.borderless], backing: .buffered, defer: false)
        window.isOpaque = false
        window.backgroundColor = .clear
        window.hasShadow = true
        window.level = .floating
        window.delegate = self
        window.isReleasedWhenClosed = false

        // macOS-typischer, leicht durchscheinender Hintergrund
        let blur = NSVisualEffectView(frame: NSRect(origin: .zero, size: rect.size))
        blur.material = .hudWindow
        blur.blendingMode = .behindWindow
        blur.state = .active
        blur.wantsLayer = true
        blur.layer?.cornerRadius = 18
        blur.layer?.masksToBounds = true
        blur.autoresizingMask = [.width, .height]

        let web = WKWebView(frame: blur.bounds, configuration: WKWebViewConfiguration())
        web.setValue(false, forKey: "drawsBackground") // transparent, damit der Hintergrund durchscheint
        web.autoresizingMask = [.width, .height]
        web.navigationDelegate = self
        blur.addSubview(web)
        window.contentView = blur

        web.loadFileURL(fileURL, allowingReadAccessTo: fileURL.deletingLastPathComponent())

        // Esc, Leertaste oder Q schließen
        NSEvent.addLocalMonitorForEvents(matching: .keyDown) { event in
            if [53, 49, 12].contains(event.keyCode) { NSApp.terminate(nil); return nil }
            return event
        }

        window.alphaValue = 0
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        NSAnimationContext.runAnimationGroup { ctx in
            ctx.duration = 0.12
            window.animator().alphaValue = 1
        }
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        if !group.isEmpty { webView.evaluateJavaScript("highlight('\(group)')") }
    }

    // Klick neben das Fenster (anderes Programm wird aktiv): schließen
    func windowDidResignKey(_ notification: Notification) { NSApp.terminate(nil) }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}

let app = NSApplication.shared
app.setActivationPolicy(.accessory) // kein Dock-Symbol, kein Menü
let delegate = Delegate()
app.delegate = delegate
app.run()
