import Carbon.HIToolbox
import Foundation

/// Shortcuts that also work while another app is in front, for example during a call. They need no permission.
/// All with Control and Option held.
final class Hotkeys {
    static let original = ["photo": "C", "record": "R", "script": "P", "selfView": "V", "look": "L"]
    private static var actions: [UInt32: () -> Void] = [:]

    /// The letter or number for each action
    private(set) var keys = original
    private var names: [String] = []
    private var registered: [EventHotKeyRef] = []

    init() {
        let saved = UserDefaults.standard.dictionary(forKey: "hotkeys") as? [String: String] ?? [:]
        keys.merge(saved.filter { Self.original[$0.key] != nil }) { $1 }
        // An action that is new in this version may find its key taken: then it gets a free one
        for name in keys.keys where saved[name] == nil && keys.contains(where: { $0.key != name && $0.value == keys[name] }) {
            keys[name] = "LNKJBMQWXYZ".map(String.init).first { !keys.values.contains($0) }
        }
    }

    func start(_ actions: [String: () -> Void]) {
        names = actions.keys.sorted()
        for (number, name) in names.enumerated() { Self.actions[UInt32(number)] = actions[name] }
        var kind = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
        InstallEventHandler(GetApplicationEventTarget(), { _, event, _ in
            var id = EventHotKeyID()
            GetEventParameter(event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID), nil,
                              MemoryLayout<EventHotKeyID>.size, nil, &id)
            let number = id.id
            MainActor.assumeIsolated { Hotkeys.actions[number]?() }
            return noErr
        }, 1, &kind, nil, nil)
        register()
    }

    /// Whatever had the key before takes the old one. False if macOS does not accept the key; then nothing changes.
    func set(_ name: String, to key: String) -> Bool {
        guard let old = keys[name], key.wholeMatch(of: /[A-Z0-9]/) != nil else { return false }
        let before = keys
        if let other = keys.first(where: { $0.value == key })?.key { keys[other] = old }
        keys[name] = key
        guard register() else {
            keys = before
            register()
            return false
        }
        UserDefaults.standard.set(keys, forKey: "hotkeys")
        return true
    }

    @discardableResult
    private func register() -> Bool {
        for key in registered { UnregisterEventHotKey(key) }
        registered = []
        for (number, name) in names.enumerated() {
            var key: EventHotKeyRef?
            guard let letter = keys[name], let code = Self.code(for: letter),
                  RegisterEventHotKey(code, UInt32(controlKey | optionKey), EventHotKeyID(signature: 0x4136_3030, id: UInt32(number)),
                                      GetApplicationEventTarget(), 0, &key) == noErr, let key else { continue }
            registered.append(key)
        }
        return registered.count == names.count
    }

    /// Where a letter is on this keyboard: Z and Y change places between an English and a German one
    static func code(for letter: String) -> UInt32? {
        guard let source = TISCopyCurrentASCIICapableKeyboardLayoutInputSource()?.takeRetainedValue(),
              let property = TISGetInputSourceProperty(source, kTISPropertyUnicodeKeyLayoutData) else { return nil }
        let layout = Unmanaged<CFData>.fromOpaque(property).takeUnretainedValue() as Data
        return layout.withUnsafeBytes { bytes in
            guard let keyboard = bytes.bindMemory(to: UCKeyboardLayout.self).baseAddress else { return nil }
            return (0..<128).first { code in
                var dead: UInt32 = 0, count = 0, characters = [UniChar](repeating: 0, count: 4)
                UCKeyTranslate(keyboard, UInt16(code), UInt16(kUCKeyActionDown), 0, UInt32(LMGetKbdType()),
                               OptionBits(kUCKeyTranslateNoDeadKeysMask), &dead, 4, &count, &characters)
                return String(utf16CodeUnits: characters, count: count).uppercased() == letter
            }.map(UInt32.init)
        }
    }
}
