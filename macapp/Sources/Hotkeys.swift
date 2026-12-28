import Carbon.HIToolbox

/// Shortcuts that also work while another app is in front, for example during a call. They need no permission.
final class Hotkeys {
    private static var actions: [UInt32: () -> Void] = [:]
    private var keys: [EventHotKeyRef?] = []

    /// All with Control and Option held
    init(_ list: [(key: Int, action: () -> Void)]) {
        var kind = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
        InstallEventHandler(GetApplicationEventTarget(), { _, event, _ in
            var id = EventHotKeyID()
            GetEventParameter(event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID), nil,
                              MemoryLayout<EventHotKeyID>.size, nil, &id)
            let number = id.id
            MainActor.assumeIsolated { Hotkeys.actions[number]?() }
            return noErr
        }, 1, &kind, nil, nil)
        for (number, item) in list.enumerated() {
            Self.actions[UInt32(number)] = item.action
            var key: EventHotKeyRef?
            RegisterEventHotKey(UInt32(item.key), UInt32(controlKey | optionKey), EventHotKeyID(signature: 0x4136_3030, id: UInt32(number)),
                                GetApplicationEventTarget(), 0, &key)
            keys.append(key)
        }
    }
}
