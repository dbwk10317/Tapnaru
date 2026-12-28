import DeckCore
import DeckHost
import Foundation

enum Release130Trials {
    static func theme() throws -> String? {
        try Office.with { o in
            let p = try o.open(), pad = try Pad(o.room)
            func want(_ skin: String, _ dark: Bool) { pad.say(.object(["t": "want", "metrics": false, "activity": false, "skin": skin, "dark": dark])) }
            want("space", true)
            try o.until("제어 태블릿의 어두운 테마") { p.state["meta"]?["synced"] == true && p.state["meta"]?["skin"] == "space" && p.theme.dark }
            want("aurora", false)
            try o.until("제어 태블릿의 밝은 테마") { p.state["meta"]?["skin"] == "aurora" && !p.theme.dark }
            o.on { o.shell.theme = Theme(dark: true, contrast: true, clear: true, still: true); o.center.worn() }
            try o.until("고대비 접근성 설정 우선") { p.theme.dark && p.theme.contrast && !p.theme.material && p.state["meta"]?["motion"] == "reduced" }
            o.on { o.shell.theme = Theme(dark: false, contrast: false, clear: true, still: false); o.center.worn() }
            want("space", true)
            try o.until("동기화 복구") { p.theme.dark && p.state["meta"]?["synced"] == true }
            pad.leave()
            try o.until("연결 해제 시 시스템 테마로 복귀") { !p.theme.dark && p.state["meta"]?["synced"] == false && p.state["meta"]?["skin"] == "silver" }
        }
        return "모의 태블릿과 모의 창; 실제 사용자 설정은 읽거나 바꾸지 않음"
    }
    static func focus() throws -> String? {
        try Room.with { r in
            let pad = try Pad(r), ref = "macos:affinity", args = Json.object(["ref": ref])
            _ = r.mac.took()
            try equal("done", pad.press("host.focus", args), "실행 중인 등록 앱")
            try equal(["전환 " + ref], r.mac.took(), "새 실행 없이 전환만 부탁")
            r.mac.turn { $0.focusResult = nil }
            try equal("cancelled app_closed", pad.press("host.focus", args), "조회 뒤 종료된 앱")
            try equal(["전환 " + ref], r.mac.took(), "종료된 앱을 다시 열지 않는다")
            r.mac.turn { $0.focusResult = false }
            try equal("failed app_refused", pad.press("host.focus", args), "전환 거절")
            _ = r.mac.took()
            r.host { $0.setApp(ref, "excluded") }
            try equal("cancelled not_approved", pad.press("host.focus", args), "제외한 앱")
            try equal([], r.mac.took(), "제외한 앱에는 부탁하지 않는다")
        }
        return "실제 앱 조작 없이 성공·종료·거절·제외 경로 검증"
    }
}
