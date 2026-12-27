/// 컴퓨터가 알려 주는 한 에이전트의 사용량. 시각은 모두 보낸 순간부터 센다.
package struct Agent: Equatable, Sendable, Jsonable {
    package struct Limit: Equatable, Sendable, Jsonable {
        package let minutes: Int, model: String?; package var used: Int, leftMs: Int64?
        package init(minutes: Int, model: String?, used: Int, leftMs: Int64?) { self.minutes = minutes; self.model = model; self.used = used; self.leftMs = leftMs }
        package var json: Json { .object(["minutes": minutes, "model": model, "used": used, "leftMs": leftMs]) }
    }
    package let id: String; package var ageMs: Int64?, limits: [Limit]
    package init(id: String, ageMs: Int64?, limits: [Limit]) { self.id = id; self.ageMs = ageMs; self.limits = limits }
    package var json: Json { .object(["id": id, "ageMs": ageMs, "limits": limits]) }

    /// ms가 흐른 뒤의 값. 다시 찰 때가 지난 한도는 새 값이 올 때까지 쓰지 않은 것으로 본다.
    package func after(_ ms: Int64) -> Agent {
        Agent(id: id, ageMs: ageMs.map { $0 + ms }, limits: limits.map { l in
            guard let left = l.leftMs else { return l }
            var next = l; if left > ms { next.leftMs = left - ms } else { next.used = 0; next.leftMs = nil }
            return next
        })
    }
}

/// 이 컴퓨터의 Orca가 아는 코딩 에이전트의 사용량. 'orca account list --json'이 적은 글에서 한도의 숫자와 시각만 꺼낸다.
/// 그 글에는 계정의 이름과 주소도 들어 있다. 읽지 않고, 보내지 않고, 어디에도 남기지 않는다.
package enum Usage {
    private struct Table: Parsable {
        struct Who: Parsable { let id: String, from: [String]; init(json j: Json) throws { id = try j.need("id"); from = try j.need("from") } }
        struct What: Parsable { let from: String, model: String?; init(json j: Json) throws { from = try j.need("from"); model = try j.may("model") } }
        let agents: [Who], limits: [What]
        init(json j: Json) throws { agents = try j.need("agents"); limits = try j.need("limits") }
    }
    private static let table: Table = Contract.make("agents.json")
    private static let sane = 1e15, year = 527_040.0

    /// 읽을 수 없는 글이면 nil. now는 달력의 시각(epoch ms)
    package static func read(_ text: String, now: Int64) -> [Agent]? {
        guard let all = (try? Json.parse(text))?["result"]?["rateLimits"], all.map != nil else { return nil }
        return table.agents.compactMap { who in
            // 쓰지 않거나 로그인하지 않은 서비스는 없는 것과 같다.
            let told = who.from.compactMap { all[$0] }.filter { $0.map != nil && $0["status"]?.text != "unavailable" }.map { (of: $0, limits: limits($0, now)) }
            if told.isEmpty { return nil }
            guard let best = told.first(where: { !$0.limits.isEmpty && $0.of["status"]?.text == "ok" }) ?? told.first(where: { !$0.limits.isEmpty }), let at = at(best.of) else { return Agent(id: who.id, ageMs: nil, limits: []) }
            return Agent(id: who.id, ageMs: max(0, now - at), limits: best.limits)
        }
    }

    /// 서비스에서 값을 마지막으로 받은 때. 모르면 얼마나 묵은 값인지 말할 수 없으므로 그 값도 쓰지 않는다.
    private static func at(_ of: Json) -> Int64? { number(of, "updatedAt").map { Int64($0) }.flatMap { $0 > 0 ? $0 : nil } }

    private static func limits(_ of: Json, _ now: Int64) -> [Agent.Limit] {
        guard at(of) != nil else { return [] }
        return table.limits.compactMap { what in
            guard let w = of[what.from], let span = number(w, "windowMinutes"), span >= 1, span < year + 1, let used = number(w, "usedPercent") else { return nil }
            let left = number(w, "resetsAt").flatMap { $0 > 0 ? Int64($0) - now : nil }
            if let left, left <= 0 { return Agent.Limit(minutes: Int(span), model: what.model, used: 0, leftMs: nil) }
            // 반올림하지 않는다. 100은 막혔다는 뜻이다.
            return Agent.Limit(minutes: Int(span), model: what.model, used: Int(min(max(used, 0), 100)), leftMs: left)
        }
    }
    /// 시각으로도 비율로도 말이 되지 않는 수는 없는 것으로 본다. 정수로 바꾸다 멈추는 일도 여기서 막힌다.
    private static func number(_ of: Json, _ name: String) -> Double? {
        let n: Double
        switch of[name] { case .int(let v): n = Double(v); case .real(let v): n = v; default: return nil }
        return n >= -sane && n <= sane ? n : nil
    }
}
