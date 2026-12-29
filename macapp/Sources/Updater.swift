import Sparkle

/// Looks for new versions in the list on GitHub (appcast.xml) once a day and offers to install them.
/// Sparkle only installs an app that is signed with the same Apple certificate as this one.
final class Updater: NSObject, SPUUpdaterDelegate {
    /// While this is true, no update may interrupt
    var isBusy: () -> Bool = { false }

    private lazy var controller = SPUStandardUpdaterController(startingUpdater: true, updaterDelegate: self, userDriverDelegate: nil)

    /// Only a packed app knows the list. One that you built yourself does not replace itself with the official version.
    let isAvailable = Bundle.main.object(forInfoDictionaryKey: "SUFeedURL") != nil

    var isAutomatic: Bool {
        get { isAvailable && controller.updater.automaticallyChecksForUpdates }
        set { if isAvailable { controller.updater.automaticallyChecksForUpdates = newValue } }
    }

    func start() {
        if isAvailable { _ = controller }
    }

    func check() {
        if isAvailable { controller.checkForUpdates(nil) }
    }

    func updater(_ updater: SPUUpdater, mayPerform updateCheck: SPUUpdateCheck) throws {
        guard isBusy() else { return }
        throw CocoaError(.userCancelled, userInfo: [NSLocalizedDescriptionKey: "Halfpress is using the camera. Finish that first, then check for updates."])
    }
}
