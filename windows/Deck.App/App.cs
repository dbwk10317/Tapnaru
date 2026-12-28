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
            Words[w.Name] = Text.Read(w.Value).Map(value => value.Replace("{product}", Name));
    }
    public static Stream? Open(string name) => typeof(App).Assembly.GetManifestResourceStream(name);
    public static byte[] Read(string name) { using var s = Open(name) ?? throw new InvalidOperationException("없는 자료: " + name); var b = new byte[s.Length]; s.ReadExactly(b); return b; }

    public static Text Say(string id) => Words[id];
    /// <summary>창에 쓰는 말. system이면 Windows의 말을 따른다.</summary>
    public static unsafe string Lang(string choice)
    {
        if (Presentation.HasLanguage(choice)) return choice;
        // InvariantGlobalization 빌드에서도 Windows 표시 언어를 읽는다.
        char* tag = stackalloc char[85];
        var length = PInvoke.LCIDToLocaleName(PInvoke.GetUserDefaultUILanguage(), tag, 85, 0);
        return length > 1 ? Presentation.Language(new string(tag, 0, length - 1)) : "en";
    }
}
