import AppKit
import WebKit

// 배포 앱의 main을 부르지 않는다. 창을 보이거나 실제 사용자 자료를 읽지 않고
// 배포 코드의 Relay와 묶음에 포함될 UI 파일을 비영속 WebKit에서 시험한다.
final class Navigation: NSObject, WKNavigationDelegate {
    var loaded = false
    var error: Error?
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) { loaded = true }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) { self.error = error }
}
func require(_ ok: Bool, _ name: String) {
    if !ok { print("실패 " + name); exit(1) }
    print("통과 " + name)
}
func wait(_ seconds: Double = 10, _ ready: () -> Bool) -> Bool {
    let end = Date().addingTimeInterval(seconds)
    while !ready(), Date() < end { RunLoop.main.run(until: Date().addingTimeInterval(0.01)) }
    return ready()
}
_ = NSApplication.shared
NSApp.setActivationPolicy(.prohibited)
let relay = Relay(), navigation = Navigation(), configuration = WKWebViewConfiguration()
configuration.websiteDataStore = .nonPersistent()
configuration.userContentController.add(relay, name: "host")
configuration.userContentController.add(relay, name: "foreign")
configuration.setURLSchemeHandler(relay, forURLScheme: Relay.scheme)
let web = WKWebView(frame: NSRect(x: 0, y: 0, width: 980, height: 700), configuration: configuration)
web.navigationDelegate = navigation
var messages: [String] = []
relay.heard = { messages.append($0) }
web.load(URLRequest(url: Relay.page))
require(wait { navigation.loaded || navigation.error != nil } && navigation.loaded, "실제 로컬 UI 페이지 로드")
require(wait { messages.contains { $0.contains("\"ready\"") } }, "실제 UI의 ready 메시지 허용")
func evaluate(_ source: String) {
    var done = false, failed = false
    web.evaluateJavaScript("(()=>{" + source + ";return null})()") { _, error in
        failed = error != nil; done = true
        if let error { print("WebKit 시험 오류: \((error as NSError).domain) \((error as NSError).code)") }
    }
    require(wait { done } && !failed, "격리된 페이지의 시험 스크립트 실행")
}
messages.removeAll()
evaluate("window.webkit.messageHandlers.host.postMessage('native-probe-main')")
require(wait { messages.contains("native-probe-main") }, "로컬 메인 프레임 메시지 허용")
evaluate("window.webkit.messageHandlers.host.postMessage({probe:true}); window.webkit.messageHandlers.host.postMessage('x'.repeat(65537)); window.webkit.messageHandlers.foreign.postMessage('native-probe-foreign')")
evaluate("(()=>{const f=document.createElement('iframe');f.srcdoc=\"<script>window.webkit.messageHandlers.host.postMessage('native-probe-child')<\\/script>\";document.body.appendChild(f)})()")
_ = wait(0.5) { false }
require(messages == ["native-probe-main"], "객체·초과 크기·다른 핸들러 거절과 하위 프레임 주입 차단(CSP 포함)")
messages.removeAll()
evaluate("for(const n of [65536,65537])window.webkit.messageHandlers.host.postMessage(JSON.stringify({t:'log.export',name:'log.txt',text:'가'.repeat(n)}))")
require(wait { !messages.isEmpty }, "길이 한도의 기록 허용")
_ = wait(0.3) { false }
require(messages.count == 1 && messages[0].contains("log.export"), "본문 한도 초과 거절")

// 설정 페이지의 실제 DOM과 네이티브로 보내는 명령을 검증한다.
// 응답은 예시 상태이며 실제 Center의 테마 판단은 Release130Trials가 따로 검증한다.
func checkPage(_ expression: String, _ label: String) {
    var done = false, passed = false
    web.evaluateJavaScript("Boolean(" + expression + ")") { value, error in
        passed = error == nil && (value as? Bool) == true; done = true
    }
    require(wait { done } && passed, label)
}
func sentSetting(_ key: String, _ value: String) -> Bool {
    messages.contains { text in
        guard let data = text.data(using: .utf8), let command = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return false }
        return command["t"] as? String == "setting" && command["key"] as? String == key && command["value"] as? String == value
    }
}
let fixture = URL(fileURLWithPath: #filePath).deletingLastPathComponent().appendingPathComponent("presentation.js")
evaluate(try String(contentsOf: fixture, encoding: .utf8))
checkPage("document.documentElement.lang === 'ko' && document.querySelector('h1')?.textContent === '설정'", "예시 상태의 한국어 설정 페이지")
for (lang, heading) in [("en", "Settings"), ("ko", "설정")] {
    messages.removeAll()
    evaluate("probeChoose('lang', '\(lang)')")
    require(wait { sentSetting("lang", lang) }, "\(lang) 언어 선택 명령")
    evaluate("probeState.meta.lang='\(lang)'; probeState.settings.lang='\(lang)'; probeRender()")
    checkPage("document.documentElement.lang === '\(lang)' && document.querySelector('h1')?.textContent === '\(heading)' && document.querySelector('[data-pref=lang]').value === '\(lang)'", "\(lang) 언어 응답과 화면 반영")
    for (skin, dark, korean, english, paper) in [
        ("aurora", false, "오로라 글라스", "Aurora Glass", "#ebedf9"),
        ("silver", false, "실버 글라스", "Silver Glass", "#edeff4"),
        ("space", true, "스페이스 글라스", "Space Glass", "#e3e7ed")
    ] {
        messages.removeAll()
        evaluate("probeChoose('skin', '\(skin)')")
        require(wait { sentSetting("skin", skin) }, "\(lang) \(skin) 테마 선택 명령")
        evaluate("probeState.meta.skin='\(skin)'; probeState.meta.dark=\(dark); probeState.settings.skin='\(skin)'; probeRender()")
        let label = lang == "ko" ? korean : english
        checkPage("document.documentElement.dataset.skin === '\(skin)' && document.documentElement.dataset.theme === '\(dark ? "dark" : "light")' && document.querySelector('[data-pref=skin]').selectedOptions[0].textContent === '\(label)' && getComputedStyle(document.documentElement).getPropertyValue('--paper-light').trim() === '\(paper)'", "\(lang) \(skin) 테마·번역·색상 반영")
    }
}
evaluate("probeState.settings.skin='tablet'; probeState.settings.appearance='light'; probeState.meta.skin='space'; probeState.meta.dark=true; probeState.meta.synced=true; probeState.status.tablet={name:'Example Tablet',link:'up',skin:'space',dark:true}; probeRender()")
checkPage("document.documentElement.dataset.theme === 'dark' && document.body.textContent.includes('태블릿과 같은 테마를 사용합니다.')", "연결 중 원격 테마 예시 표시")
evaluate("probeState.meta.skin='silver'; probeState.meta.dark=false; probeState.meta.synced=false; probeState.status.tablet=null; probeRender()")
checkPage("document.documentElement.dataset.theme === 'light' && document.documentElement.dataset.skin === 'silver' && document.querySelector('[data-pref=skin]').value === 'tablet' && document.body.textContent.includes('태블릿에 연결하면 테마가 자동으로 바뀝니다.')", "끊김 응답 뒤 로컬 밝기·테마와 대기 안내 복귀")
evaluate("probeState.meta.view='overview'; probeState.status.tablet={name:'Example Tablet',link:'up'}; probeState.monitor.metrics=true; probeState.agents=[{id:'claude',ageMs:0,limits:[{minutes:300,model:null,used:36,leftMs:3600000}]}]; probeRender()")
checkPage("document.querySelector('.host-usage:not([hidden]) .agent-percent')?.textContent === '36%' && document.querySelector('.host-usage strong')?.textContent === 'Claude'", "개요 상단 사용량과 에이전트 이름")
evaluate("probeState.monitor.metrics=false; probeRender()")
checkPage("document.querySelector('.host-usage').hidden && !document.querySelector('.host-usage').textContent", "공유를 끄면 읽은 값 제거")
web.stopLoading()
configuration.userContentController.removeAllScriptMessageHandlers()
print("NativeProbe 완료: 배포 앱 실행·설치 및 사용자 화면 접근 없음")
