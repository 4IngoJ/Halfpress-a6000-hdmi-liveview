/// What a page asks the app to do: a name, sometimes with a value
struct Message {
    let name: String
    let text: String?

    init?(_ body: Any) {
        guard let body = body as? [String: Any], let name = body["name"] as? String else { return nil }
        self.name = name
        text = body["value"] as? String
    }
}
