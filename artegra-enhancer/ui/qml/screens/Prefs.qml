import QtQuick
import QtCore

// The window's remembered choices, kept in the state folder's own preferences.ini (the host gives its file
// URL as cuPrefsLocation), so a demo, a test or a capture never writes the production preferences. The location is
// set before the settings object completes, as Qt requires, by creating it here with its location in its source.
QtObject {
    id: prefs
    property string location: typeof cuPrefsLocation !== "undefined" ? cuPrefsLocation : ""
    // made with the object, from its location (set before it completes, as Qt requires); never written in a binding
    readonly property var store: makeStore(location)
    property int revision: 0
    readonly property bool available: store !== null
    function makeStore(where) {
        if (where === "") return null
        try {
            return Qt.createQmlObject('import QtCore; Settings { category: "v6"; location: ' + JSON.stringify(where) + ' }', prefs, "V6Prefs")
        } catch (e) {
            return null
        }
    }
    function ensure() { return store }
    function value(key, fallback) {
        if (!ensure()) return fallback
        var v = store.value(key, undefined)
        if (v === undefined || v === null || v === "") return fallback
        if (typeof fallback === "boolean") return v === true || v === "true"
        if (typeof fallback === "number") return Number(v)
        if (typeof fallback === "object") { try { return JSON.parse(v) } catch (e) { return fallback } }
        return v
    }
    // a value the v5 tab remembered (its group in the same file), read once to carry a person's choices into v6
    function legacy(category, key) {
        if (location === "") return undefined
        try {
            var old = Qt.createQmlObject('import QtCore; Settings { category: ' + JSON.stringify(category) + '; location: ' + JSON.stringify(location) + ' }', prefs, "V5Prefs")
            var v = old.value(key, undefined)
            old.destroy()
            return v
        } catch (e) { return undefined }
    }
    function setValue(key, v) {
        if (!ensure()) return
        store.setValue(key, typeof v === "object" ? JSON.stringify(v) : v)
        store.sync()
        revision++
    }
}
