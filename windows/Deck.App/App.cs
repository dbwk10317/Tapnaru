using System.Text.Json;
using Windows.Win32;

namespace Deck.Pc;

/// <summary>제품의 이름과 판(contract/product.json), 네이티브 문구(contract/native-text.json)</summary>
internal static class App
{
    public static string Name { get; }
    public static string Version { get; }
    /// <summary>폴더, 시작 목록, ‘설치된 앱’에 적는 이름. 사용자에게는 보이지 않는다. 제품명이 바뀌어도 그대로다.</summary>
    public static string Id { get; }
    /// <summary>실행 파일의 이름. 제품명이 바뀌어도 그대로다.</summary>
    public const string Exe = "Deck.exe";
    public static IReadOnlyList<int> Ports { get; }
    private static readonly Dictionary<string, Text> Words = [];

    static App()
    {
        using var p = JsonDocument.Parse(Read("product.json")); var o = p.RootElement;
        Name = o.GetProperty("name").GetString()!; Version = o.GetProperty("version").GetString()!; Id = o.GetProperty("id").GetProperty("windows").GetString()!;
        Ports = [.. o.GetProperty("ports").EnumerateArray().Select(x => x.GetInt32())];
        using var t = JsonDocument.Parse(Read("native-text.json"));
        foreach (var w in t.RootElement.GetProperty("text").EnumerateObject())
            Words[w.Name] = new Text(w.Value.GetProperty("ko").GetString()!.Replace("{product}", Name), w.Value.GetProperty("en").GetString()!.Replace("{product}", Name));
    }
    public static Stream? Open(string name) => typeof(App).Assembly.GetManifestResourceStream(name);
    public static byte[] Read(string name) { using var s = Open(name) ?? throw new InvalidOperationException("없는 자료: " + name); var b = new byte[s.Length]; s.ReadExactly(b); return b; }

    public static Text Say(string id) => Words[id];
    /// <summary>창에 쓰는 말. system이면 Windows의 말을 따른다.</summary>
    public static string Lang(string choice) => choice != "system" ? choice : (PInvoke.GetUserDefaultUILanguage() & 0x3FF) == 0x12 ? "ko" : "en";
}
