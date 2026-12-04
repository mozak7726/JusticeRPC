import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Effects

Item {
    id: win
    width: 1140
    height: 760

    // =====================================================================
    // Theme
    // =====================================================================
    QtObject {
        id: theme
        readonly property color bg: '#14100c'
        readonly property color card: '#1d1711'
        readonly property color input: '#2a2119'
        readonly property color hover: '#261e16'
        readonly property color selected: '#2f2519'
        readonly property color line: '#2e241a'
        readonly property color border: '#3d3023'
        readonly property color text: '#efe6d6'
        readonly property color nav: '#cbbba3'
        readonly property color muted: '#a8977f'
        readonly property color dim: '#6f6252'
        readonly property color gold: '#e8b04a'
        readonly property color goldLight: '#f3c66a'
        readonly property color goldDark: '#b9771f'
        readonly property color goldInk: '#1a120a'
        readonly property color green: '#6fcf7f'
        readonly property color red: '#e2685c'
        readonly property string icons: Qt.fontFamilies().indexOf('Segoe Fluent Icons') >= 0
                                        ? 'Segoe Fluent Icons' : 'Segoe MDL2 Assets'
        readonly property string title: Qt.fontFamilies().indexOf('Perpetua Titling MT') >= 0
                                        ? 'Perpetua Titling MT' : 'Georgia'
    }

    // =====================================================================
    // State: every setting comes from the app (backend.settings) and is saved right away
    // =====================================================================
    property int page: 0
    readonly property var cfg: backend.settings
    // 0 = off, 1 = connecting (or waiting for Quick Connect), 2 = connected
    readonly property int connState: !backend.connected ? 0
                                     : backend.services.discord && backend.services.jellyfin ? 2 : 1

    // Discord
    readonly property bool showClientName: cfg.SHOW_CLIENT_NAME
    readonly property bool showClientLogo: cfg.SHOW_CLIENT_LOGO
    readonly property bool showJfLogo: cfg.SHOW_JELLYFIN_LOGO
    readonly property bool showServerName: cfg.SHOW_SERVER_NAME
    readonly property bool hideTitle: cfg.HIDE_MEDIA_TITLE
    readonly property var reviewSel: cfg.REVIEW_BUTTONS

    // Artwork
    readonly property bool customPosters: cfg.CUSTOM_POSTER_URL !== ''
    readonly property bool alwaysTmdb: cfg.ALWAYS_USE_TMDB

    readonly property var pages: [
        { title: 'Home' },
        { title: 'Discord' },
        { title: 'Artwork' },
        { title: 'Filters' },
        { title: 'Settings' }
    ]
    readonly property var reviewSites: [
        { key: 'imdb', name: 'IMDb' },
        { key: 'tmdb', name: 'TMDB' },
        { key: 'letterboxd', name: 'Letterboxd' },
        { key: 'rottentomatoes', name: 'Rotten Tomatoes' },
        { key: 'metacritic', name: 'Metacritic' },
        { key: 'trakt', name: 'Trakt' }
    ]
    readonly property var mediaTypeOrder: ['Movies', 'Shows', 'Music', 'LiveTV']
    readonly property var logLevels: ['DEBUG', 'VERBOSE', 'INFO', 'WARNING', 'ERROR']

    // Example shown when nothing is playing
    property int elapsed: 3912
    readonly property int runtime: 10440 // 2:54:00
    readonly property var mockClients: [
        { key: 'odin', name: 'Odin' },
        { key: 'infuse', name: 'Infuse' },
        { key: 'swiftfin', name: 'Swiftfin' },
        { key: 'zappy', name: 'Zappy' },
        { key: 'streamyfin', name: 'Streamyfin' },
        { key: 'moonfin', name: 'Moonfin' },
        { key: 'findroid', name: 'Findroid' },
        { key: 'fladder', name: 'Fladder' },
        { key: 'kodi', name: 'Kodi' },
        { key: 'aiostreams', name: 'AIOStreams' }
    ]
    property int mockIndex: 0

    // Real playback, read from your Jellyfin server
    readonly property var np: bridge.nowPlaying
    readonly property bool live: np.title !== undefined
    property int livePosition: 0
    readonly property string serverName: bridge.serverName || 'My Server'

    function flip(key) { backend.set(key, !cfg[key]) }
    // Saves the text field being edited before an action (clicking does not move the focus)
    function commitFields() { win.forceActiveFocus() }
    function connectOrDisconnect() {
        commitFields()
        if (!backend.connected && !cfg.JELLYFIN_HOST) { win.page = 4; return }
        backend.toggleConnection()
    }

    function clientName() {
        return live ? np.client : mockClients[mockIndex].name
    }
    function clientLogo() {
        const key = live ? np.clientKey : mockClients[mockIndex].key
        if (showClientLogo && key)
            return imagesDir + '/clients/' + key + '.png'
        return imagesDir + '/assets/small_image.png'
    }
    // Same wording as the activity sent to Discord (see sync_presence in main.py)
    function activityName() {
        const kind = live ? np.kind : 'Watching'
        const client = showClientName ? clientName() : ''
        let name = ''
        if (showServerName) name = kind === 'Watching' ? 'on ' + serverName : serverName
        if (client) {
            if (!name) name = kind === 'Watching' ? 'on Jellyfin' : 'Jellyfin'
            name += ' with ' + client
        }
        return kind + ' ' + (name || 'Jellyfin')
    }
    // The three possible posters, and the one Discord actually shows
    readonly property bool comparing: bridge.comparison.title !== undefined
    readonly property bool comparisonLoading: bridge.comparison.loading === true
    function posterOptions() {
        if (live)
            return {
                custom: np.posterCustom || '', tmdb: np.posterTmdb || '',
                jellyfin: np.posterJellyfin || '', jfPublic: !!np.jfPublic,
                inLibrary: true, hasTmdbKey: !!np.hasTmdbKey
            }
        return {
            custom: Qt.resolvedUrl('assets/poster.png'),
            tmdb: Qt.resolvedUrl('assets/poster_tmdb.png'),
            jellyfin: Qt.resolvedUrl('assets/poster_jellyfin.png'),
            jfPublic: true, inLibrary: true, hasTmdbKey: true
        }
    }
    // Artwork comparison: a searched title, otherwise what is playing (or the example)
    function compareOptions() {
        const c = bridge.comparison
        if (!comparing) return posterOptions()
        return {
            custom: c.posterCustom || '', tmdb: c.posterTmdb || '',
            jellyfin: c.posterJellyfin || '', jfPublic: !!c.jfPublic,
            inLibrary: !!c.inLibrary, hasTmdbKey: !!c.hasTmdbKey
        }
    }
    // Same order as the real app: custom, then Jellyfin (or TMDB first if asked), then the logo
    function usedKeyFor(p) {
        if (customPosters && p.custom) return 'custom'
        if (alwaysTmdb && p.tmdb) return 'tmdb'
        if (p.jfPublic && p.jellyfin) return 'jellyfin'
        if (p.tmdb) return 'tmdb'
        return 'logo'
    }
    function usedPosterKey() { return usedKeyFor(posterOptions()) }
    function usedPoster() {
        const key = usedPosterKey()
        return key === 'logo' ? imagesDir + '/assets/large_image.png' : posterOptions()[key]
    }
    function shownReviews() {
        if (!live) return reviewSel
        if (np.type !== 'Movie' && np.type !== 'Episode') return []
        return reviewSel.filter(k => k !== 'letterboxd' || np.type === 'Movie')
    }
    function toggleReview(key) {
        const s = reviewSel.slice()
        const i = s.indexOf(key)
        if (i >= 0) s.splice(i, 1)
        else if (s.length < 2) s.push(key)
        else { limitShake.restart(); return }
        backend.set('REVIEW_BUTTONS', s)
    }
    function toggleIn(list, item) {
        const s = list.slice()
        const i = s.indexOf(item)
        if (i >= 0) s.splice(i, 1)
        else s.push(item)
        return s
    }
    function toggleMediaType(key) {
        const on = cfg.MEDIA_TYPES.indexOf(key) >= 0
        backend.set('MEDIA_TYPES', mediaTypeOrder.filter(m => m === key ? !on : cfg.MEDIA_TYPES.indexOf(m) >= 0))
    }
    function formatTime(seconds) {
        const h = Math.floor(seconds / 3600)
        const m = Math.floor(seconds % 3600 / 60)
        const s = Math.floor(seconds % 60)
        return h + ':' + String(m).padStart(2, '0') + ':' + String(s).padStart(2, '0')
    }

    Timer {
        interval: 1000
        running: true
        repeat: true
        onTriggered: {
            win.elapsed = (win.elapsed + 1) % win.runtime
            if (win.live && !win.np.paused && win.livePosition < win.np.runtime)
                win.livePosition += 1
        }
    }
    Timer {
        interval: 5000
        running: !win.live
        repeat: true
        onTriggered: win.mockIndex = (win.mockIndex + 1) % win.mockClients.length
    }
    Connections {
        target: bridge
        function onChanged() {
            if (win.live) win.livePosition = win.np.position
        }
    }
    onPageChanged: {
        if (page === 3 && backend.libraries.length === 0 && backend.librariesState !== 'loading')
            backend.loadLibraries()
    }

    // =====================================================================
    // Reusable pieces
    // =====================================================================

    component Toggle: Rectangle {
        id: tg
        property bool checked: false
        signal toggled()
        width: 46
        height: 26
        radius: 13
        color: checked ? theme.gold : theme.input
        border.color: checked ? theme.goldLight : theme.border
        Behavior on color { ColorAnimation { duration: 200 } }

        Rectangle {
            width: tma.pressed ? 26 : 20
            height: 20
            radius: 10
            y: 3
            x: tg.checked ? tg.width - width - 3 : 3
            color: tg.checked ? theme.goldInk : theme.muted
            Behavior on x { NumberAnimation { duration: 260; easing.type: Easing.OutBack; easing.overshoot: 1.8 } }
            Behavior on width { NumberAnimation { duration: 140 } }
            Behavior on color { ColorAnimation { duration: 200 } }
        }
        MouseArea {
            id: tma
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            onClicked: tg.toggled()
        }
    }

    component Badge: Rectangle {
        property string text: 'NEW'
        width: badgeText.implicitWidth + 12
        height: 18
        radius: 9
        color: Qt.rgba(0.91, 0.69, 0.29, 0.16)
        border.color: Qt.rgba(0.91, 0.69, 0.29, 0.5)
        Text {
            id: badgeText
            anchors.centerIn: parent
            text: parent.text
            color: theme.gold
            font.pixelSize: 10
            font.bold: true
            font.letterSpacing: 0.8
        }
    }

    component RowText: Column {
        property string title
        property string desc
        property bool isNew: false
        spacing: 3
        Row {
            spacing: 8
            Text {
                text: parent.parent.title
                color: theme.text
                font.pixelSize: 14
                font.weight: Font.DemiBold
            }
            Badge { visible: parent.parent.isNew; anchors.verticalCenter: parent.verticalCenter }
        }
        Text {
            width: parent.width
            text: parent.desc
            color: theme.muted
            font.pixelSize: 12
            elide: Text.ElideRight
        }
    }

    component SettingRow: Rectangle {
        id: sr
        property string title
        property string desc
        property bool checked
        property bool isNew: false
        signal toggled()
        width: parent ? parent.width : 0
        height: 62
        radius: 10
        color: srma.containsMouse ? theme.hover : 'transparent'
        Behavior on color { ColorAnimation { duration: 150 } }

        MouseArea {
            id: srma
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: sr.toggled()
        }
        RowText {
            anchors.verticalCenter: parent.verticalCenter
            x: 14
            width: parent.width - 90
            title: sr.title
            desc: sr.desc
            isNew: sr.isNew
        }
        Toggle {
            anchors.right: parent.right
            anchors.rightMargin: 14
            anchors.verticalCenter: parent.verticalCenter
            checked: sr.checked
            onToggled: sr.toggled()
        }
    }

    component Card: Rectangle {
        id: card
        property string title
        property string subtitle
        property bool isNew: false
        default property alias content: body.data
        width: parent ? parent.width : 0
        height: header.height + body.implicitHeight + 44
        radius: 18
        color: Qt.rgba(0.114, 0.09, 0.067, 0.82)
        border.color: cardHover.hovered ? theme.border : theme.line
        Behavior on border.color { ColorAnimation { duration: 200 } }
        HoverHandler { id: cardHover }

        Column {
            id: header
            x: 18
            y: 16
            width: parent.width - 36
            spacing: 4
            Row {
                spacing: 8
                Text {
                    text: card.title
                    color: theme.gold
                    font.pixelSize: 12
                    font.bold: true
                    font.letterSpacing: 1.4
                    font.capitalization: Font.AllUppercase
                }
                Badge { visible: card.isNew; anchors.verticalCenter: parent.verticalCenter }
            }
            Text {
                visible: card.subtitle !== ''
                width: parent.width
                text: card.subtitle
                color: theme.muted
                font.pixelSize: 12
                wrapMode: Text.WordWrap
            }
        }
        Column {
            id: body
            x: 10
            y: header.y + header.height + 12
            width: parent.width - 20
            spacing: 4
        }
    }

    component Chip: Rectangle {
        id: chip
        property string text
        property bool selected
        property bool removable: false
        signal clicked()
        height: 38
        width: chipRow.implicitWidth + 30
        radius: 19
        color: selected ? theme.gold : (cma.containsMouse ? theme.hover : theme.input)
        border.color: selected ? theme.goldLight : theme.border
        scale: cma.pressed ? 0.93 : 1
        Behavior on color { ColorAnimation { duration: 180 } }
        Behavior on scale { NumberAnimation { duration: 220; easing.type: Easing.OutBack; easing.overshoot: 3 } }

        Row {
            id: chipRow
            anchors.centerIn: parent
            spacing: 8
            Text {
                text: chip.text
                color: chip.selected ? theme.goldInk : theme.text
                font.pixelSize: 13
                font.weight: Font.DemiBold
                anchors.verticalCenter: parent.verticalCenter
                Behavior on color { ColorAnimation { duration: 180 } }
            }
            Text {
                visible: chip.removable
                text: ''
                font.family: theme.icons
                font.pixelSize: 10
                color: cma.containsMouse ? theme.red : theme.muted
                anchors.verticalCenter: parent.verticalCenter
            }
        }
        MouseArea {
            id: cma
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: chip.clicked()
        }
    }

    // Image with rounded corners (radius = width / 2 gives a circle)
    component RoundImage: Item {
        id: ri
        property alias source: riImg.source
        readonly property alias status: riImg.status
        property real radius: width / 2
        Image {
            id: riImg
            anchors.fill: parent
            fillMode: Image.PreserveAspectCrop
            mipmap: true
            asynchronous: true
            visible: false
        }
        Rectangle {
            id: riMask
            anchors.fill: parent
            radius: ri.radius
            visible: false
            layer.enabled: true
        }
        MultiEffect {
            anchors.fill: parent
            source: riImg
            maskEnabled: true
            maskSource: riMask
            maskThresholdMin: 0.5
            maskSpreadAtMin: 1.0
        }
    }

    component GoldButton: Rectangle {
        id: btn
        property string text
        property string icon: ''
        property bool outline: false
        signal clicked()
        implicitWidth: Math.max(150, btnRow.implicitWidth + 48)
        implicitHeight: 44
        radius: 12
        color: outline ? (bma.containsMouse ? theme.hover : 'transparent') : 'transparent'
        border.color: outline ? theme.border : 'transparent'
        scale: bma.pressed ? 0.95 : bma.containsMouse ? 1.03 : 1
        Behavior on scale { NumberAnimation { duration: 200; easing.type: Easing.OutBack; easing.overshoot: 2.5 } }
        Behavior on color { ColorAnimation { duration: 150 } }

        Rectangle {
            anchors.fill: parent
            radius: parent.radius
            visible: !btn.outline
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: bma.containsMouse ? theme.goldLight : theme.gold }
                GradientStop { position: 1; color: bma.containsMouse ? theme.gold : theme.goldDark }
            }
            layer.enabled: true
            layer.effect: MultiEffect {
                shadowEnabled: true
                shadowColor: theme.gold
                shadowBlur: 1.0
                shadowOpacity: bma.containsMouse ? 0.55 : 0.25
                Behavior on shadowOpacity { NumberAnimation { duration: 200 } }
            }
        }
        Row {
            id: btnRow
            anchors.centerIn: parent
            spacing: 10
            Text {
                visible: btn.icon !== ''
                text: btn.icon
                font.family: theme.icons
                font.pixelSize: 15
                color: btn.outline ? theme.gold : theme.goldInk
                anchors.verticalCenter: parent.verticalCenter
            }
            Text {
                text: btn.text
                color: btn.outline ? theme.text : theme.goldInk
                font.pixelSize: 14
                font.bold: true
                anchors.verticalCenter: parent.verticalCenter
            }
        }
        MouseArea {
            id: bma
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: btn.clicked()
        }
    }

    // Sliding segmented control (Denylist / Allowlist, log level...)
    component Segmented: Rectangle {
        id: seg
        property var options: []
        property int current: 0
        signal picked(int index)
        width: segRow.width + 8
        height: 38
        radius: 19
        color: theme.input
        border.color: theme.border

        Rectangle {
            readonly property Item cur: segRep.count > 0 ? segRep.itemAt(seg.current) : null
            x: cur ? cur.x + 4 : 4
            y: 4
            width: cur ? cur.width : 0
            height: 30
            radius: 15
            color: theme.gold
            Behavior on x { NumberAnimation { duration: 340; easing.type: Easing.OutBack; easing.overshoot: 1.3 } }
            Behavior on width { NumberAnimation { duration: 340; easing.type: Easing.OutCubic } }
        }
        Row {
            id: segRow
            x: 4
            y: 4
            Repeater {
                id: segRep
                model: seg.options
                delegate: Item {
                    id: segItem
                    required property int index
                    required property string modelData
                    width: segText.implicitWidth + 30
                    height: 30
                    Text {
                        id: segText
                        anchors.centerIn: parent
                        text: segItem.modelData
                        color: seg.current === segItem.index ? theme.goldInk : theme.nav
                        font.pixelSize: 13
                        font.weight: Font.DemiBold
                        Behavior on color { ColorAnimation { duration: 200 } }
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: seg.picked(segItem.index)
                    }
                }
            }
        }
    }

    // Text field with a gold underline that grows on focus
    component Field: Column {
        id: fld
        property string label
        property alias text: input.text
        property string placeholder
        property bool secret: false
        property bool readOnly: false
        signal accepted()
        signal editingFinished()
        width: parent ? parent.width : 0
        spacing: 7
        Text {
            visible: fld.label !== ''
            text: fld.label
            color: theme.nav
            font.pixelSize: 12
            font.weight: Font.DemiBold
        }
        Rectangle {
            width: parent.width
            height: 42
            radius: 10
            color: fld.readOnly ? Qt.darker(theme.input, 1.15) : theme.input
            border.color: input.activeFocus ? theme.goldDark : fieldHover.hovered && !fld.readOnly ? theme.border : theme.line
            Behavior on border.color { ColorAnimation { duration: 180 } }
            HoverHandler { id: fieldHover; cursorShape: fld.readOnly ? Qt.ArrowCursor : Qt.IBeamCursor }

            TextInput {
                id: input
                anchors.fill: parent
                anchors.leftMargin: 14
                anchors.rightMargin: 14
                verticalAlignment: TextInput.AlignVCenter
                color: fld.readOnly ? theme.muted : theme.text
                font.pixelSize: 14
                selectionColor: theme.goldDark
                selectByMouse: true
                clip: true
                readOnly: fld.readOnly
                // keys stay hidden unless you are editing them
                echoMode: fld.secret && !input.activeFocus ? TextInput.Password : TextInput.Normal
                onAccepted: fld.accepted()
                onEditingFinished: fld.editingFinished()
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: fld.placeholder
                    color: theme.dim
                    font.pixelSize: 14
                    visible: !input.text && !input.activeFocus
                }
            }
            Rectangle {
                anchors.bottom: parent.bottom
                anchors.horizontalCenter: parent.horizontalCenter
                height: 2
                radius: 1
                color: theme.gold
                width: input.activeFocus && !fld.readOnly ? parent.width - 20 : 0
                Behavior on width { NumberAnimation { duration: 320; easing.type: Easing.OutCubic } }
            }
        }
    }

    component RoundButton: Rectangle {
        id: rbtn
        property string glyph
        signal clicked()
        width: 32
        height: 32
        radius: 16
        color: rbma.containsMouse ? theme.selected : theme.input
        border.color: rbma.containsMouse ? theme.goldDark : theme.border
        scale: rbma.pressed ? 0.88 : 1
        Behavior on scale { NumberAnimation { duration: 180; easing.type: Easing.OutBack; easing.overshoot: 3 } }
        Behavior on color { ColorAnimation { duration: 150 } }
        Text {
            anchors.centerIn: parent
            text: rbtn.glyph
            font.family: theme.icons
            font.pixelSize: 11
            color: theme.gold
        }
        MouseArea {
            id: rbma
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: rbtn.clicked()
        }
    }

    // Number setting with - / + buttons
    component Stepper: Rectangle {
        id: st
        property string title
        property string desc
        property int value
        property int step: 1
        property int minimum: 0
        property int maximum: 999
        signal changed(int value)
        width: parent ? parent.width : 0
        height: 62
        radius: 10
        color: stHover.hovered ? theme.hover : 'transparent'
        Behavior on color { ColorAnimation { duration: 150 } }
        HoverHandler { id: stHover }

        RowText {
            anchors.verticalCenter: parent.verticalCenter
            x: 14
            width: parent.width - 190
            title: st.title
            desc: st.desc
        }
        Row {
            anchors.right: parent.right
            anchors.rightMargin: 14
            anchors.verticalCenter: parent.verticalCenter
            spacing: 8
            RoundButton {
                glyph: ''
                onClicked: st.changed(Math.max(st.minimum, st.value - st.step))
            }
            Text {
                id: stValue
                width: 58
                text: st.value + ' s'
                color: theme.text
                font.pixelSize: 15
                font.weight: Font.DemiBold
                horizontalAlignment: Text.AlignHCenter
                anchors.verticalCenter: parent.verticalCenter
                Connections {
                    target: st
                    function onValueChanged() { stBump.restart() }
                }
                SequentialAnimation {
                    id: stBump
                    NumberAnimation { target: stValue; property: 'scale'; to: 1.25; duration: 90 }
                    NumberAnimation { target: stValue; property: 'scale'; to: 1; duration: 260; easing.type: Easing.OutBack; easing.overshoot: 3 }
                }
            }
            RoundButton {
                glyph: ''
                onClicked: st.changed(Math.min(st.maximum, st.value + st.step))
            }
        }
    }

    // Big selectable tile (media types)
    component MediaTile: Rectangle {
        id: mt
        property string title
        property string icon
        property bool checked: true
        signal toggled()
        height: 116
        radius: 16
        color: checked ? Qt.rgba(0.91, 0.69, 0.29, 0.10) : theme.input
        border.color: checked ? theme.gold : (mtma.containsMouse ? theme.border : theme.line)
        scale: mtma.pressed ? 0.95 : mtma.containsMouse ? 1.03 : 1
        Behavior on color { ColorAnimation { duration: 220 } }
        Behavior on border.color { ColorAnimation { duration: 220 } }
        Behavior on scale { NumberAnimation { duration: 240; easing.type: Easing.OutBack; easing.overshoot: 2.2 } }

        Column {
            anchors.centerIn: parent
            spacing: 12
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: mt.icon
                font.family: theme.icons
                font.pixelSize: 30
                color: mt.checked ? theme.gold : theme.dim
                Behavior on color { ColorAnimation { duration: 220 } }
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: mt.title
                color: mt.checked ? theme.text : theme.muted
                font.pixelSize: 14
                font.weight: Font.DemiBold
            }
        }
        Rectangle {
            x: parent.width - 30
            y: 10
            width: 20
            height: 20
            radius: 10
            color: theme.gold
            scale: mt.checked ? 1 : 0
            Behavior on scale { NumberAnimation { duration: 300; easing.type: Easing.OutBack; easing.overshoot: 3 } }
            Text {
                anchors.centerIn: parent
                text: ''
                font.family: theme.icons
                font.pixelSize: 10
                color: theme.goldInk
            }
        }
        MouseArea {
            id: mtma
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: mt.toggled()
        }
    }

    // "Playing now" (real playback) or "Example" (nothing playing)
    component LiveTag: Rectangle {
        width: tagRow.width + 16
        height: 22
        radius: 11
        color: win.live ? Qt.rgba(0.44, 0.81, 0.5, 0.14) : Qt.rgba(1, 1, 1, 0.06)
        Behavior on color { ColorAnimation { duration: 300 } }
        Row {
            id: tagRow
            anchors.centerIn: parent
            spacing: 6
            Rectangle {
                width: 6
                height: 6
                radius: 3
                visible: win.live
                color: theme.green
                anchors.verticalCenter: parent.verticalCenter
                SequentialAnimation on opacity {
                    running: win.live
                    loops: Animation.Infinite
                    NumberAnimation { to: 0.25; duration: 700 }
                    NumberAnimation { to: 1; duration: 700 }
                }
            }
            Text {
                text: win.live ? (win.np.paused ? 'Paused' : 'Playing now') : 'Example'
                color: win.live ? theme.green : theme.muted
                font.pixelSize: 11
                font.weight: Font.DemiBold
            }
        }
    }

    // Fake Discord activity card that updates live with the settings
    component DiscordPreview: Rectangle {
        id: dp
        width: 380
        height: dpCol.implicitHeight + 28
        radius: 14
        color: '#2a2232'
        border.color: '#3b3045'
        Behavior on height { NumberAnimation { duration: 280; easing.type: Easing.OutCubic } }

        Column {
            id: dpCol
            x: 14
            y: 14
            width: parent.width - 28
            spacing: 12

            Text {
                id: activityName
                width: parent.width
                text: win.activityName()
                color: '#f2eef7'
                font.pixelSize: 13
                font.weight: Font.DemiBold
                elide: Text.ElideRight
                onTextChanged: textPop.restart()
                SequentialAnimation {
                    id: textPop
                    NumberAnimation { target: activityName; property: 'opacity'; to: 0.2; duration: 90 }
                    NumberAnimation { target: activityName; property: 'opacity'; to: 1; duration: 220 }
                }
            }

            Row {
                spacing: 14
                Item {
                    width: 104
                    height: 104
                    RoundImage {
                        anchors.fill: parent
                        radius: 10
                        source: win.usedPoster()
                    }
                    Rectangle {
                        width: 40
                        height: 40
                        radius: 20
                        color: '#2a2232'
                        anchors.right: parent.right
                        anchors.bottom: parent.bottom
                        anchors.margins: -6
                        scale: win.showJfLogo ? 1 : 0
                        Behavior on scale { NumberAnimation { duration: 300; easing.type: Easing.OutBack; easing.overshoot: 2 } }
                        RoundImage {
                            id: smallLogo
                            anchors.centerIn: parent
                            width: 32
                            height: 32
                            source: win.clientLogo()
                            onSourceChanged: logoBounce.restart()
                            SequentialAnimation {
                                id: logoBounce
                                NumberAnimation { target: smallLogo; property: 'scale'; to: 0.4; duration: 110; easing.type: Easing.InQuad }
                                NumberAnimation { target: smallLogo; property: 'scale'; to: 1; duration: 420; easing.type: Easing.OutBack; easing.overshoot: 2.5 }
                            }
                        }
                    }
                }
                Column {
                    width: dpCol.width - 118
                    spacing: 6
                    anchors.verticalCenter: parent.verticalCenter
                    Text {
                        width: parent.width
                        text: win.hideTitle ? (win.showServerName ? win.serverName : 'Jellyfin')
                              : win.live ? win.np.title : 'You Can See Everything'
                        color: '#f2eef7'
                        font.pixelSize: 16
                        font.bold: true
                        elide: Text.ElideRight
                    }
                    Text {
                        width: parent.width
                        text: win.live ? win.np.subtitle : 'Documentary'
                        color: '#b9b0c4'
                        font.pixelSize: 13
                        elide: Text.ElideRight
                    }
                    Item { width: 1; height: 4 }
                    Row {
                        spacing: 8
                        visible: !win.live || win.np.runtime > 0
                        Text {
                            text: win.formatTime(win.live ? win.livePosition : win.elapsed)
                            color: '#d9d2e2'
                            font.pixelSize: 12
                            font.family: 'Consolas'
                        }
                        Rectangle {
                            width: dpCol.width - 118 - 140
                            height: 4
                            radius: 2
                            color: '#4a4055'
                            anchors.verticalCenter: parent.verticalCenter
                            Rectangle {
                                width: parent.width * (win.live ? win.livePosition / Math.max(1, win.np.runtime)
                                                                : win.elapsed / win.runtime)
                                height: parent.height
                                radius: 2
                                color: '#f2eef7'
                            }
                        }
                        Text {
                            text: win.formatTime(win.live ? win.np.runtime : win.runtime)
                            color: '#d9d2e2'
                            font.pixelSize: 12
                            font.family: 'Consolas'
                        }
                    }
                }
            }

            // Review buttons: each one grows in or shrinks out
            Item {
                width: parent.width
                height: win.shownReviews().length ? 40 : 0
                clip: true
                Behavior on height { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
                Row {
                    Repeater {
                        model: win.reviewSites
                        delegate: Item {
                            id: rb
                            required property var modelData
                            readonly property bool on: win.shownReviews().indexOf(modelData.key) >= 0
                            readonly property real buttonWidth: win.shownReviews().length === 1
                                ? dpCol.width : (dpCol.width - 8) / 2
                            width: on ? buttonWidth + 8 : 0
                            height: 40
                            opacity: on ? 1 : 0
                            clip: true
                            Behavior on width { NumberAnimation { duration: 300; easing.type: Easing.OutCubic } }
                            Behavior on opacity { NumberAnimation { duration: 220 } }
                            Rectangle {
                                width: rb.buttonWidth
                                height: 40
                                radius: 8
                                color: rbHover.hovered ? '#4a3f55' : '#3c3247'
                                Behavior on color { ColorAnimation { duration: 150 } }
                                HoverHandler { id: rbHover }
                                Text {
                                    anchors.centerIn: parent
                                    text: rb.modelData.name
                                    color: '#f2eef7'
                                    font.pixelSize: 14
                                    font.weight: Font.DemiBold
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // Liquid glass: blurred copy of what is behind + tint, light rim and shine
    component Glass: Item {
        id: glass
        property real radius: height / 2
        property real tint: 0.07
        readonly property int pad: 24
        readonly property point origin: {
            glass.x; glass.y; glass.width; glass.height; win.width; win.height
            return glass.mapToItem(scene, 0, 0)
        }

        // soft drop shadow
        Rectangle {
            anchors.fill: parent
            radius: glass.radius
            color: theme.bg
            layer.enabled: true
            layer.effect: MultiEffect {
                shadowEnabled: true
                shadowColor: '#000000'
                shadowBlur: 1.0
                shadowOpacity: 0.55
                shadowVerticalOffset: 6
            }
        }
        ShaderEffectSource {
            id: behind
            x: -glass.pad
            y: -glass.pad
            width: glass.width + 2 * glass.pad
            height: glass.height + 2 * glass.pad
            sourceItem: scene
            sourceRect: Qt.rect(glass.origin.x - glass.pad, glass.origin.y - glass.pad, width, height)
            live: true
            visible: false
        }
        Rectangle {
            id: glassMask
            x: -glass.pad
            y: -glass.pad
            width: behind.width
            height: behind.height
            color: 'transparent'
            visible: false
            layer.enabled: true
            Rectangle {
                x: glass.pad
                y: glass.pad
                width: glass.width
                height: glass.height
                radius: glass.radius
            }
        }
        MultiEffect {
            x: -glass.pad
            y: -glass.pad
            width: behind.width
            height: behind.height
            source: behind
            autoPaddingEnabled: false
            blurEnabled: true
            blur: 1.0
            blurMax: 48
            saturation: 0.35
            brightness: 0.04
            maskEnabled: true
            maskSource: glassMask
            maskThresholdMin: 0.5
            maskSpreadAtMin: 1.0
        }
        // tint
        Rectangle {
            anchors.fill: parent
            radius: glass.radius
            color: Qt.rgba(1, 1, 1, glass.tint)
        }
        // top shine
        Rectangle {
            anchors.fill: parent
            radius: glass.radius
            gradient: Gradient {
                GradientStop { position: 0.0; color: Qt.rgba(1, 1, 1, 0.16) }
                GradientStop { position: 0.45; color: Qt.rgba(1, 1, 1, 0.02) }
                GradientStop { position: 1.0; color: Qt.rgba(1, 1, 1, 0.0) }
            }
        }
        // light rim
        Rectangle {
            anchors.fill: parent
            radius: glass.radius
            color: 'transparent'
            border.width: 1
            border.color: Qt.rgba(1, 1, 1, 0.16)
        }
        Rectangle {
            x: glass.radius * 0.6
            y: 1
            width: parent.width - glass.radius * 1.2
            height: 1
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0.0; color: Qt.rgba(1, 1, 1, 0.0) }
                GradientStop { position: 0.5; color: Qt.rgba(1, 1, 1, 0.45) }
                GradientStop { position: 1.0; color: Qt.rgba(1, 1, 1, 0.0) }
            }
        }
    }

    // One poster in the Artwork comparison
    component PosterOption: Item {
        id: po
        property string key
        property string title
        property string caption
        property string source
        property bool loading: false
        readonly property bool used: !loading && win.usedKeyFor(win.compareOptions()) === key
        readonly property bool available: source !== ''
        width: 190
        height: 360

        Column {
            width: parent.width
            spacing: 12
            opacity: po.used ? 1 : 0.5
            Behavior on opacity { NumberAnimation { duration: 300 } }

            Item {
                width: parent.width
                height: 285
                scale: po.used ? 1 : 0.94
                Behavior on scale { NumberAnimation { duration: 420; easing.type: Easing.OutBack; easing.overshoot: 1.8 } }

                // golden glow behind the poster in use
                Rectangle {
                    anchors.fill: parent
                    anchors.margins: -3
                    radius: 16
                    color: 'transparent'
                    border.width: 2
                    border.color: theme.gold
                    opacity: po.used ? 1 : 0
                    Behavior on opacity { NumberAnimation { duration: 300 } }
                    layer.enabled: true
                    layer.effect: MultiEffect {
                        shadowEnabled: true
                        shadowColor: theme.gold
                        shadowBlur: 1.0
                        shadowOpacity: 0.7
                    }
                }
                // shimmer while the poster loads
                Rectangle {
                    anchors.fill: parent
                    radius: 13
                    color: theme.input
                    visible: po.loading || (po.available && posterImg.status !== Image.Ready)
                    SequentialAnimation on opacity {
                        loops: Animation.Infinite
                        NumberAnimation { to: 0.45; duration: 650; easing.type: Easing.InOutSine }
                        NumberAnimation { to: 1; duration: 650; easing.type: Easing.InOutSine }
                    }
                }
                Item {
                    anchors.centerIn: parent
                    width: 34
                    height: 34
                    visible: po.loading
                    RotationAnimation on rotation { from: 0; to: 360; duration: 900; loops: Animation.Infinite }
                    Rectangle { anchors.fill: parent; radius: 17; color: 'transparent'; border.width: 3; border.color: theme.border }
                    Rectangle { x: 13; y: 0; width: 8; height: 8; radius: 4; color: theme.gold }
                }
                RoundImage {
                    id: posterImg
                    anchors.fill: parent
                    radius: 13
                    visible: po.available && !po.loading
                    opacity: status === Image.Ready ? 1 : 0
                    Behavior on opacity { NumberAnimation { duration: 350 } }
                    source: po.source
                }
                Rectangle {
                    anchors.fill: parent
                    radius: 13
                    visible: !po.available && !po.loading
                    color: theme.input
                    border.color: theme.border
                    Column {
                        anchors.centerIn: parent
                        spacing: 8
                        Text {
                            anchors.horizontalCenter: parent.horizontalCenter
                            text: '\uE8B2'
                            font.family: theme.icons
                            font.pixelSize: 28
                            color: theme.dim
                        }
                        Text {
                            anchors.horizontalCenter: parent.horizontalCenter
                            text: 'Not available'
                            color: theme.dim
                            font.pixelSize: 12
                        }
                    }
                }
                Rectangle {
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: -11
                    width: usedText.implicitWidth + 20
                    height: 22
                    radius: 11
                    color: theme.gold
                    scale: po.used ? 1 : 0
                    Behavior on scale { NumberAnimation { duration: 380; easing.type: Easing.OutBack; easing.overshoot: 2.5 } }
                    Text {
                        id: usedText
                        anchors.centerIn: parent
                        text: 'ON DISCORD'
                        color: theme.goldInk
                        font.pixelSize: 10
                        font.bold: true
                        font.letterSpacing: 1
                    }
                }
            }
            Column {
                width: parent.width
                spacing: 3
                Item { width: 1; height: 6 }
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: po.title
                    color: po.used ? theme.gold : theme.text
                    font.pixelSize: 15
                    font.bold: true
                    Behavior on color { ColorAnimation { duration: 300 } }
                }
                Text {
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    text: po.caption
                    color: theme.muted
                    font.pixelSize: 12
                    wrapMode: Text.WordWrap
                }
            }
        }
    }

    // Page wrapper: scrolls, fades and slides sideways in the direction of the tab
    component PageHost: Item {
        id: host
        property int pageIndex
        default property alias content: inner.data
        anchors.fill: parent
        readonly property bool shown: win.page === pageIndex
        opacity: shown ? 1 : 0
        visible: opacity > 0.01
        Behavior on opacity { NumberAnimation { duration: 300; easing.type: Easing.OutCubic } }
        transform: Translate {
            x: host.shown ? 0 : (host.pageIndex < win.page ? -60 : 60)
            Behavior on x { NumberAnimation { duration: 480; easing.type: Easing.OutCubic } }
        }
        Flickable {
            id: flick
            anchors.fill: parent
            contentWidth: width
            contentHeight: inner.y + inner.height + 36
            boundsBehavior: Flickable.StopAtBounds
            interactive: contentHeight > height
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded; topPadding: 100 }
            Item {
                id: inner
                x: 40
                y: 108
                width: flick.width - 80
                height: childrenRect.height
            }
        }
    }

    // Two columns of cards
    component Columns: Row {
        id: cols
        default property alias leftCards: leftCol.data
        property alias rightCards: rightCol.data
        width: parent ? parent.width : 0
        spacing: 18
        Column { id: leftCol; width: (cols.width - 18) / 2; spacing: 18 }
        Column { id: rightCol; width: (cols.width - 18) / 2; spacing: 18 }
    }

    // =====================================================================
    // Scene: background + pages (what the glass bar blurs)
    // =====================================================================
    Item {
        id: scene
        anchors.fill: parent

        Rectangle { anchors.fill: parent; color: theme.bg }

        // Slow drifting warm glows
        Repeater {
            model: [
                { c: '#e8b04a', s: 520, x0: -0.15, y0: -0.25, x1: 0.25, y1: -0.05, d: 23000, o: 0.16 },
                { c: '#b9551f', s: 600, x0: 0.65, y0: -0.3, x1: 0.45, y1: 0.05, d: 29000, o: 0.14 },
                { c: '#7a3d8c', s: 520, x0: 0.75, y0: 0.6, x1: 0.55, y1: 0.75, d: 31000, o: 0.08 }
            ]
            delegate: Item {
                id: blob
                required property var modelData
                width: modelData.s
                height: modelData.s
                opacity: modelData.o
                property real px: modelData.x0
                property real py: modelData.y0
                x: px * scene.width
                y: py * scene.height
                Rectangle {
                    anchors.centerIn: parent
                    width: parent.width * 0.6
                    height: width
                    radius: width / 2
                    color: blob.modelData.c
                }
                layer.enabled: true
                layer.effect: MultiEffect { blurEnabled: true; blur: 1.0; blurMax: 64 }
                SequentialAnimation on px {
                    loops: Animation.Infinite
                    NumberAnimation { to: blob.modelData.x1; duration: blob.modelData.d; easing.type: Easing.InOutSine }
                    NumberAnimation { to: blob.modelData.x0; duration: blob.modelData.d; easing.type: Easing.InOutSine }
                }
                SequentialAnimation on py {
                    loops: Animation.Infinite
                    NumberAnimation { to: blob.modelData.y1; duration: blob.modelData.d * 0.8; easing.type: Easing.InOutSine }
                    NumberAnimation { to: blob.modelData.y0; duration: blob.modelData.d * 0.8; easing.type: Easing.InOutSine }
                }
            }
        }

        Item {
            id: pagesArea
            anchors.fill: parent
            opacity: 0
            NumberAnimation on opacity { to: 1; duration: 600; easing.type: Easing.OutCubic }

            // ===================== Home =====================
            PageHost {
                pageIndex: 0

                Column {
                    width: parent.width
                    spacing: 18

                    // Banner with a slow zoom
                    Item {
                        width: parent.width
                        height: Math.round(width / 4.4)
                        Item {
                            id: bannerSrc
                            anchors.fill: parent
                            visible: false
                            clip: true
                            layer.enabled: true
                            Image {
                                anchors.fill: parent
                                source: imagesDir + '/assets/justice_rpc_banner_wide.png'
                                fillMode: Image.PreserveAspectCrop
                                verticalAlignment: Image.AlignBottom
                                transformOrigin: Item.BottomRight
                                mipmap: true
                                SequentialAnimation on scale {
                                    loops: Animation.Infinite
                                    NumberAnimation { from: 1.0; to: 1.08; duration: 14000; easing.type: Easing.InOutSine }
                                    NumberAnimation { from: 1.08; to: 1.0; duration: 14000; easing.type: Easing.InOutSine }
                                }
                            }
                        }
                        Rectangle { id: bannerMask; anchors.fill: parent; radius: 20; visible: false; layer.enabled: true }
                        MultiEffect {
                            anchors.fill: parent
                            source: bannerSrc
                            maskEnabled: true
                            maskSource: bannerMask
                            maskThresholdMin: 0.5
                            maskSpreadAtMin: 1.0
                        }
                    }

                    // Quick Connect: shows the code to type in Jellyfin
                    Item {
                        width: parent.width
                        height: backend.quickConnectCode ? qcCard.height : 0
                        opacity: backend.quickConnectCode ? 1 : 0
                        visible: height > 0
                        clip: true
                        Behavior on height { NumberAnimation { duration: 380; easing.type: Easing.OutCubic } }
                        Behavior on opacity { NumberAnimation { duration: 300 } }
                        Card {
                            id: qcCard
                            title: 'Quick Connect'
                            isNew: false
                            subtitle: 'In Jellyfin, open your profile, then Quick Connect, and enter this code.'
                            Row {
                                x: 8
                                spacing: 22
                                Text {
                                    text: backend.quickConnectCode
                                    color: theme.gold
                                    font.pixelSize: 40
                                    font.bold: true
                                    font.letterSpacing: 8
                                    anchors.verticalCenter: parent.verticalCenter
                                }
                                GoldButton {
                                    visible: backend.quickConnectUrl !== ''
                                    icon: ''
                                    text: 'Open Jellyfin'
                                    anchors.verticalCenter: parent.verticalCenter
                                    onClicked: backend.openUrl(backend.quickConnectUrl)
                                }
                                Text {
                                    text: 'Waiting for approval…'
                                    color: theme.muted
                                    font.pixelSize: 13
                                    anchors.verticalCenter: parent.verticalCenter
                                }
                            }
                            Item { width: 1; height: 6 }
                        }
                    }

                    Row {
                        width: parent.width
                        spacing: 18

                        Card {
                            width: (parent.width - 18) * 0.42
                            height: 300
                            title: 'Connection'

                            Item { width: 1; height: 4 }
                            Repeater {
                                model: ['Discord', 'Jellyfin', 'TMDB']
                                delegate: Item {
                                    id: svc
                                    required property int index
                                    required property string modelData
                                    readonly property bool ok: backend.services[modelData.toLowerCase()] === true
                                    width: parent.width
                                    height: 34
                                    opacity: 0.4
                                    onOkChanged: svcAnim.restart()
                                    SequentialAnimation {
                                        id: svcAnim
                                        PauseAnimation { duration: svc.index * 160 }
                                        ParallelAnimation {
                                            NumberAnimation { target: svc; property: 'opacity'; to: svc.ok ? 1 : 0.4; duration: 260 }
                                            NumberAnimation { target: check; property: 'scale'; from: 0.2; to: 1; duration: 420; easing.type: Easing.OutBack; easing.overshoot: 3 }
                                        }
                                    }
                                    Row {
                                        x: 8
                                        spacing: 12
                                        anchors.verticalCenter: parent.verticalCenter
                                        Rectangle {
                                            id: check
                                            width: 22
                                            height: 22
                                            radius: 11
                                            color: svc.ok ? Qt.rgba(0.44, 0.81, 0.5, 0.18) : theme.input
                                            Text {
                                                anchors.centerIn: parent
                                                text: svc.ok ? '' : ''
                                                font.family: theme.icons
                                                font.pixelSize: 11
                                                color: svc.ok ? theme.green : theme.dim
                                            }
                                        }
                                        Text {
                                            text: svc.modelData === 'Jellyfin' && bridge.connected
                                                  ? 'Jellyfin  ·  ' + win.serverName
                                                  : svc.modelData === 'TMDB' && !win.cfg.TMDB_API_KEY
                                                    ? 'TMDB  ·  optional' : svc.modelData
                                            color: theme.text
                                            font.pixelSize: 14
                                            anchors.verticalCenter: parent.verticalCenter
                                        }
                                    }
                                }
                            }
                            Item { width: 1; height: 10 }
                            GoldButton {
                                x: 8
                                width: parent.width - 16
                                outline: win.connState > 0
                                icon: win.connState > 0 ? '' : ''
                                text: ['Connect', 'Cancel', 'Disconnect'][win.connState]
                                onClicked: win.connectOrDisconnect()
                            }
                            Text {
                                x: 8
                                width: parent.width - 16
                                topPadding: 8
                                visible: !win.cfg.JELLYFIN_HOST
                                text: 'Add your server in Settings first.'
                                color: theme.muted
                                font.pixelSize: 12
                                horizontalAlignment: Text.AlignHCenter
                            }
                        }

                        Card {
                            id: nowCard
                            width: (parent.width - 18) * 0.58
                            height: 300
                            title: 'Now Playing'
                            LiveTag {
                                parent: nowCard
                                anchors.right: parent.right
                                anchors.rightMargin: 18
                                y: 14
                            }

                            Item {
                                width: parent.width
                                height: 230

                                Column {
                                    anchors.centerIn: parent
                                    spacing: 10
                                    opacity: win.connState === 2 || win.live ? 0 : 1
                                    Behavior on opacity { NumberAnimation { duration: 250 } }
                                    Text {
                                        anchors.horizontalCenter: parent.horizontalCenter
                                        text: ''
                                        font.family: theme.icons
                                        font.pixelSize: 34
                                        color: theme.dim
                                    }
                                    Text {
                                        anchors.horizontalCenter: parent.horizontalCenter
                                        text: 'Connect to see your Discord status here'
                                        color: theme.muted
                                        font.pixelSize: 13
                                    }
                                }

                                DiscordPreview {
                                    anchors.horizontalCenter: parent.horizontalCenter
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: Math.min(380, parent.width - 16)
                                    opacity: win.connState === 2 || win.live ? 1 : 0
                                    scale: win.connState === 2 || win.live ? 1 : 0.92
                                    Behavior on opacity { NumberAnimation { duration: 400; easing.type: Easing.OutCubic } }
                                    Behavior on scale { NumberAnimation { duration: 500; easing.type: Easing.OutBack; easing.overshoot: 1.6 } }
                                }
                            }
                        }
                    }

                    // Console: what the app is doing
                    Card {
                        id: consoleCard
                        title: 'Console'
                        Text {
                            parent: consoleCard
                            anchors.right: parent.right
                            anchors.rightMargin: 20
                            y: 15
                            text: 'Clear'
                            color: clearMouse.containsMouse ? theme.gold : theme.muted
                            font.pixelSize: 12
                            font.weight: Font.DemiBold
                            MouseArea {
                                id: clearMouse
                                anchors.fill: parent
                                anchors.margins: -6
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: backend.clearLog()
                            }
                        }
                        Rectangle {
                            x: 8
                            width: parent.width - 16
                            height: 190
                            radius: 12
                            color: '#110d0a'
                            border.color: theme.line
                            Flickable {
                                id: logFlick
                                anchors.fill: parent
                                anchors.margins: 12
                                clip: true
                                contentWidth: width
                                contentHeight: logText.height
                                boundsBehavior: Flickable.StopAtBounds
                                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                                TextEdit {
                                    id: logText
                                    width: logFlick.width - 10
                                    readOnly: true
                                    selectByMouse: true
                                    textFormat: TextEdit.RichText
                                    wrapMode: TextEdit.Wrap
                                    color: theme.text
                                    selectionColor: theme.goldDark
                                    font.family: 'Consolas'
                                    font.pixelSize: 12
                                    text: backend.logHtml
                                    onLinkActivated: link => backend.openUrl(link)
                                    onTextChanged: Qt.callLater(() => logFlick.contentY = Math.max(0, logFlick.contentHeight - logFlick.height))
                                    HoverHandler {
                                        cursorShape: logText.hoveredLink ? Qt.PointingHandCursor : Qt.IBeamCursor
                                    }
                                }
                            }
                        }
                        Item { width: 1; height: 6 }
                    }
                }
            }

            // ===================== Discord =====================
            PageHost {
                pageIndex: 1

                Row {
                    width: parent.width
                    spacing: 22

                    Column {
                        width: parent.width - 402
                        spacing: 18

                        Card {
                            title: 'Activity'
                            SettingRow {
                                title: 'Show Client Name'
                                desc: 'Adds "with Odin" (or your app) to the activity.'
                                isNew: true
                                checked: win.cfg.SHOW_CLIENT_NAME === true
                                onToggled: win.flip('SHOW_CLIENT_NAME')
                            }
                            SettingRow {
                                title: 'Show Server Name'
                                desc: 'Uses your server name (' + win.serverName + ') instead of "Jellyfin".'
                                checked: win.cfg.SHOW_SERVER_NAME === true
                                onToggled: win.flip('SHOW_SERVER_NAME')
                            }
                            SettingRow {
                                title: 'Hide Media Title'
                                desc: 'Keeps what you are watching private.'
                                checked: win.cfg.HIDE_MEDIA_TITLE === true
                                onToggled: win.flip('HIDE_MEDIA_TITLE')
                            }
                            SettingRow {
                                title: 'Prefer Artist in Music Status'
                                desc: 'Shows the artist (and album) instead of the track name.'
                                checked: win.cfg.ARTIST_IN_STATUS === true
                                onToggled: win.flip('ARTIST_IN_STATUS')
                            }
                        }

                        Card {
                            title: 'Small Logo'
                            SettingRow {
                                title: 'Show Small Logo'
                                desc: 'The small round logo on the poster.'
                                checked: win.cfg.SHOW_JELLYFIN_LOGO === true
                                onToggled: win.flip('SHOW_JELLYFIN_LOGO')
                            }
                            SettingRow {
                                title: 'Use Client Logo Instead'
                                desc: 'Replaces the Jellyfin logo with your app logo.'
                                isNew: true
                                checked: win.cfg.SHOW_CLIENT_LOGO === true
                                onToggled: win.flip('SHOW_CLIENT_LOGO')
                            }
                        }

                        Card {
                            title: 'Review Buttons'
                            isNew: true
                            subtitle: 'Pick up to 2 sites. Each button opens the page of the movie or show.'
                            Flow {
                                x: 8
                                width: parent.width - 16
                                spacing: 8
                                Repeater {
                                    model: win.reviewSites
                                    delegate: Chip {
                                        required property var modelData
                                        text: modelData.name
                                        selected: win.reviewSel.indexOf(modelData.key) >= 0
                                        onClicked: win.toggleReview(modelData.key)
                                    }
                                }
                            }
                            Item { width: 1; height: 6 }
                            Text {
                                id: limitHint
                                x: 10
                                text: win.reviewSel.length + ' / 2 selected'
                                color: theme.muted
                                font.pixelSize: 12
                                transform: Translate { id: shakeT }
                                SequentialAnimation {
                                    id: limitShake
                                    ColorAnimation { target: limitHint; property: 'color'; to: theme.red; duration: 80 }
                                    NumberAnimation { target: shakeT; property: 'x'; to: -8; duration: 50 }
                                    NumberAnimation { target: shakeT; property: 'x'; to: 8; duration: 70 }
                                    NumberAnimation { target: shakeT; property: 'x'; to: -6; duration: 70 }
                                    NumberAnimation { target: shakeT; property: 'x'; to: 5; duration: 70 }
                                    NumberAnimation { target: shakeT; property: 'x'; to: 0; duration: 60 }
                                    PauseAnimation { duration: 500 }
                                    ColorAnimation { target: limitHint; property: 'color'; to: theme.muted; duration: 400 }
                                }
                            }
                            SettingRow {
                                title: 'Prefer IMDb External Links'
                                desc: 'Uses IMDb for the title links when available.'
                                checked: win.cfg.IMDB_EXTERNAL_LINKS === true
                                onToggled: win.flip('IMDB_EXTERNAL_LINKS')
                            }
                        }
                    }

                    Column {
                        width: 380
                        spacing: 10
                        Row {
                            spacing: 10
                            Text {
                                text: 'LIVE PREVIEW'
                                color: theme.gold
                                font.pixelSize: 12
                                font.bold: true
                                font.letterSpacing: 1.4
                                anchors.verticalCenter: parent.verticalCenter
                            }
                            LiveTag { anchors.verticalCenter: parent.verticalCenter }
                        }
                        DiscordPreview { width: 380 }
                        Text {
                            width: 380
                            text: 'This is how your activity looks on your Discord profile.'
                            color: theme.dim
                            font.pixelSize: 12
                            wrapMode: Text.WordWrap
                        }
                    }
                }
            }

            // ===================== Artwork =====================
            PageHost {
                pageIndex: 2

                Column {
                width: parent.width
                spacing: 18

                Card {
                    id: compareCard
                    title: 'Which Poster?'
                    subtitle: 'Search any movie or show to compare its 3 posters. The golden one is shown on Discord.'
                    LiveTag {
                        parent: compareCard
                        visible: !win.comparing
                        anchors.right: parent.right
                        anchors.rightMargin: 18
                        y: 14
                    }
                    Item { width: 1; height: 4 }

                    // Search field + clear button
                    Row {
                        x: 8
                        width: parent.width - 16
                        spacing: 10
                        Field {
                            id: posterSearch
                            width: parent.width - (win.comparing ? 160 : 0)
                            placeholder: 'Search a movie or show, e.g. Dune'
                            Behavior on width { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
                            onTextChanged: searchDelay.restart()
                            onAccepted: { searchDelay.stop(); bridge.search(posterSearch.text) }
                            Timer {
                                id: searchDelay
                                interval: 450
                                onTriggered: bridge.search(posterSearch.text)
                            }
                        }
                        GoldButton {
                            visible: win.comparing
                            width: 150
                            outline: true
                            icon: '\uE711'
                            text: win.live ? 'Now Playing' : 'Back to Example'
                            onClicked: { posterSearch.text = ''; bridge.search(''); bridge.clearComparison() }
                        }
                    }

                    // Search results
                    Item {
                        width: parent.width
                        height: resultsCol.height
                        clip: true
                        Behavior on height { NumberAnimation { duration: 280; easing.type: Easing.OutCubic } }
                        Column {
                            id: resultsCol
                            x: 8
                            y: 8
                            width: parent.width - 16
                            spacing: 6
                            Repeater {
                                model: bridge.searchResults
                                delegate: Rectangle {
                                    id: resultRow
                                    required property var modelData
                                    required property int index
                                    width: resultsCol.width
                                    height: 66
                                    radius: 12
                                    color: resultMouse.containsMouse ? theme.selected : theme.input
                                    border.color: resultMouse.containsMouse ? theme.goldDark : theme.line
                                    Behavior on color { ColorAnimation { duration: 150 } }
                                    opacity: 0
                                    Component.onCompleted: appear.start()
                                    transform: Translate { id: resultShift; y: 10 }
                                    ParallelAnimation {
                                        id: appear
                                        SequentialAnimation {
                                            PauseAnimation { duration: resultRow.index * 50 }
                                            ParallelAnimation {
                                                NumberAnimation { target: resultRow; property: 'opacity'; to: 1; duration: 250 }
                                                NumberAnimation { target: resultShift; property: 'y'; to: 0; duration: 300; easing.type: Easing.OutCubic }
                                            }
                                        }
                                    }
                                    Row {
                                        x: 8
                                        anchors.verticalCenter: parent.verticalCenter
                                        spacing: 14
                                        RoundImage {
                                            width: 36
                                            height: 54
                                            radius: 6
                                            source: resultRow.modelData.thumb
                                        }
                                        Column {
                                            anchors.verticalCenter: parent.verticalCenter
                                            spacing: 2
                                            Text {
                                                text: resultRow.modelData.title
                                                color: theme.text
                                                font.pixelSize: 14
                                                font.weight: Font.DemiBold
                                            }
                                            Text {
                                                text: [resultRow.modelData.year, resultRow.modelData.kind].filter(x => x).join('  ·  ')
                                                color: theme.muted
                                                font.pixelSize: 12
                                            }
                                        }
                                    }
                                    Text {
                                        anchors.right: parent.right
                                        anchors.rightMargin: 16
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: '\uE76C'
                                        font.family: theme.icons
                                        font.pixelSize: 12
                                        color: resultMouse.containsMouse ? theme.gold : theme.dim
                                    }
                                    MouseArea {
                                        id: resultMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: bridge.compare(resultRow.modelData)
                                    }
                                }
                            }
                        }
                    }

                    // What is being compared
                    Item { width: 1; height: 10 }
                    Text {
                        x: 10
                        width: parent.width - 20
                        horizontalAlignment: Text.AlignHCenter
                        text: win.comparing
                              ? bridge.comparison.title + (bridge.comparison.year ? '  (' + bridge.comparison.year + ')' : '')
                              : (win.live ? win.np.title : 'You Can See Everything')
                        color: theme.text
                        font.pixelSize: 20
                        font.bold: true
                        elide: Text.ElideRight
                    }
                    Item { width: 1; height: 14 }
                    Row {
                        anchors.horizontalCenter: parent.horizontalCenter
                        spacing: 48
                        PosterOption {
                            key: 'jellyfin'
                            title: 'Jellyfin'
                            loading: win.comparisonLoading
                            caption: win.comparing && !win.compareOptions().inLibrary
                                     ? 'Not in your Jellyfin library.'
                                     : win.compareOptions().jfPublic
                                       ? 'Default. The poster from your server.'
                                       : 'Default, but your server is not public (HTTPS), so Discord cannot load it.'
                            source: win.compareOptions().jellyfin
                        }
                        PosterOption {
                            key: 'tmdb'
                            title: 'TMDB'
                            loading: win.comparisonLoading
                            caption: (win.comparing || win.live) && !win.compareOptions().hasTmdbKey
                                     ? 'Needs a TMDB API key (see TMDB below).'
                                     : 'From TMDB, in your language. Used if Jellyfin is not reachable.'
                            source: win.compareOptions().tmdb
                        }
                        PosterOption {
                            key: 'custom'
                            title: 'Custom'
                            loading: win.comparisonLoading
                            caption: (win.comparing || win.live) && !win.compareOptions().custom
                                     ? 'No custom poster for this title.'
                                     : 'From your custom poster URL.'
                            source: win.compareOptions().custom
                        }
                    }
                }

                Columns {
                    Card {
                        title: 'Custom Posters'
                        isNew: true
                        SettingRow {
                            title: 'Use Custom Posters'
                            desc: 'Posters from a custom URL, based on the IMDb ID.'
                            checked: win.customPosters
                            onToggled: backend.set('CUSTOM_POSTER_URL', win.customPosters ? '' : backend.defaultPosterUrl)
                        }
                        Item {
                            width: parent.width
                            height: win.customPosters ? customBox.height + 8 : 0
                            clip: true
                            opacity: win.customPosters ? 1 : 0
                            Behavior on height { NumberAnimation { duration: 320; easing.type: Easing.OutCubic } }
                            Behavior on opacity { NumberAnimation { duration: 240 } }
                            Row {
                                id: customBox
                                x: 14
                                y: 4
                                width: parent.width - 28
                                spacing: 16
                                RoundImage {
                                    width: 84
                                    height: 126
                                    radius: 10
                                    source: Qt.resolvedUrl('assets/poster.png')
                                }
                                Field {
                                    width: parent.width - 100
                                    label: 'Poster URL'
                                    text: win.cfg.CUSTOM_POSTER_URL
                                    placeholder: 'https://…/{imdb_id}.jpg'
                                    onEditingFinished: backend.set('CUSTOM_POSTER_URL', text.trim() || backend.defaultPosterUrl)
                                }
                            }
                        }
                    }

                    Card {
                        title: 'Posters'
                        SettingRow {
                            title: 'Always Use TMDB'
                            desc: 'TMDB first, even when Jellyfin has artwork.'
                            checked: win.cfg.ALWAYS_USE_TMDB === true
                            onToggled: win.flip('ALWAYS_USE_TMDB')
                        }
                        SettingRow {
                            title: 'Prefer Season Posters'
                            desc: 'Season posters instead of series posters.'
                            checked: win.cfg.SEASON_OVER_SERIES === true
                            onToggled: win.flip('SEASON_OVER_SERIES')
                        }
                        SettingRow {
                            title: 'Prefer Textless Posters'
                            desc: 'Posters without the title written on them.'
                            checked: win.cfg.TEXTLESS_POSTERS === true
                            onToggled: win.flip('TEXTLESS_POSTERS')
                        }
                    }

                    rightCards: [
                        Card {
                            title: 'TMDB'
                            subtitle: 'Optional. Used for posters when Jellyfin artwork is not reachable.'
                            Item { width: 1; height: 2 }
                            Column {
                                x: 8
                                width: parent.width - 16
                                spacing: 14
                                Field {
                                    label: 'API Key'
                                    placeholder: 'Leave blank to disable'
                                    secret: true
                                    text: win.cfg.TMDB_API_KEY
                                    onEditingFinished: backend.set('TMDB_API_KEY', text)
                                }
                                Field {
                                    label: 'Languages'
                                    placeholder: 'e.g., en, fr'
                                    text: win.cfg.TMDB_LANGUAGES
                                    onEditingFinished: backend.set('TMDB_LANGUAGES', text)
                                }
                            }
                            Item { width: 1; height: 6 }
                        },
                        Card {
                            title: 'Album Covers'
                            SettingRow {
                                title: 'Search MusicBrainz'
                                desc: 'Finds covers by artist and album when IDs are missing.'
                                checked: win.cfg.SEARCH_MUSICBRAINZ === true
                                onToggled: win.flip('SEARCH_MUSICBRAINZ')
                            }
                            SettingRow {
                                title: 'Always Use Cover Art Archive'
                                desc: 'Cover Art Archive first, even when Jellyfin has a cover.'
                                checked: win.cfg.ALWAYS_USE_COVERART === true
                                onToggled: win.flip('ALWAYS_USE_COVERART')
                            }
                            SettingRow {
                                title: 'Prefer Release Covers'
                                desc: 'Release artwork instead of release group artwork.'
                                checked: win.cfg.RELEASE_OVER_GROUP === true
                                onToggled: win.flip('RELEASE_OVER_GROUP')
                            }
                        }
                    ]
                }
                }
            }

            // ===================== Filters =====================
            PageHost {
                pageIndex: 3

                Column {
                    width: parent.width
                    spacing: 18

                    Card {
                        title: 'Media Types'
                        subtitle: 'What appears on Discord. Click to turn a type on or off.'
                        Row {
                            id: tiles
                            x: 8
                            width: parent.width - 16
                            spacing: 14
                            Repeater {
                                model: [
                                    { key: 'Movies', name: 'Movies', icon: '' },
                                    { key: 'Shows', name: 'Shows', icon: '' },
                                    { key: 'Music', name: 'Music', icon: '' },
                                    { key: 'LiveTV', name: 'Live TV', icon: '' }
                                ]
                                delegate: MediaTile {
                                    required property var modelData
                                    width: (tiles.width - 42) / 4
                                    title: modelData.name
                                    icon: modelData.icon
                                    checked: win.cfg.MEDIA_TYPES.indexOf(modelData.key) >= 0
                                    onToggled: win.toggleMediaType(modelData.key)
                                }
                            }
                        }
                        Item { width: 1; height: 8 }
                    }

                    Columns {
                        Card {
                            title: 'Libraries'
                            subtitle: win.cfg.LIBRARY_FILTER_MODE === 'Denylist'
                                      ? 'Selected libraries are hidden from Discord.'
                                      : 'Only selected libraries are shown on Discord.'
                            Segmented {
                                x: 8
                                options: ['Denylist', 'Allowlist']
                                current: win.cfg.LIBRARY_FILTER_MODE === 'Allowlist' ? 1 : 0
                                onPicked: index => backend.set('LIBRARY_FILTER_MODE', ['Denylist', 'Allowlist'][index])
                            }
                            Item { width: 1; height: 8 }
                            Flow {
                                x: 8
                                width: parent.width - 16
                                spacing: 8
                                Repeater {
                                    model: backend.libraries
                                    delegate: Chip {
                                        required property var modelData
                                        text: modelData.name
                                        selected: win.cfg.SELECTED_LIBRARIES.indexOf(modelData.id) >= 0
                                        onClicked: backend.set('SELECTED_LIBRARIES', win.toggleIn(win.cfg.SELECTED_LIBRARIES, modelData.id))
                                    }
                                }
                            }
                            Row {
                                x: 10
                                spacing: 14
                                visible: backend.libraries.length === 0
                                height: visible ? 36 : 0
                                Text {
                                    anchors.verticalCenter: parent.verticalCenter
                                    color: backend.librariesState === 'error' ? theme.red : theme.muted
                                    font.pixelSize: 13
                                    text: ({
                                        loading: 'Loading your libraries…',
                                        missing: 'Sign in to your server (Settings) to pick libraries.',
                                        nouser: 'Your user was not found on the server.',
                                        empty: 'No libraries found.',
                                        error: 'Could not load your libraries.'
                                    })[backend.librariesState] || 'Your libraries will appear here.'
                                }
                                Text {
                                    anchors.verticalCenter: parent.verticalCenter
                                    visible: backend.librariesState !== 'loading'
                                    text: 'Retry'
                                    color: retryMouse.containsMouse ? theme.goldLight : theme.gold
                                    font.pixelSize: 13
                                    font.weight: Font.DemiBold
                                    MouseArea {
                                        id: retryMouse
                                        anchors.fill: parent
                                        anchors.margins: -6
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: backend.loadLibraries()
                                    }
                                }
                            }
                            Item { width: 1; height: 6 }
                        }

                        rightCards: [
                            Card {
                                title: 'Tags'
                                subtitle: win.cfg.TAG_FILTER_MODE === 'Denylist'
                                          ? 'Media with these tags are hidden from Discord.'
                                          : 'Only media with these tags are shown on Discord.'
                                Segmented {
                                    x: 8
                                    options: ['Denylist', 'Allowlist']
                                    current: win.cfg.TAG_FILTER_MODE === 'Allowlist' ? 1 : 0
                                    onPicked: index => backend.set('TAG_FILTER_MODE', ['Denylist', 'Allowlist'][index])
                                }
                                Item { width: 1; height: 8 }
                                Flow {
                                    x: 8
                                    width: parent.width - 16
                                    spacing: 8
                                    Repeater {
                                        model: win.cfg.SELECTED_TAGS
                                        delegate: Chip {
                                            required property string modelData
                                            text: modelData
                                            removable: true
                                            onClicked: backend.set('SELECTED_TAGS', win.toggleIn(win.cfg.SELECTED_TAGS, modelData))
                                        }
                                    }
                                }
                                Item { width: 1; height: 8 }
                                Field {
                                    id: tagField
                                    x: 8
                                    width: parent.width - 16
                                    placeholder: 'Add a tag and press Enter'
                                    onAccepted: {
                                        const t = tagField.text.trim()
                                        if (t && win.cfg.SELECTED_TAGS.indexOf(t) < 0) backend.set('SELECTED_TAGS', win.cfg.SELECTED_TAGS.concat([t]))
                                        tagField.text = ''
                                    }
                                }
                                Item { width: 1; height: 6 }
                            }
                        ]
                    }
                }
            }

            // ===================== Settings =====================
            PageHost {
                pageIndex: 4

                Columns {
                    Card {
                        title: 'Jellyfin Server'
                        subtitle: backend.connected
                                  ? (bridge.connected ? 'Connected to ' + win.serverName + '. ' : '') + 'Disconnect to edit.'
                                  : 'Sign in with Quick Connect, or paste an API key.'
                        Item { width: 1; height: 2 }
                        Column {
                            x: 8
                            width: parent.width - 16
                            spacing: 14
                            Field {
                                label: 'Server Address'
                                placeholder: 'https://jellyfin.example.com'
                                readOnly: backend.connected
                                text: win.cfg.JELLYFIN_HOST
                                onEditingFinished: backend.set('JELLYFIN_HOST', text)
                            }
                            Field {
                                label: 'Username'
                                placeholder: 'Filled in by Quick Connect'
                                readOnly: backend.connected
                                text: win.cfg.JELLYFIN_USERNAME
                                onEditingFinished: backend.set('JELLYFIN_USERNAME', text)
                            }
                            Field {
                                label: 'API Key'
                                placeholder: 'Filled in by Quick Connect'
                                secret: true
                                readOnly: backend.connected
                                text: win.cfg.JELLYFIN_API_KEY
                                onEditingFinished: backend.set('JELLYFIN_API_KEY', text)
                            }
                            Row {
                                width: parent.width
                                spacing: 10
                                GoldButton {
                                    width: (parent.width - 10) / 2
                                    icon: '\uE8D7'
                                    text: 'Quick Connect'
                                    onClicked: { win.commitFields(); backend.quickConnect(); win.page = 0 }
                                }
                                GoldButton {
                                    width: (parent.width - 10) / 2
                                    outline: true
                                    icon: win.connState > 0 ? '\uE711' : '\uE768'
                                    text: ['Connect', 'Cancel', 'Disconnect'][win.connState]
                                    onClicked: win.connectOrDisconnect()
                                }
                            }
                        }
                        Item { width: 1; height: 8 }
                    }

                    Card {
                        title: 'System'
                        SettingRow {
                            title: 'Open on Startup'
                            desc: 'Launches Justice RPC when you log in.'
                            checked: win.cfg.OPEN_ON_STARTUP === true
                            onToggled: win.flip('OPEN_ON_STARTUP')
                        }
                        SettingRow {
                            title: 'Start Minimized'
                            desc: 'Starts hidden in the system tray.'
                            checked: win.cfg.START_MINIMIZED === true
                            onToggled: win.flip('START_MINIMIZED')
                        }
                        SettingRow {
                            title: 'Close Button Minimizes to Tray'
                            desc: 'Keeps Justice RPC running when the window is closed.'
                            checked: win.cfg.MINIMIZE_ON_CLOSE === true
                            enabled: backend.trayAvailable
                            opacity: enabled ? 1 : 0.45
                            onToggled: win.flip('MINIMIZE_ON_CLOSE')
                        }
                    }

                    rightCards: [
                        Card {
                            title: 'Advanced'
                            Stepper {
                                title: 'Polling Rate'
                                desc: 'How often Jellyfin is checked.'
                                value: win.cfg.POLLING_RATE
                                minimum: 1
                                maximum: 60
                                onChanged: v => backend.set('POLLING_RATE', v)
                            }
                            Stepper {
                                title: 'Seek Threshold'
                                desc: 'Jump needed to resync the timer.'
                                value: win.cfg.SEEK_THRESHOLD
                                minimum: 1
                                maximum: 120
                                onChanged: v => backend.set('SEEK_THRESHOLD', v)
                            }
                            Stepper {
                                title: 'Paused Timeout'
                                desc: 'Clears the activity after a pause.'
                                value: win.cfg.PAUSED_TIMEOUT
                                step: 30
                                maximum: 3600
                                onChanged: v => backend.set('PAUSED_TIMEOUT', v)
                            }
                            Item { width: 1; height: 6 }
                            Text {
                                x: 14
                                text: 'Console Log Level'
                                color: theme.text
                                font.pixelSize: 14
                                font.weight: Font.DemiBold
                            }
                            Item { width: 1; height: 4 }
                            Segmented {
                                x: 10
                                options: ['Debug', 'Verbose', 'Info', 'Warning', 'Error']
                                current: Math.max(0, win.logLevels.indexOf(win.cfg.LOG_LEVEL))
                                onPicked: index => backend.set('LOG_LEVEL', win.logLevels[index])
                            }
                            Item { width: 1; height: 8 }
                        },
                        Card {
                            title: 'Files & Updates'
                            Item { width: 1; height: 2 }
                            Row {
                                x: 8
                                spacing: 10
                                GoldButton { outline: true; icon: '\uE8A5'; text: 'Open Config'; onClicked: backend.openConfig() }
                                GoldButton { outline: true; icon: '\uE9F9'; text: 'Open Log'; onClicked: backend.openLog() }
                            }
                            Item { width: 1; height: 10 }
                            Row {
                                x: 8
                                spacing: 14
                                GoldButton {
                                    readonly property string st: backend.updateState
                                    readonly property bool busy: st === 'downloading' || st === 'installing'
                                    readonly property bool hasUpdate: st === 'available' || st === 'install_failed'
                                    opacity: busy ? 0.75 : 1
                                    icon: hasUpdate || busy ? '\uE896' : '\uE895'
                                    text: st === 'downloading' ? 'Downloading… ' + Math.round(backend.updateProgress * 100) + '%'
                                          : st === 'installing' ? 'Restarting…'
                                          : st === 'install_failed' ? 'Try Again'
                                          : st === 'available' ? (backend.canSelfUpdate ? 'Install ' : 'Download ') + backend.updateVersion
                                          : 'Check for Updates'
                                    onClicked: {
                                        if (busy) return
                                        if (hasUpdate) backend.installUpdate()
                                        else backend.checkUpdates()
                                    }
                                }
                                Text {
                                    text: 'Version ' + backend.version + ({
                                        checking: '  ·  Checking…',
                                        latest: '  ·  Up to date',
                                        failed: '  ·  Could not check',
                                        available: '  ·  Update available',
                                        downloading: '  ·  Downloading the update',
                                        installing: '  ·  Justice RPC will reopen by itself',
                                        install_failed: '  ·  Update failed (see Console)'
                                    }[backend.updateState] || '')
                                    color: backend.updateState === 'install_failed' ? theme.red
                                           : backend.updateState === 'latest' || backend.updateState === 'failed' || backend.updateState === '' ? theme.muted : theme.gold
                                    font.pixelSize: 13
                                    anchors.verticalCenter: parent.verticalCenter
                                }
                            }
                            // Download progress
                            Item {
                                x: 8
                                width: parent.width - 16
                                height: backend.updateState === 'downloading' || backend.updateState === 'installing' ? 22 : 0
                                clip: true
                                Behavior on height { NumberAnimation { duration: 260; easing.type: Easing.OutCubic } }
                                Rectangle {
                                    y: 14
                                    width: parent.width
                                    height: 6
                                    radius: 3
                                    color: theme.input
                                    Rectangle {
                                        width: parent.width * backend.updateProgress
                                        height: parent.height
                                        radius: 3
                                        color: theme.gold
                                        Behavior on width { NumberAnimation { duration: 200 } }
                                    }
                                }
                            }
                            Text {
                                x: 10
                                topPadding: 8
                                visible: backend.updateState === 'available'
                                text: "See what's new"
                                color: newsMouse.containsMouse ? theme.goldLight : theme.gold
                                font.pixelSize: 13
                                font.underline: newsMouse.containsMouse
                                MouseArea {
                                    id: newsMouse
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: backend.openReleases()
                                }
                            }
                            Item { width: 1; height: 8 }
                        }
                    ]
                }
            }
        }
    }

    // =====================================================================
    // Top bar (floats above the scene): logo, liquid glass tabs, status
    // =====================================================================
    Item {
        id: topBar
        anchors.left: parent.left
        anchors.right: parent.right
        height: 96

        Row {
            x: 28
            anchors.verticalCenter: parent.verticalCenter
            spacing: 10
            Image {
                source: imagesDir + '/icons/icon.png'
                width: 36
                height: 36
                mipmap: true
                anchors.verticalCenter: parent.verticalCenter
            }
            Text {
                text: 'JUSTICE RPC'
                color: theme.gold
                font.family: theme.title
                font.pixelSize: 19
                font.bold: true
                anchors.verticalCenter: parent.verticalCenter
            }
        }

        // Tab bar
        Glass {
            id: tabBar
            anchors.centerIn: parent
            width: tabRow.width + 12
            height: 54

            // The selected "drop": slides and stretches like liquid
            Item {
                id: drop
                readonly property Item current: tabRep.count > 0 ? tabRep.itemAt(win.page) : null
                property real stretch: 1
                x: current ? current.x + 6 : 6
                y: 6
                width: current ? current.width : 0
                height: 42
                Behavior on x { NumberAnimation { duration: 520; easing.type: Easing.OutBack; easing.overshoot: 1.1 } }
                Behavior on width { NumberAnimation { duration: 520; easing.type: Easing.OutCubic } }
                transform: Scale {
                    origin.x: drop.width / 2
                    origin.y: drop.height / 2
                    xScale: drop.stretch
                    yScale: 2 - drop.stretch
                }
                Connections {
                    target: win
                    function onPageChanged() { squish.restart() }
                }
                SequentialAnimation {
                    id: squish
                    NumberAnimation { target: drop; property: 'stretch'; to: 1.18; duration: 160; easing.type: Easing.OutQuad }
                    NumberAnimation { target: drop; property: 'stretch'; to: 1.0; duration: 700; easing.type: Easing.OutElastic; easing.amplitude: 1.0; easing.period: 0.4 }
                }

                Rectangle {
                    anchors.fill: parent
                    radius: height / 2
                    gradient: Gradient {
                        GradientStop { position: 0.0; color: Qt.rgba(1, 1, 1, 0.30) }
                        GradientStop { position: 0.5; color: Qt.rgba(1, 1, 1, 0.14) }
                        GradientStop { position: 1.0; color: Qt.rgba(1, 1, 1, 0.20) }
                    }
                    border.width: 1
                    border.color: Qt.rgba(1, 1, 1, 0.38)
                }
                // warm reflection at the bottom
                Rectangle {
                    x: parent.width * 0.2
                    width: parent.width * 0.6
                    height: 2
                    radius: 1
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: 2
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0.0; color: Qt.rgba(0.95, 0.78, 0.42, 0.0) }
                        GradientStop { position: 0.5; color: Qt.rgba(0.95, 0.78, 0.42, 0.8) }
                        GradientStop { position: 1.0; color: Qt.rgba(0.95, 0.78, 0.42, 0.0) }
                    }
                }
            }

            Row {
                id: tabRow
                x: 6
                y: 6
                Repeater {
                    id: tabRep
                    model: win.pages
                    delegate: Item {
                        id: tab
                        required property int index
                        required property var modelData
                        readonly property bool active: win.page === index
                        width: tabLabel.implicitWidth + 46
                        height: 42
                        scale: tabMouse.pressed ? 0.94 : tabMouse.containsMouse && !active ? 1.06 : 1
                        Behavior on scale { NumberAnimation { duration: 220; easing.type: Easing.OutBack; easing.overshoot: 2 } }
                        Text {
                            id: tabLabel
                            anchors.centerIn: parent
                            text: tab.modelData.title
                            font.pixelSize: 15
                            font.weight: tab.active ? Font.Bold : Font.DemiBold
                            color: tab.active ? '#ffffff' : tabMouse.containsMouse ? theme.text : Qt.rgba(0.94, 0.9, 0.84, 0.7)
                            Behavior on color { ColorAnimation { duration: 220 } }
                        }
                        MouseArea {
                            id: tabMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: { win.commitFields(); win.page = tab.index }
                        }
                    }
                }
            }
        }

        // Update available: opens the releases page
        Glass {
            id: updatePill
            visible: backend.updateState === 'available' || backend.updateState === 'downloading' || backend.updateState === 'installing'
            anchors.right: statusPill.left
            anchors.rightMargin: 10
            anchors.verticalCenter: parent.verticalCenter
            width: updateRow.width + 30
            height: 40
            scale: updateMouse.pressed ? 0.94 : updateMouse.containsMouse ? 1.05 : 1
            Behavior on scale { NumberAnimation { duration: 200; easing.type: Easing.OutBack; easing.overshoot: 2 } }
            Row {
                id: updateRow
                anchors.centerIn: parent
                spacing: 8
                Text {
                    text: ''
                    font.family: theme.icons
                    font.pixelSize: 13
                    color: theme.gold
                    anchors.verticalCenter: parent.verticalCenter
                }
                Text {
                    text: backend.updateState === 'downloading' ? 'Updating ' + Math.round(backend.updateProgress * 100) + '%'
                          : backend.updateState === 'installing' ? 'Restarting…' : 'Update ' + backend.updateVersion
                    color: theme.gold
                    font.pixelSize: 13
                    font.weight: Font.DemiBold
                    anchors.verticalCenter: parent.verticalCenter
                }
            }
            MouseArea {
                id: updateMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: { win.commitFields(); win.page = 4 }
            }
        }

        // Connection status with a pulsing dot
        Glass {
            id: statusPill
            anchors.right: parent.right
            anchors.rightMargin: 28
            anchors.verticalCenter: parent.verticalCenter
            width: statusRow.width + 30
            height: 40
            Row {
                id: statusRow
                anchors.centerIn: parent
                spacing: 10
                Item {
                    width: 10
                    height: 10
                    anchors.verticalCenter: parent.verticalCenter
                    Rectangle {
                        id: halo
                        anchors.centerIn: parent
                        width: 10
                        height: width
                        radius: width / 2
                        color: dot.color
                        opacity: 0
                    }
                    ParallelAnimation {
                        running: win.connState > 0
                        loops: Animation.Infinite
                        NumberAnimation { target: halo; property: 'width'; from: 10; to: 26; duration: 1500; easing.type: Easing.OutCubic }
                        NumberAnimation { target: halo; property: 'opacity'; from: 0.6; to: 0; duration: 1500 }
                    }
                    Rectangle {
                        id: dot
                        anchors.fill: parent
                        radius: 5
                        color: win.connState === 2 ? theme.green : win.connState === 1 ? theme.gold : theme.dim
                        Behavior on color { ColorAnimation { duration: 300 } }
                    }
                }
                Text {
                    text: backend.quickConnectCode ? 'Quick Connect…' : ['Disconnected', 'Connecting…', 'Connected'][win.connState]
                    color: theme.text
                    font.pixelSize: 13
                    font.weight: Font.DemiBold
                    anchors.verticalCenter: parent.verticalCenter
                }
            }
        }
    }
}
