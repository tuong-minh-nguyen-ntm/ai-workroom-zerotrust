import Cocoa
import ApplicationServices
import Foundation

struct InspectReq: Decodable {
    var app: String?
    var max_elements: Int?
}

struct AXItem: Encodable {
    let role: String
    let label: String
    let nx: Double
    let ny: Double
    let nw: Double
    let nh: Double
}

struct InspectResp: Encodable {
    let ok: Bool
    let app: String
    let pid: Int32
    let screen_w: Double
    let screen_h: Double
    let elements: [AXItem]
    let error: String?
}

func emit(_ resp: InspectResp) -> Never {
    let enc = JSONEncoder()
    if let data = try? enc.encode(resp), let s = String(data: data, encoding: .utf8) {
        print(s)
    }
    exit(resp.ok ? 0 : 1)
}

func axString(_ el: AXUIElement, _ attr: String) -> String {
    var v: AnyObject?
    if AXUIElementCopyAttributeValue(el, attr as CFString, &v) == .success {
        if let s = v as? String { return s.trimmingCharacters(in: .whitespacesAndNewlines) }
    }
    return ""
}

func axFrame(_ el: AXUIElement) -> CGRect? {
    var posVal: AnyObject?
    var sizeVal: AnyObject?
    guard AXUIElementCopyAttributeValue(el, kAXPositionAttribute as CFString, &posVal) == .success,
          AXUIElementCopyAttributeValue(el, kAXSizeAttribute as CFString, &sizeVal) == .success,
          let pv = posVal, let sv = sizeVal else { return nil }
    var pt = CGPoint.zero
    var sz = CGSize.zero
    guard AXValueGetValue(pv as! AXValue, .cgPoint, &pt),
          AXValueGetValue(sv as! AXValue, .cgSize, &sz) else { return nil }
    if sz.width < 4 || sz.height < 4 { return nil }
    return CGRect(origin: pt, size: sz)
}

let args = CommandLine.arguments
var req = InspectReq(app: nil, max_elements: 55)
if args.count >= 2, let data = args[1].data(using: .utf8), let parsed = try? JSONDecoder().decode(InspectReq.self, from: data) {
    req = parsed
}

let mainId = CGMainDisplayID()
let screenW = max(1.0, Double(CGDisplayPixelsWide(mainId)))
let screenH = max(1.0, Double(CGDisplayPixelsHigh(mainId)))

let targetApp: NSRunningApplication?
if let appName = req.app, !appName.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
    let low = appName.lowercased()
    targetApp = NSWorkspace.shared.runningApplications.first {
        ($0.localizedName ?? "").lowercased() == low || ($0.localizedName ?? "").lowercased().contains(low)
    }
} else {
    targetApp = NSWorkspace.shared.frontmostApplication
}

guard let app = targetApp else {
    emit(InspectResp(ok: false, app: req.app ?? "", pid: 0, screen_w: screenW, screen_h: screenH, elements: [], error: "Target application is not running."))
}

let appEl = AXUIElementCreateApplication(app.processIdentifier)
AXUIElementSetAttributeValue(appEl, "AXEnhancedUserInterface" as CFString, kCFBooleanTrue)
AXUIElementSetAttributeValue(appEl, "AXManualAccessibility" as CFString, kCFBooleanTrue)

let interactiveRoles: Set<String> = [
    "AXButton", "AXLink", "AXTextField", "AXTextArea", "AXPopUpButton",
    "AXMenuItem", "AXCheckBox", "AXRadioButton", "AXTab", "AXComboBox", "AXSearchField"
]

var collected: [AXItem] = []
let maxElements = max(10, min(req.max_elements ?? 55, 120))
var visited = 0
let maxNodes = 1600

func walk(_ el: AXUIElement, depth: Int) {
    if visited >= maxNodes || collected.count >= maxElements || depth > 14 { return }
    visited += 1

    let role = axString(el, kAXRoleAttribute)
    if interactiveRoles.contains(role), let frame = axFrame(el) {
        let title = axString(el, kAXTitleAttribute)
        let desc = axString(el, kAXDescriptionAttribute)
        let val = axString(el, kAXValueAttribute)
        let label = !title.isEmpty ? title : (!desc.isEmpty ? desc : String(val.prefix(60)))
        if !label.isEmpty || role == "AXTextField" || role == "AXTextArea" || role == "AXSearchField" {
            let cx = max(0.0, min(1.0, Double(frame.midX) / screenW))
            let cy = max(0.0, min(1.0, Double(frame.midY) / screenH))
            let nw = max(0.0, min(1.0, Double(frame.width) / screenW))
            let nh = max(0.0, min(1.0, Double(frame.height) / screenH))
            if cx > 0.0 && cx < 1.0 && cy > 0.0 && cy < 1.0 {
                collected.append(AXItem(
                    role: role,
                    label: String((label.isEmpty ? role : label).prefix(80)),
                    nx: (cx * 1000).rounded() / 1000,
                    ny: (cy * 1000).rounded() / 1000,
                    nw: (nw * 1000).rounded() / 1000,
                    nh: (nh * 1000).rounded() / 1000
                ))
            }
        }
    }

    var childrenObj: AnyObject?
    if AXUIElementCopyAttributeValue(el, kAXChildrenAttribute as CFString, &childrenObj) == .success,
       let children = childrenObj as? [AXUIElement] {
        for ch in children {
            if visited >= maxNodes || collected.count >= maxElements { break }
            walk(ch, depth: depth + 1)
        }
    }
}

var winObj: AnyObject?
if AXUIElementCopyAttributeValue(appEl, kAXFocusedWindowAttribute as CFString, &winObj) == .success, let w = winObj {
    walk(w as! AXUIElement, depth: 0)
} else {
    walk(appEl, depth: 0)
}

emit(InspectResp(
    ok: true,
    app: app.localizedName ?? "Unknown",
    pid: app.processIdentifier,
    screen_w: screenW,
    screen_h: screenH,
    elements: collected,
    error: nil
))
