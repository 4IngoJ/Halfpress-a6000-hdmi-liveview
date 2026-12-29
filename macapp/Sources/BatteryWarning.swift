import UserNotifications

/// Says once that the camera battery runs low. As a notification of macOS, because during a call another app is in front.
final class BatteryWarning {
    private var asked = false
    private var warned = false

    /// `level` is in percent, below 0 if the camera does not say -> the warning, if it is time for one
    func check(_ level: Int?) -> String? {
        guard let level, level >= 0 else { return nil }
        if !asked {
            asked = true
            Task { try? await UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) }
        }
        if level > 25 { warned = false }        // a new or charged battery
        guard level <= 15, !warned else { return nil }
        warned = true
        let content = UNMutableNotificationContent()
        content.title = "Camera battery at \(level) %"
        content.body = "The picture stops when it is empty."
        content.sound = .default
        let request = UNNotificationRequest(identifier: "battery", content: content, trigger: nil)
        Task { try? await UNUserNotificationCenter.current().add(request) }
        return "\(content.title). \(content.body)"
    }
}
