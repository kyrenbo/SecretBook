import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: root
    width: 1060
    height: 660
    visible: true
    color: dark ? "#0e1116" : "#f4f6f8"
    font.family: "Segoe UI"

    property bool dark: true
    property string assetBase: "file:///" + assetDir.replace(/\\/g, "/") + "/"

    // 令牌（与 SDS 对齐的 QML 版）
    readonly property var tk: dark ? ({
        canvas:"#0e1116", surface:"#1a1d24", raised:"#20242d", border:"#2a303b",
        textPri:"#e6eaf0", textSec:"#c0c8d2", textMuted:"#8b95a3",
        accent:"#3aa564", accentSoft:"#1e3328", accentOn:"#08130c",
        success:"#48b873", warn:"#e09a3e", danger:"#e06058",
        warnSoft:"#332918", dangerSoft:"#371e1d", thBg:"#21262e"
    }) : ({
        canvas:"#f4f6f8", surface:"#ffffff", raised:"#ffffff", border:"#e3e8ee",
        textPri:"#1e2530", textSec:"#3d4756", textMuted:"#778392",
        accent:"#1e7a46", accentSoft:"#e2f1e8", accentOn:"#ffffff",
        success:"#1e7a46", warn:"#b45309", danger:"#c2352f",
        warnSoft:"#fdf0dd", dangerSoft:"#fce8e7", thBg:"#eef1f4"
    })

    ListModel {
        id: entries
        ListElement { name:"GitHub";     user:"kyrenbo"; letter:"G"; color:"#1e3328"; fg:"#48b873"; score:92; totp:"482 915"; tag:"2FA" }
        ListElement { name:"招商银行";    user:"ren01";   letter:"招"; color:"#1e3328"; fg:"#48b873"; score:88; totp:"703 122"; tag:"2FA" }
        ListElement { name:"QQ 邮箱";     user:"ren@qq";  letter:"Q"; color:"#332918"; fg:"#e09a3e"; score:61; totp:"";        tag:"12 天到期" }
        ListElement { name:"微博";        user:"@ren";    letter:"微"; color:"#371e1d"; fg:"#e06058"; score:34; totp:"";        tag:"弱密码 · 超龄" }
        ListElement { name:"Notion";     user:"ren@io";  letter:"N"; color:"#1e3328"; fg:"#48b873"; score:81; totp:"";        tag:"" }
    }

    Row {
        anchors.fill: parent

        // ══════ 左：图标导航轨 ══════
        Rectangle {
            width: 64; height: parent.height
            color: root.tk.surface
            Rectangle { width:1; height:parent.height; anchors.right:parent.right; color:root.tk.border }

            Column {
                anchors.fill: parent
                topPadding: 14
                spacing: 8

                Rectangle {  // logo
                    width: 36; height: 36; radius: 11
                    anchors.horizontalCenter: parent.horizontalCenter
                    gradient: Gradient {
                        GradientStop { position:0; color:"#3aa564" }
                        GradientStop { position:1; color:"#1e7a46" }
                    }
                    Text { anchors.centerIn: parent; text:"S"; color:"#08130c"; font.bold:true; font.pixelSize:15 }
                }
                Item { width:1; height:10 }

                Repeater {
                    model: [
                        { icon:"list.png",  on:true  },
                        { icon:"pulse.png", on:false },
                        { icon:"clock.png", on:false },
                        { icon:"gear.png",  on:false }
                    ]
                    delegate: Rectangle {
                        required property var modelData
                        width: 38; height: 38; radius: 10
                        anchors.horizontalCenter: parent.horizontalCenter
                        color: modelData.on ? root.tk.accentSoft : "transparent"
                        Image {
                            anchors.centerIn: parent
                            width: 18; height: 18
                            source: root.assetBase + modelData.icon
                            fillMode: Image.PreserveAspectFit
                            opacity: modelData.on ? 1 : 0.55
                        }
                    }
                }
            }
        }

        // ══════ 中：标题/搜索 + 卡片列表 ══════
        ColumnLayout {
            width: 520; height: parent.height
            spacing: 12

            RowLayout {
                Layout.fillWidth: true
                Layout.margins: 16
                spacing: 10
                Text { text:"全部密码"; color:root.tk.textPri; font.pixelSize:17; font.bold:true }
                Item { Layout.fillWidth:true }
                Rectangle {
                    width: 210; height: 36; radius: 10
                    color: root.tk.raised
                    border.color: root.tk.border; border.width: 1
                    Row {
                        anchors.fill: parent
                        leftPadding: 12; rightPadding: 12
                        spacing: 8
                        Image { width:15; height:15; anchors.verticalCenter:parent.verticalCenter
                                source: root.assetBase + "search.png"; opacity:.6 }
                        Text { anchors.verticalCenter:parent.verticalCenter
                               text:"搜索…"; color:root.tk.textMuted; font.pixelSize:12 }
                    }
                }
                Rectangle {
                    width: 84; height: 36; radius: 10
                    color: root.tk.accent
                    Text { anchors.centerIn:parent; text:"＋ 新增"; color:root.tk.accentOn
                           font.pixelSize:12; font.bold:true }
                }
            }

            ListView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.leftMargin: 16
                Layout.rightMargin: 16
                spacing: 8
                clip: true
                model: entries
                delegate: Rectangle {
                    width: ListView.view.width
                    height: 62
                    radius: 12
                    color: index === 1 ? root.tk.accentSoft : root.tk.surface
                    border.color: index === 1 ? root.tk.accent : root.tk.border
                    border.width: index === 1 ? 1.5 : 1
                    Row {
                        anchors.fill: parent
                        leftPadding: 14; rightPadding: 14
                        spacing: 12
                        Rectangle {  // 头像
                            width: 34; height: 34; radius: 10
                            anchors.verticalCenter: parent.verticalCenter
                            color: model.color
                            Text { anchors.centerIn:parent; text:letter; color:model.fg
                                   font.bold:true; font.pixelSize:14 }
                        }
                        Column {
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 2
                            Text { text:name; color:root.tk.textPri; font.pixelSize:13; font.bold:true }
                            Text { text:user; color:root.tk.textMuted; font.pixelSize:11 }
                        }
                        Item { Layout.fillWidth:true; height:1 }
                        Text { anchors.verticalCenter:parent.verticalCenter
                               text:totp; visible:totp !== ""
                               font.family:"Consolas"; font.pixelSize:12
                               color: dark ? "#5a90e8" : "#2563eb" }
                        Rectangle {
                            anchors.verticalCenter: parent.verticalCenter
                            width: pill.implicitWidth + 18; height: 22; radius: 11
                            color: score >= 80 ? root.tk.accentSoft
                                 : score >= 50 ? root.tk.warnSoft : root.tk.dangerSoft
                            Text {
                                id: pill
                                anchors.centerIn: parent
                                text: (score >= 80 ? "强 " : score >= 50 ? "中 " : "弱 ") + score
                                color: score >= 80 ? root.tk.success
                                     : score >= 50 ? root.tk.warn : root.tk.danger
                                font.pixelSize: 10; font.bold: true
                            }
                        }
                        Rectangle {
                            anchors.verticalCenter: parent.verticalCenter
                            visible: tag !== ""
                            width: tagTxt.implicitWidth + 16; height: 22; radius: 11
                            color: tag.indexOf("弱") >= 0 || tag.indexOf("超龄") >= 0
                                   ? root.tk.dangerSoft
                                   : tag.indexOf("到期") >= 0 ? root.tk.warnSoft : root.tk.accentSoft
                            Text {
                                id: tagTxt; anchors.centerIn: parent; text: tag
                                color: tag.indexOf("弱") >= 0 || tag.indexOf("超龄") >= 0
                                       ? root.tk.danger
                                       : tag.indexOf("到期") >= 0 ? root.tk.warn : root.tk.success
                                font.pixelSize: 10
                            }
                        }
                    }
                }
            }

            Rectangle {  // 状态栏
                Layout.fillWidth: true
                Layout.preferredHeight: 30
                color: root.tk.surface
                Rectangle { width:parent.width; height:1; anchors.top:parent.top; color:root.tk.border }
                Text { anchors.left:parent.left; anchors.leftMargin:16; anchors.verticalCenter:parent.verticalCenter
                       text:"24 条 · 平均强度 78 · 2 条超龄"; color:root.tk.textMuted; font.pixelSize: 10 }
                Text { anchors.right:parent.right; anchors.rightMargin:16; anchors.verticalCenter:parent.verticalCenter
                       text:"🔒 已加密"; color:root.tk.textMuted; font.pixelSize: 10 }
            }
        }

        // ══════ 右：常驻详情面板 ══════
        Rectangle {
            width: 290; height: parent.height
            color: dark ? "#161a21" : "#fafbfc"
            Rectangle { width:1; height:parent.height; anchors.left:parent.left; color:root.tk.border }

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 18
                spacing: 12

                Text { text:"招商银行"; color:root.tk.textPri; font.pixelSize:17; font.bold:true }
                Text { text:"金融 · ✓ 健康使用中"; color:root.tk.textMuted; font.pixelSize:11 }

                Repeater {
                    model: [
                        { l:"用户名", v:"ren01", c:root.tk.textPri, mono:false, cp:true },
                        { l:"密码",   v:"••••••••••", c:root.tk.textPri, mono:false, cp:true },
                        { l:"网址",   v:"www.cmbchina.com", c:root.tk.textMuted, mono:false, cp:true },
                        { l:"备注",   v:"工资卡主账号", c:root.tk.textSec, mono:false, cp:false }
                    ]
                    delegate: Column {
                        Layout.fillWidth: true
                        spacing: 4
                        required property var modelData
                        Text { text:modelData.l; color:root.tk.textMuted; font.pixelSize: 10 }
                        Rectangle {
                            width: parent.width; height: 38; radius: 9
                            color: root.tk.raised
                            border.color: root.tk.border; border.width: 1
                            Row {
                                anchors.fill: parent
                                leftPadding: 12; rightPadding: 10
                                Text { anchors.verticalCenter:parent.verticalCenter
                                       text:modelData.v; color:modelData.c; font.pixelSize:12 }
                                Item { Layout.fillWidth:true; height:1 }
                                Text { anchors.verticalCenter:parent.verticalCenter
                                       text:"复制"; color:root.tk.accent; font.pixelSize:11 }
                            }
                        }
                    }
                }

                Rectangle {  // TOTP 卡
                    Layout.fillWidth: true
                    height: 74; radius: 12
                    color: root.tk.accentSoft
                    border.color: root.tk.accent; border.width: 1
                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 12
                        spacing: 4
                        Text { text:"两步验证码 · 18s"; color:root.tk.accent; font.pixelSize: 10 }
                        Text { text:"703 122"; font.family:"Consolas"; font.pixelSize:22
                               font.bold:true; color:root.tk.textPri }
                    }
                }

                Item { Layout.fillHeight:true }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    Rectangle { Layout.fillWidth:true; height:34; radius:9
                        color: root.tk.raised; border.color:root.tk.border
                        Text { anchors.centerIn:parent; text:"编辑"; color:root.tk.textPri; font.pixelSize:12 } }
                    Rectangle { Layout.fillWidth:true; height:34; radius:9
                        color: root.tk.dangerSoft
                        Text { anchors.centerIn:parent; text:"删除"; color:root.tk.danger; font.pixelSize:12; font.bold:true } }
                }
            }
        }
    }
}
