using System.Text.Json;
using System.Text.Json.Serialization;

namespace Deck;

// contract/pack.ts의 형식. 컴퓨터는 단축키와 범위를 쓰고, 이름은 기록 화면에 보인다.

/// <param name="Always">등록하지 않아도 전용 배열을 쓴다. 사용자가 이후에 보관하거나 차단할 수 있다.</param>
/// <param name="Common">뜻은 같은데 이 앱에서만 조합이 다른 공통 동작. 값이 null이면 이 앱에 없는 동작이다.</param>
/// <param name="Blank">연동 중인데 모드를 말하지 않으면 열린 프로젝트가 없는 것이다.</param>
public sealed record Pack(int Format, string Id, string Version, Text Name, PackMatch Match, string Support, Dictionary<string, PackAction> Actions, PackMode[] Modes, bool Always = false, bool Blank = false, Dictionary<string, PackChord?>? Common = null);
/// <summary>적지 않은 운영체제에서는 공통 조합 그대로다.</summary>
public sealed record PackChord(string? Win = null, string? Mac = null);
/// <summary>이 팩을 쓰는 프로그램. Windows는 실행 파일 이름, macOS는 번들 식별자</summary>
/// <param name="Window">Windows에서 창 클래스 이름의 앞부분. 실행 파일로 팩을 찾지 못한 앱의 창에만 쓴다.</param>
public sealed record PackMatch(string[] Windows, string[] Macos, string[]? Window = null, string[]? Store = null);
public sealed record PackAction(
    Text Label, string Scope = "app", string? Win = null, string? Mac = null, bool Command = false, bool Link = false, string? Host = null, string? Os = null, string[]? Modes = null, PackLit? Lit = null, bool List = false)
{
    /// <summary>떨어져서 조종하는 동작. 그 앱이 앞에 없어도 연동으로 실행한다. 지금 모습은 live가 알려 준다.</summary>
    [JsonIgnore] public bool Far => Scope == "host" && Link;
}
/// <summary>켜져 있을 때의 이름</summary>
public sealed record PackLit(Text Label);
public sealed record PackMode(string Id, string[]? Link = null);

public static class Packs
{
    private static readonly string[] Ids = JsonSerializer.Deserialize(Contract.Bytes("packs.json"), Json.Default.StringArray)!;
    public static readonly IReadOnlyDictionary<string, Pack> All = Ids.ToDictionary(id => id, id => JsonSerializer.Deserialize(Contract.Bytes($"packs/{id}.json"), Json.Default.Pack)!);
    public static Pack? Of(string? id) => id is not null && All.TryGetValue(id, out var p) ? p : null;
    /// <summary>떨어져서 조종하는 동작이 있는 앱</summary>
    public static readonly IReadOnlyList<Pack> Far = [.. Ids.Select(id => All[id]).Where(p => p.Actions.Values.Any(a => a.Far))];

    /// <summary>실행 파일 이름으로 팩을 찾는다. 모르는 프로그램이면 null</summary>
    public static Pack? OfProgram(string file) => All.Values.FirstOrDefault(p => p.Match.Windows.Contains(file, StringComparer.OrdinalIgnoreCase));
    /// <summary>실행 파일이 아닌 도우미로 연결되는 시작 메뉴 항목. 패키지의 다른 앱과 섞이지 않게 전체 ID로 대조한다.</summary>
    public static Pack? OfStore(string id) => All.Values.FirstOrDefault(p => p.Match.Store?.Contains(id, StringComparer.OrdinalIgnoreCase) == true);
    /// <summary>실행 파일로는 모르는 앱을 창의 종류로 알아본다. 같은 바탕으로 만든 앱은 받는 단축키가 같다.</summary>
    public static Pack? OfWindow(string cls) => All.Values.FirstOrDefault(p => p.Match.Window?.Any(w => cls.StartsWith(w, StringComparison.Ordinal)) == true);

    /// <summary>'obs.scene:이름표'처럼 뒤에 붙은 것은 사용자가 앱에서 만든 것(장면)을 가리킨다.</summary>
    public static PackAction? Action(string id)
    {
        var (pack, name) = Split(id); var colon = name.IndexOf(':');
        return Of(pack)?.Actions.GetValueOrDefault(colon < 0 ? name : name[..colon]) is { } a && (colon < 0 || a.List) ? a : null;
    }
    /// <summary>떨어져서 조종하는 동작이면 그 앱의 팩</summary>
    public static Pack? Owner(string id) => Action(id) is { Far: true } ? Of(Split(id).Pack) : null;
    /// <summary>pack의 앱에서 이 동작을 하는 단축키. 공통 동작은 앱마다 조합이 다를 수 있다. 없으면 null</summary>
    /// <param name="absent">공통 동작인데 이 앱에는 없다.</param>
    public static string? Chord(string id, string? pack, Os os, out bool absent)
    {
        absent = false;
        if (Action(id) is not { } a) return null;
        PackChord? own = null;
        if (id.StartsWith("common.", StringComparison.Ordinal) && Of(pack)?.Common?.TryGetValue(Split(id).Action, out own) == true && own is null) { absent = true; return null; }
        return os == Os.Windows ? own?.Win ?? a.Win : own?.Mac ?? a.Mac;
    }

    /// <summary>팩과 동작 이름으로 나눈다. 점이 없으면 팩만 있는 것으로 본다.</summary>
    public static (string Pack, string Action) Split(string id) => id.IndexOf('.') is var dot and >= 0 ? (id[..dot], id[(dot + 1)..]) : (id, "");
}

/// <summary>컴퓨터 쪽에서 만드는 문구. contract/host-text.json</summary>
internal static class Texts
{
    internal sealed record Table(int Format, Text Anywhere, Text Unknown, Dictionary<string, Text> Actions, Dictionary<string, Text> Log);
    private static readonly Table T = JsonSerializer.Deserialize(Contract.Bytes("host-text.json"), Json.Default.Table)!;

    public static Text Anywhere => T.Anywhere;
    public static Text Action(string id) => T.Actions.GetValueOrDefault(id) ?? T.Unknown;
    public static Text Log(string what, string? name) => T.Log.TryGetValue(what, out var t) ? t.Map(value => value.Replace("{name}", name ?? "")) : T.Unknown;
}
