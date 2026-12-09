import Cocoa
import ApplicationServices

struct AutomateSpec: Decodable {
    var section: String?
    var new_conversation: Bool?
    var model: String?
    var prompt: String?
    var send: Bool?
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

func axCenter(_ el: AXUIElement) -> CGPoint? {
    guard let posVal = axAttr(el, kAXPositionAttribute),
          let sizeVal = axAttr(el, kAXSizeAttribute) else { return nil }
    var pt = CGPoint.zero
    var sz = CGSize.zero
    AXValueGetValue(posVal as! AXValue, .cgPoint, &pt)
    AXValueGetValue(sizeVal as! AXValue, .cgSize, &sz)
    if sz.width <= 1 || sz.height <= 1 { return nil }
    return CGPoint(x: pt.x + sz.width * 0.5, y: pt.y + sz.height * 0.5)
}

func clickPoint(_ pt: CGPoint) {
    let move = CGEvent(mouseEventSource: nil, mouseType: .mouseMoved, mouseCursorPosition: pt, mouseButton: .left)
    let down = CGEvent(mouseEventSource: nil, mouseType: .leftMouseDown, mouseCursorPosition: pt, mouseButton: .left)
    let up = CGEvent(mouseEventSource: nil, mouseType: .leftMouseUp, mouseCursorPosition: pt, mouseButton: .left)
    move?.post(tap: .cghidEventTap)
    usleep(12_000)
    down?.post(tap: .cghidEventTap)
    usleep(18_000)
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
    usleep(16_000)
    up?.post(tap: .cghidEventTap)
    usleep(16_000)
}

func collectElements(from root: AXUIElement, maxDepth: Int = 46) -> [(el: AXUIElement, role: String, label: String)] {
    var result: [(AXUIElement, String, String)] = []
    var visited = 0
    func walk(_ el: AXUIElement, _ depth: Int) {
        visited += 1
        if depth > maxDepth || visited > 7000 { return }
        let role = (axAttr(el, kAXRoleAttribute) as? String) ?? ""
        let title = (axAttr(el, kAXTitleAttribute) as? String) ?? ""
        let desc = (axAttr(el, kAXDescriptionAttribute) as? String) ?? ""
        let val = (axAttr(el, kAXValueAttribute) as? String) ?? ""
        let label = [title, desc, String(val.prefix(80))].filter { !$0.isEmpty }.joined(separator: " | ")
        if !role.isEmpty {
            result.append((el, role, label))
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

let inputData = FileHandle.standardInput.readDataToEndOfFile()
guard let spec = try? JSONDecoder().decode(AutomateSpec.self, from: inputData) else {
    print("{\"ok\":false,\"error\":\"Invalid JSON input\"}")
    exit(1)
}

var logs: [String] = []

// 1. Launch & bring Antigravity.app to front
let openProc = Process()
openProc.executableURL = URL(fileURLWithPath: "/usr/bin/open")
openProc.arguments = ["-a", "Antigravity"]
try? openProc.run()
openProc.waitUntilExit()
usleep(450_000)

guard let app = NSWorkspace.shared.runningApplications.first(where: { ($0.localizedName ?? "").localizedCaseInsensitiveContains("Antigravity") }) else {
    print("{\"ok\":false,\"error\":\"Antigravity.app is not running\"}")
    exit(1)
}
app.activate(options: [.activateAllWindows])
usleep(300_000)

let axApp = AXUIElementCreateApplication(app.processIdentifier)
AXUIElementSetAttributeValue(axApp, "AXEnhancedUserInterface" as CFString, kCFBooleanTrue)
AXUIElementSetAttributeValue(axApp, "AXManualAccessibility" as CFString, kCFBooleanTrue)
usleep(250_000)
logs.append("✔ Opened & focused Antigravity Desktop on MacBook Pro")

var nodes = collectElements(from: axApp)

// Ensure Sidebar is visible if we need to navigate to a section or new conversation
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

// 2. Navigate to target conversation / project section (e.g. "AI Local") or "New Conversation"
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

// 3. Select Model (e.g., "gemini 4 carbon")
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
                // Close menu cleanly with Escape if model name wasn't found in list
                sendKey(53)
                logs.append("⚠ Opened model selector, could not find exact option '\(wantModel)' (kept current model)")
            }
            nodes = collectElements(from: axApp)
        }
    }
}

// 4. Paste Prompt into Chat Composer ("Message input") & Send
let promptText = (spec.prompt ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
if !promptText.isEmpty {
    if let chatInput = nodes.first(where: { $0.role == "AXTextArea" && fold($0.label).contains("message input") })
        ?? nodes.first(where: { $0.role == "AXTextArea" }) {
        let pb = NSPasteboard.general
        pb.clearContents()
        pb.setString(promptText, forType: .string)

        AXUIElementSetAttributeValue(chatInput.el, kAXFocusedAttribute as CFString, kCFBooleanTrue)
        if let c = axCenter(chatInput.el) {
            clickPoint(c)
        }
        usleep(180_000)
        // Cmd+A then Cmd+V so the prompt pastes cleanly without duplicating stale drafts
        sendKey(0, flags: .maskCommand)
        usleep(60_000)
        sendKey(9, flags: .maskCommand)
        usleep(260_000)

        if spec.send ?? true {
            sendKey(36) // Return to send!
            usleep(180_000)
            logs.append("✔ Pasted prompt into Antigravity chat box & sent (\(promptText.count) chars)")
        } else {
            logs.append("✔ Pasted prompt into Antigravity chat box (ready to review before sending)")
        }
    } else {
        logs.append("⚠ Could not locate Antigravity 'Message input' chat box")
    }
}

let outObj: [String: Any] = ["ok": true, "logs": logs]
if let outData = try? JSONSerialization.data(withJSONObject: outObj),
   let outStr = String(data: outData, encoding: .utf8) {
    print(outStr)
} else {
    print("{\"ok\":true}")
}
