using System.Runtime.CompilerServices;
using System.Security.Cryptography;
using System.Text.Json;
using System.Text.Json.Nodes;

[assembly: Parallelize(Scope = ExecutionScope.MethodLevel)]

namespace Deck.Tests;

/// <summary>
/// 시험은 공용 작업 스레드 위에서 돌며 답을 기다리는 동안 그 스레드를 세워 둔다. 제품은 그러지 않는다.
/// 그만큼 스레드를 더 두어 제품 코드가 실제와 같은 조건에서 돌게 한다. 두지 않으면 기다리는 시간이 시험끼리 서로를 막은 시간이 된다.
/// </summary>
[TestClass]
public sealed class Threads
{
    [AssemblyInitialize] public static void Open(TestContext _) => ThreadPool.SetMinThreads(Environment.ProcessorCount * 2 + 32, 32);
}

/// <summary>contract/vectors의 자료와 견주는 도구</summary>
internal static class Vectors
{
    /// <summary>
    /// 나란히 도는 시험에서 "언젠가 끝난다"를 볼 때의 한계(ms). 큰 기록을 견주는 시험들이 만든 쓰레기를 치우느라 모든 스레드가 몇 초씩 설 수 있다.
    /// 짧아야 하는 시간은 혼자 도는 시험(DoNotParallelize)에서 잰다.
    /// </summary>
    public const int Ample = 20_000;
    public static readonly string Folder = Path.GetFullPath(Path.Combine(Here(), "../../../contract"));
    private static string Here([CallerFilePath] string path = "") => File.Exists(path) ? Path.GetDirectoryName(path)! : Find();
    /// <summary>경로를 지운 채 빌드했으면 실행 파일에서 위로 올라가며 찾는다.</summary>
    private static string Find()
    {
        for (var d = new DirectoryInfo(AppContext.BaseDirectory); d is not null; d = d.Parent) if (Directory.Exists(Path.Combine(d.FullName, "contract", "vectors"))) return Path.Combine(d.FullName, "windows", "Deck.Tests", "x");
        throw new DirectoryNotFoundException("contract");
    }

    public static readonly JsonSerializerOptions Web = new(JsonSerializerDefaults.Web);
    public static JsonObject Read(string name) => JsonNode.Parse(File.ReadAllText(Path.Combine(Folder, "vectors", name + ".json")))!.AsObject();

    public static string Text(this JsonNode o, string name) => (string)o[name]!;
    public static bool Flag(this JsonNode o, string name) => (bool)o[name]!;
    public static int Int(this JsonNode o, string name) => (int)o[name]!;
    public static long Long(this JsonNode o, string name) => (long)o[name]!;
    public static List<string> Names(this JsonNode? a) => a is null ? [] : [.. a.AsArray().Select(x => (string)x!)];
    public static IEnumerable<JsonObject> Objects(this JsonNode? a) => a is null ? [] : a.AsArray().Select(x => x!.AsObject());

    /// <summary>처음으로 다른 자리. 같으면 null. 객체의 순서와 수의 표기는 보지 않는다.</summary>
    public static string? Differs(JsonNode? want, JsonNode? got, string at = "")
    {
        if (want is JsonObject a && got is JsonObject b)
        {
            foreach (var (k, v) in a) if (!b.TryGetPropertyValue(k, out var w)) return $"{at}.{k} 없음"; else if (Differs(v, w, $"{at}.{k}") is { } d) return d;
            foreach (var (k, _) in b) if (!a.ContainsKey(k)) return $"{at}.{k} 더 있음";
            return null;
        }
        if (want is JsonArray c && got is JsonArray e)
        {
            for (var i = 0; i < Math.Min(c.Count, e.Count); i++) if (Differs(c[i], e[i], $"{at}[{i}]") is { } d) return d;
            return c.Count == e.Count ? null : $"{at} 개수 {c.Count}개여야 하는데 {e.Count}개. 남는 것 {Short(c.Count > e.Count ? c[e.Count] : e[c.Count])}";
        }
        if (want is JsonValue x && got is JsonValue y && x.GetValueKind() == JsonValueKind.Number && y.GetValueKind() == JsonValueKind.Number) return double.Parse(x.ToJsonString()) == double.Parse(y.ToJsonString()) ? null : $"{at} {x} ≠ {y}";
        return JsonNode.DeepEquals(want, got) ? null : $"{at} {Short(want)} ≠ {Short(got)}";
    }
    private static string Short(JsonNode? n) { var s = n?.ToJsonString() ?? "null"; return s.Length > 400 ? s[..400] + "…" : s; }
    public static void Same(JsonNode? want, JsonNode? got, string where) { if (Differs(want, got) is { } d) Assert.Fail($"{where}: {d}"); }

    /// <summary>적지 않은 칸은 null이다.</summary>
    public static FromHost.Live LiveOf(JsonNode m, string? pack = null) => new(pack ?? m.Text("pack"), m.Text("link"), (string?)m["code"],
        m["items"]!.AsObject().ToDictionary(p => p.Key, p => new FromHost.Live.Item((bool?)p.Value!["on"], (string?)p.Value!["code"])), [.. m["list"].Objects().Select(c => new FromHost.Live.Choice(c.Text("ref"), c.Text("name")))], (string?)m["now"], (string?)m["next"]);

    /// <summary>계약이 정한 태블릿 노릇. 시험에만 쓰는 열쇠로 서명한다.</summary>
    public static string Sign(ECDsa key, params string[] lines) => Proof.Encode(key.SignData(System.Text.Encoding.UTF8.GetBytes(string.Join('\n', lines)), HashAlgorithmName.SHA256, DSASignatureFormat.Rfc3279DerSequence));
}
