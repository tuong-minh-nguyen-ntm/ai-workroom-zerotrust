import Cocoa
import ApplicationServices

struct BatchStep: Decodable {
    var op: String // "click_id" | "click_xy" | "paste" | "key" | "wait_ms"
    var id: Int?
    var x: Double?
    var y: Double?
    var text: String?
    var key_code: Int?
    var cmd: Bool?
    var ms: Int?
}

struct AutomateSpec: Decodable {
    var mode: String? // "automate" | "read_text" | "list_windows" | "index_elements" | "batch_actions" | "compose_paste"
    var section: String?
    var new_conversation: Bool?
    var model: String?
    var prompt: String?
    var send: Bool?
    var read_only: Bool?
    var target_app: String?
    var steps: [BatchStep]?
}

func fold(_ s: String) -> String {
    return s.folding(options: [.diacriticInsensitive, .caseInsensitive], locale: .current)
        .replacingOccurrences(of: "đ", with: "d")
        .trimmingCharacters(in: .whitespacesAndNewlines)
}

func axAttr(_ el: AXUIElement, _ key: String) -> AnyObject? {
    var val: AnyObject?
    return AXUIElementCopyAttributeValue(el, key as CFString, &val) == .success ? val : nil
}

func axRect(_ el: AXUIElement) -> CGRect? {
    guard let posVal = axAttr(el, kAXPositionAttribute),
          let sizeVal = axAttr(el, kAXSizeAttribute) else { return nil }
    var pt = CGPoint.zero
    var sz = CGSize.zero
    AXValueGetValue(posVal as! AXValue, .cgPoint, &pt)
    AXValueGetValue(sizeVal as! AXValue, .cgSize, &sz)
    if sz.width <= 1 || sz.height <= 1 { return nil }
    return CGRect(origin: pt, size: sz)
}

func axCenter(_ el: AXUIElement) -> CGPoint? {
    guard let r = axRect(el) else { return nil }
    return CGPoint(x: r.midX, y: r.midY)
}

func clickPoint(_ pt: CGPoint) {
    let move = CGEvent(mouseEventSource: nil, mouseType: .mouseMoved, mouseCursorPosition: pt, mouseButton: .left)
    let down = CGEvent(mouseEventSource: nil, mouseType: .leftMouseDown, mouseCursorPosition: pt, mouseButton: .left)
    let up = CGEvent(mouseEventSource: nil, mouseType: .leftMouseUp, mouseCursorPosition: pt, mouseButton: .left)
    move?.post(tap: .cghidEventTap)
    usleep(14_000)
    down?.post(tap: .cghidEventTap)
    usleep(20_000)
    up?.post(tap: .cghidEventTap)
}

func pressElement(_ el: AXUIElement) -> Bool {
    if AXUIElementPerformAction(el, kAXPressAction as CFString) == .success {
        return true
    }
    if let c = axCenter(el) {
        clickPoint(c)
        return true
    }
    return false
}

func sendKey(_ keyCode: CGKeyCode, flags: CGEventFlags = []) {
    let down = CGEvent(keyboardEventSource: nil, virtualKey: keyCode, keyDown: true)
    let up = CGEvent(keyboardEventSource: nil, virtualKey: keyCode, keyDown: false)
    down?.flags = flags
    up?.flags = []
    down?.post(tap: .cghidEventTap)
    usleep(18_000)
    up?.post(tap: .cghidEventTap)
    usleep(18_000)
}

func printJSON(_ obj: [String: Any]) {
    if let data = try? JSONSerialization.data(withJSONObject: obj),
       let s = String(data: data, encoding: .utf8) {
        print(s)
    } else {
        print("{\"ok\":true}")
    }
}

struct AXNodeInfo {
    let id: Int
    let el: AXUIElement
    let role: String
    let label: String
    let rawText: String
    let rect: CGRect?
}

func collectElements(from root: AXUIElement, maxDepth: Int = 54, maxVisited: Int = 14000) -> [AXNodeInfo] {
    var result: [AXNodeInfo] = []
    var visited = 0
    var nextId = 1
    func walk(_ el: AXUIElement, _ depth: Int) {
        visited += 1
        if depth > maxDepth || visited > maxVisited { return }
        let role = (axAttr(el, kAXRoleAttribute) as? String) ?? ""
        let title = (axAttr(el, kAXTitleAttribute) as? String) ?? ""
        let desc = (axAttr(el, kAXDescriptionAttribute) as? String) ?? ""
        let placeholder = (axAttr(el, kAXPlaceholderValueAttribute) as? String) ?? ""
        let roleDesc = (axAttr(el, kAXRoleDescriptionAttribute) as? String) ?? ""
        let val = (axAttr(el, kAXValueAttribute) as? String) ?? ""
        let label = [title, desc, placeholder, roleDesc, String(val.prefix(80))]
            .filter { !$0.isEmpty }
            .joined(separator: " | ")
        let rawText = !val.isEmpty ? val : (!title.isEmpty ? title : desc)
        let r = axRect(el)
        if !role.isEmpty {
            result.append(AXNodeInfo(id: nextId, el: el, role: role, label: label, rawText: rawText, rect: r))
            nextId += 1
        }
        if let kids = axAttr(el, kAXChildrenAttribute) as? [AXUIElement] {
            for k in kids { walk(k, depth + 1) }
        }
    }
    if let wins = axAttr(root, kAXWindowsAttribute) as? [AXUIElement] {
        for w in wins { walk(w, 0) }
    }
    return result
}

func extractVisibleScreenText(from nodes: [AXNodeInfo], maxChars: Int = 12000) -> String {
    let textRoles: Set<String> = ["AXStaticText", "AXTextArea", "AXHeading", "AXLink", "AXCell", "AXTextField"]
    var lines: [String] = []
    var lastLine = ""
    for n in nodes {
        guard textRoles.contains(n.role) else { continue }
        let cleaned = n.rawText.trimmingCharacters(in: .whitespacesAndNewlines)
        if cleaned.count < 2 || cleaned == lastLine { continue }
        lines.append(cleaned)
        lastLine = cleaned
    }
    let joined = lines.joined(separator: "\n")
    if joined.count > maxChars {
        return String(joined.suffix(maxChars))
    }
    return joined
}

func listOpenWindows() -> [[String: Any]] {
    var out: [[String: Any]] = []
    let apps = NSWorkspace.shared.runningApplications.filter { $0.activationPolicy == .regular }
    for app in apps {
        let name = app.localizedName ?? ""
        if name.isEmpty { continue }
        let axApp = AXUIElementCreateApplication(app.processIdentifier)
        let wins = (axAttr(axApp, kAXWindowsAttribute) as? [AXUIElement]) ?? []
        var titles: [String] = []
        for w in wins {
            if let t = axAttr(w, kAXTitleAttribute) as? String, !t.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                titles.append(t)
            }
        }
        if !wins.isEmpty || app.isActive {
            out.append([
                "app": name,
                "pid": app.processIdentifier,
                "active": app.isActive,
                "window_count": wins.count,
                "titles": Array(titles.prefix(4)),
            ])
        }
    }
    return out
}

func findComposerNode(in items: [AXNodeInfo], windowRect: CGRect?) -> AXNodeInfo? {
    let inputRoles: Set<String> = ["AXTextArea", "AXTextField", "AXComboBox"]
    let keywords = [
        "message input", "ask anything", "type a message", "nhap tin nhan", "soan tin",
        "write a message", "message", "chat", "prompt", "reply", "follow-up", "body", "noi dung", "compose",
    ]
    for kw in keywords {
        if let hit = items.first(where: {
            (inputRoles.contains($0.role) || $0.label.lowercased().contains("text entry") || $0.label.lowercased().contains("editable"))
            && fold($0.label).contains(kw)
        }) {
            return hit
        }
    }
    let candidates = items.filter { inputRoles.contains($0.role) && ($0.rect?.width ?? 0) >= 100 }
    if let wr = windowRect {
        let lowerHalf = candidates.filter { ($0.rect?.midY ?? 0) >= wr.origin.y + wr.size.height * 0.45 }
        if let lowest = lowerHalf.max(by: { ($0.rect?.midY ?? 0) < ($1.rect?.midY ?? 0) }) {
            return lowest
        }
    }
    return candidates.max(by: { ($0.rect?.midY ?? 0) < ($1.rect?.midY ?? 0) })
}

func resolveApp(_ requestedApp: String, activateIfNamed: Bool) -> NSRunningApplication? {
    let clean = requestedApp.trimmingCharacters(in: .whitespacesAndNewlines)
    if clean.isEmpty {
        return NSWorkspace.shared.frontmostApplication
    }
    var found = NSWorkspace.shared.runningApplications.first(where: {
        ($0.localizedName ?? "").localizedCaseInsensitiveContains(clean)
    })
    if found == nil || activateIfNamed {
        let openProc = Process()
        openProc.executableURL = URL(fileURLWithPath: "/usr/bin/open")
        openProc.arguments = ["-a", clean]
        try? openProc.run()
        openProc.waitUntilExit()
        usleep(420_000)
        found = NSWorkspace.shared.runningApplications.first(where: {
            ($0.localizedName ?? "").localizedCaseInsensitiveContains(clean)
        })
        if activateIfNamed {
            found?.activate(options: [.activateAllWindows])
            usleep(280_000)
        }
    }
    return found
}

let inputData = FileHandle.standardInput.readDataToEndOfFile()
guard let spec = try? JSONDecoder().decode(AutomateSpec.self, from: inputData) else {
    printJSON(["ok": false, "error": "Invalid JSON input"])
    exit(1)
}

let mode = (spec.mode ?? ((spec.read_only ?? false) ? "read_text" : "automate")).lowercased()

// Mode A: List all currently open windows on macOS
if mode == "list_windows" {
    printJSON(["ok": true, "windows": listOpenWindows()])
    exit(0)
}

// Mode B: Read text from ALL open windows or a specific/frontmost window
if mode == "read_text" {
    let reqApp = (spec.target_app ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
    if reqApp.lowercased() == "all" {
        var chunks: [[String: Any]] = []
        let regularApps = NSWorkspace.shared.runningApplications.filter { $0.activationPolicy == .regular }
        for app in regularApps {
            let axA = AXUIElementCreateApplication(app.processIdentifier)
            let wins = (axAttr(axA, kAXWindowsAttribute) as? [AXUIElement]) ?? []
            if wins.isEmpty { continue }
            AXUIElementSetAttributeValue(axA, "AXEnhancedUserInterface" as CFString, kCFBooleanTrue)
            let ns = collectElements(from: axA, maxDepth: 36, maxVisited: 4500)
            let txt = extractVisibleScreenText(from: ns, maxChars: 2400)
            if !txt.isEmpty {
                chunks.append(["app": app.localizedName ?? "App", "active": app.isActive, "text": txt])
            }
        }
        printJSON(["ok": true, "app": "ALL_OPEN_WINDOWS", "windows_read": chunks.count, "windows": chunks])
        exit(0)
    }

    guard let app = resolveApp(reqApp, activateIfNamed: !reqApp.isEmpty) else {
        printJSON(["ok": false, "error": "Application '\(reqApp.isEmpty ? "frontmost" : reqApp)' is not running"])
        exit(1)
    }
    let axApp = AXUIElementCreateApplication(app.processIdentifier)
    AXUIElementSetAttributeValue(axApp, "AXEnhancedUserInterface" as CFString, kCFBooleanTrue)
    AXUIElementSetAttributeValue(axApp, "AXManualAccessibility" as CFString, kCFBooleanTrue)
    usleep(240_000)
    var nodes = collectElements(from: axApp)
    if nodes.count < 15 {
        usleep(320_000)
        nodes = collectElements(from: axApp)
    }
    let screenText = extractVisibleScreenText(from: nodes)
    printJSON([
        "ok": true,
        "app": app.localizedName ?? reqApp,
        "node_count": nodes.count,
        "screen_text": screenText,
    ])
    exit(0)
}

// Mode C: AX-First Interactive Element Indexer ([#ID] + coordinates, <50ms, no screenshot needed)
if mode == "index_elements" {
    let reqApp = (spec.target_app ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
    guard let app = resolveApp(reqApp, activateIfNamed: !reqApp.isEmpty) else {
        printJSON(["ok": false, "error": "Application not found"])
        exit(1)
    }
    let axApp = AXUIElementCreateApplication(app.processIdentifier)
    AXUIElementSetAttributeValue(axApp, "AXEnhancedUserInterface" as CFString, kCFBooleanTrue)
    AXUIElementSetAttributeValue(axApp, "AXManualAccessibility" as CFString, kCFBooleanTrue)
    usleep(200_000)
    let nodes = collectElements(from: axApp)
    let interactiveRoles: Set<String> = [
        "AXButton", "AXTextArea", "AXTextField", "AXComboBox", "AXLink",
        "AXMenuItem", "AXPopUpButton", "AXCheckBox", "AXRadioButton", "AXTabButton",
    ]
    var indexed: [[String: Any]] = []
    for n in nodes where interactiveRoles.contains(n.role) {
        guard let r = n.rect else { continue }
        indexed.append([
            "id": n.id,
            "role": n.role,
            "label": String(n.label.prefix(90)),
            "x": Int(r.midX),
            "y": Int(r.midY),
            "w": Int(r.width),
            "h": Int(r.height),
        ])
        if indexed.count >= 160 { break }
    }
    printJSON(["ok": true, "app": app.localizedName ?? reqApp, "elements": indexed])
    exit(0)
}

// Mode D: Action Batching (executes multiple UI steps in a single fast pass without frame-by-frame screenshots)
if mode == "batch_actions" {
    let reqApp = (spec.target_app ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
    guard let app = resolveApp(reqApp, activateIfNamed: !reqApp.isEmpty) else {
        printJSON(["ok": false, "error": "Application not found for batch_actions"])
        exit(1)
    }
    let axApp = AXUIElementCreateApplication(app.processIdentifier)
    AXUIElementSetAttributeValue(axApp, "AXEnhancedUserInterface" as CFString, kCFBooleanTrue)
    AXUIElementSetAttributeValue(axApp, "AXManualAccessibility" as CFString, kCFBooleanTrue)
    usleep(180_000)
    let nodes = collectElements(from: axApp)
    let byId = Dictionary(uniqueKeysWithValues: nodes.map { ($0.id, $0) })
    var logs: [String] = ["✔ Batch target: \(app.localizedName ?? reqApp)"]

    for step in (spec.steps ?? []) {
        let op = step.op.lowercased()
        if op == "click_id", let tid = step.id, let node = byId[tid] {
            _ = pressElement(node.el)
            usleep(120_000)
            logs.append("✔ Clicked #\(tid) (\(node.role))")
        } else if op == "click_xy", let x = step.x, let y = step.y {
            clickPoint(CGPoint(x: x, y: y))
            usleep(120_000)
            logs.append("✔ Clicked (\(Int(x)), \(Int(y)))")
        } else if op == "paste", let txt = step.text {
            let pb = NSPasteboard.general
            pb.clearContents()
            pb.setString(txt, forType: .string)
            sendKey(9, flags: .maskCommand)
            usleep(160_000)
            logs.append("✔ Pasted \(txt.count) chars")
        } else if op == "key", let kc = step.key_code {
            let fl: CGEventFlags = (step.cmd ?? false) ? .maskCommand : []
            sendKey(CGKeyCode(kc), flags: fl)
            usleep(100_000)
            logs.append("✔ Key \(kc)")
        } else if op == "wait_ms", let ms = step.ms {
            usleep(useconds_t(min(max(ms, 20), 3000) * 1000))
        }
    }
    printJSON(["ok": true, "app": app.localizedName ?? reqApp, "logs": logs])
    exit(0)
}

// Mode E: Universal Compose & Paste across ANY app (visible or opened from background)
if mode == "compose_paste" {
    let reqApp = (spec.target_app ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
    let textToPaste = (spec.prompt ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
    if textToPaste.isEmpty {
        printJSON(["ok": false, "error": "Empty message text"])
        exit(1)
    }
    guard let app = resolveApp(reqApp, activateIfNamed: !reqApp.isEmpty) else {
        printJSON(["ok": false, "error": "Could not open/find target app '\(reqApp)'"])
        exit(1)
    }
    let appName = app.localizedName ?? reqApp
    let axApp = AXUIElementCreateApplication(app.processIdentifier)
    AXUIElementSetAttributeValue(axApp, "AXEnhancedUserInterface" as CFString, kCFBooleanTrue)
    AXUIElementSetAttributeValue(axApp, "AXManualAccessibility" as CFString, kCFBooleanTrue)
    usleep(260_000)

    var nodes = collectElements(from: axApp)
    let winRect: CGRect? = (axAttr(axApp, kAXWindowsAttribute) as? [AXUIElement])?.first.flatMap { axRect($0) }
    var composer = findComposerNode(in: nodes, windowRect: winRect)
    if composer == nil {
        usleep(360_000)
        nodes = collectElements(from: axApp)
        composer = findComposerNode(in: nodes, windowRect: winRect)
    }

    let pb = NSPasteboard.general
    pb.clearContents()
    pb.setString(textToPaste, forType: .string)

    var method = ""
    if let targetInput = composer {
        AXUIElementSetAttributeValue(targetInput.el, kAXFocusedAttribute as CFString, kCFBooleanTrue)
        if let c = axCenter(targetInput.el) { clickPoint(c) }
        method = "AX(\(targetInput.role))"
    } else if let wr = winRect {
        let fallbackPt = CGPoint(x: wr.origin.x + wr.size.width * 0.56, y: wr.origin.y + wr.size.height - 76)
        clickPoint(fallbackPt)
        method = "WindowFallback(\(Int(fallbackPt.x)),\(Int(fallbackPt.y)))"
    }

    usleep(180_000)
    sendKey(9, flags: .maskCommand) // Cmd+V
    usleep(220_000)
    var sent = false
    if spec.send ?? false {
        sendKey(36) // Return
        usleep(160_000)
        sent = true
    }
    printJSON([
        "ok": true,
        "app": appName,
        "method": method,
        "sent": sent,
        "logs": [
            "✔ Focused \(appName) & pasted drafted message via \(method.isEmpty ? "Clipboard" : method) (\(textToPaste.count) chars)" + (sent ? " & sent" : " (draft ready to review)"),
        ],
    ])
    exit(0)
}

// Mode F (Default): Antigravity Desktop GUI Automation (backward compatible)
var logs: [String] = []
guard let app = resolveApp("Antigravity", activateIfNamed: true) else {
    printJSON(["ok": false, "error": "Antigravity.app is not running"])
    exit(1)
}
let axApp = AXUIElementCreateApplication(app.processIdentifier)
AXUIElementSetAttributeValue(axApp, "AXEnhancedUserInterface" as CFString, kCFBooleanTrue)
AXUIElementSetAttributeValue(axApp, "AXManualAccessibility" as CFString, kCFBooleanTrue)
usleep(280_000)
logs.append("✔ Opened & focused Antigravity Desktop on MacBook Pro")

var nodes = collectElements(from: axApp)
if nodes.count < 15 {
    usleep(350_000)
    nodes = collectElements(from: axApp)
}

let wantSection = (spec.section ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
let wantNew = spec.new_conversation ?? false
if !wantSection.isEmpty || wantNew {
    let hasSidebar = nodes.contains { $0.role == "AXGroup" && $0.label.contains("Sidebar") }
    if !hasSidebar {
        if let toggleBtn = nodes.first(where: { $0.role == "AXButton" && $0.label.localizedCaseInsensitiveContains("Toggle Sidebar") }) {
            _ = pressElement(toggleBtn.el)
            usleep(350_000)
            nodes = collectElements(from: axApp)
        }
    }
}

if wantNew && wantSection.isEmpty {
    if let newLink = nodes.first(where: { ($0.role == "AXLink" || $0.role == "AXButton") && fold($0.label).contains("new conversation") }) {
        _ = pressElement(newLink.el)
        usleep(450_000)
        logs.append("✔ Started a New Conversation in Antigravity")
        nodes = collectElements(from: axApp)
    }
} else if !wantSection.isEmpty {
    let needle = fold(wantSection)
    let candidates = nodes.filter { item in
        (item.role == "AXLink" || item.role == "AXButton")
        && fold(item.label).contains(needle)
        && !fold(item.label).contains("conversation:")
    }
    if let target = candidates.first {
        _ = pressElement(target.el)
        usleep(500_000)
        logs.append("✔ Opened Antigravity section: '\(target.label)'")
        nodes = collectElements(from: axApp)
        if wantNew {
            if let newInProj = nodes.first(where: { ($0.role == "AXLink" || $0.role == "AXButton") && fold($0.label).contains("new conversation") }) {
                _ = pressElement(newInProj.el)
                usleep(450_000)
                logs.append("✔ Opened New Conversation inside '\(wantSection)'")
                nodes = collectElements(from: axApp)
            }
        }
    } else {
        logs.append("ℹ Kept current active conversation (no separate sidebar link matched '\(wantSection)')")
    }
}

let wantModel = (spec.model ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
if !wantModel.isEmpty {
    let modelTokens = fold(wantModel).split(separator: " ").map(String.init).filter { $0 != "models" && $0 != "model" }
    if let modelPopup = nodes.first(where: { $0.role == "AXPopUpButton" && fold($0.label).contains("select model") }) {
        let currentFolded = fold(modelPopup.label)
        let alreadyActive = !modelTokens.isEmpty && modelTokens.allSatisfy { currentFolded.contains($0) }
        if alreadyActive {
            logs.append("✔ Model already selected: '\(wantModel)'")
        } else {
            _ = pressElement(modelPopup.el)
            usleep(420_000)
            let menuNodes = collectElements(from: axApp)
            let matchedItem = menuNodes.first { item in
                guard ["AXMenuItem", "AXButton", "AXRadioButton", "AXLink", "AXStaticText"].contains(item.role) else { return false }
                let f = fold(item.label)
                if f.contains("select model") { return false }
                return !modelTokens.isEmpty && modelTokens.allSatisfy { f.contains($0) }
            }
            if let pick = matchedItem {
                _ = pressElement(pick.el)
                usleep(320_000)
                logs.append("✔ Selected Antigravity model: '\(pick.label)'")
            } else {
                sendKey(53)
                logs.append("⚠ Opened model selector, could not find exact option '\(wantModel)' (kept current model)")
            }
            nodes = collectElements(from: axApp)
        }
    }
}

let promptText = (spec.prompt ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
if !promptText.isEmpty {
    let winRect: CGRect? = (axAttr(axApp, kAXWindowsAttribute) as? [AXUIElement])?.first.flatMap { axRect($0) }
    var chatInput = findComposerNode(in: nodes, windowRect: winRect)
    if chatInput == nil {
        usleep(400_000)
        nodes = collectElements(from: axApp)
        chatInput = findComposerNode(in: nodes, windowRect: winRect)
    }

    let pb = NSPasteboard.general
    pb.clearContents()
    pb.setString(promptText, forType: .string)

    var focusedMethod = ""
    if let targetInput = chatInput {
        AXUIElementSetAttributeValue(targetInput.el, kAXFocusedAttribute as CFString, kCFBooleanTrue)
        if let c = axCenter(targetInput.el) { clickPoint(c) }
        focusedMethod = "AX(\(targetInput.role))"
    } else if let wr = winRect {
        let fallbackPt = CGPoint(x: wr.origin.x + wr.size.width * 0.56, y: wr.origin.y + wr.size.height - 76)
        clickPoint(fallbackPt)
        focusedMethod = "WindowFallback(\(Int(fallbackPt.x)),\(Int(fallbackPt.y)))"
    }

    if !focusedMethod.isEmpty {
        usleep(200_000)
        sendKey(0, flags: .maskCommand)
        usleep(70_000)
        sendKey(9, flags: .maskCommand)
        usleep(260_000)

        if spec.send ?? true {
            sendKey(36)
            usleep(180_000)
            logs.append("✔ Pasted prompt into Antigravity chat box via \(focusedMethod) & sent (\(promptText.count) chars)")
        } else {
            logs.append("✔ Pasted prompt into Antigravity chat box via \(focusedMethod) (ready to review)")
        }
    } else {
        logs.append("⚠ Could not locate Antigravity window or chat box")
    }
}

printJSON(["ok": true, "logs": logs])
