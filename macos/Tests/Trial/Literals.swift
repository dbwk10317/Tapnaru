import DeckCore

// 시험에서만 JSON을 글자 그대로 적는다.
extension Json: ExpressibleByStringLiteral, ExpressibleByIntegerLiteral, ExpressibleByBooleanLiteral, ExpressibleByArrayLiteral, ExpressibleByDictionaryLiteral {
    package init(stringLiteral v: String) { self = .text(v) }
    package init(integerLiteral v: Int64) { self = .int(v) }
    package init(booleanLiteral v: Bool) { self = .bool(v) }
    package init(arrayLiteral v: Json...) { self = .list(v) }
    package init(dictionaryLiteral v: (String, Json)...) { var m = Ordered<Json>(); for (k, x) in v { m[k] = x }; self = .map(m) }
}
