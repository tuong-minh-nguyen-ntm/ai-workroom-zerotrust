import Foundation
import Security

let query: [String: Any] = [
    kSecClass as String: kSecClassGenericPassword,
    kSecAttrService as String: "AgenticOS.GoogleAIStudio",
    kSecAttrAccount as String: "workroom",
    kSecReturnData as String: true,
    kSecMatchLimit as String: kSecMatchLimitOne
]
var result: CFTypeRef?
let status = SecItemCopyMatching(query as CFDictionary, &result)
guard status == errSecSuccess, let data = result as? Data else {
    fputs("Gemini API key unavailable in macOS Keychain.\n", stderr)
    exit(1)
}
FileHandle.standardOutput.write(data)
