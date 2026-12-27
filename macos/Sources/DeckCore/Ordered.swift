/// 넣은 순서를 지키는 사전. 있던 키는 자리를 지키고 새 키는 끝에 붙는다. 같은지 볼 때는 순서를 보지 않는다.
package struct Ordered<Value>: Sequence, ExpressibleByDictionaryLiteral {
    package typealias Row = (key: String, value: Value)
    private var rows: [Row] = []
    private var at: [String: Int] = [:]

    package init() {}
    package init(dictionaryLiteral pairs: (String, Value)...) { for (k, v) in pairs { self[k] = v } }

    package subscript(key: String) -> Value? {
        get { at[key].map { rows[$0].value } }
        set {
            if let i = at[key] {
                if let newValue { rows[i].value = newValue; return }
                rows.remove(at: i); at[key] = nil
                for j in i..<rows.count { at[rows[j].key] = j }
            } else if let newValue { at[key] = rows.count; rows.append((key, newValue)) }
        }
    }
    package var keys: [String] { rows.map(\.key) }
    package var values: [Value] { rows.map(\.value) }
    package var count: Int { rows.count }
    package var isEmpty: Bool { rows.isEmpty }
    package func makeIterator() -> IndexingIterator<[Row]> { rows.makeIterator() }

    /// 값 하나만 바꾼 새 사전
    package func with(_ key: String, _ value: Value) -> Self { var m = self; m[key] = value; return m }
    package func without(_ key: String) -> Self { var m = self; m[key] = nil; return m }
    package func keeping(_ keep: (Row) -> Bool) -> Self { var m = Self(); for r in rows where keep(r) { m[r.key] = r.value }; return m }
    package func last(_ n: Int) -> Self { var m = Self(); for r in rows.suffix(n) { m[r.key] = r.value }; return m }
}
extension Ordered {
    /// 같은 물건인가. 내용은 보지 않는다. 들고 있는 동안에는 저쪽이 고치면 새 물건이 되므로, 같으면 틀림없이 그대로다.
    package func same(_ o: Self) -> Bool { rows.same(o.rows) }
}
extension Array {
    /// 같은 물건인가. 내용은 보지 않는다.
    package func same(_ o: Self) -> Bool { count == o.count && withUnsafeBufferPointer { a in o.withUnsafeBufferPointer { a.baseAddress == $0.baseAddress } } }
}
extension Ordered: Equatable where Value: Equatable {
    package static func == (a: Self, b: Self) -> Bool { a.count == b.count && a.allSatisfy { b[$0.key] == $0.value } }
}
extension Ordered: Sendable where Value: Sendable {}
