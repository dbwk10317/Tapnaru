using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.Json.Serialization;

namespace Deck;

/// <summary>contract/의 자료. 빌드할 때 프로그램 안에 넣는다.</summary>
internal static class Contract
{
    public static byte[] Bytes(string name)
    {
        using var s = typeof(Contract).Assembly.GetManifestResourceStream(name) ?? throw new InvalidOperationException("없는 자료: " + name);
        var b = new byte[s.Length];
        s.ReadExactly(b);
        return b;
    }
}

/// <summary>설정에 저장할 수 있는 값은 태블릿과 같은 목록에서 가져온다.</summary>
public static class Presentation
{
    private static readonly Dictionary<string, (bool Dark, int Day, int Night)> Skins;
    private static readonly string[] Languages;
    static Presentation()
    {
        using var doc = JsonDocument.Parse(Contract.Bytes("presentation.json"));
        var root = doc.RootElement;
        Languages = [.. root.GetProperty("languages").EnumerateObject().Select(x => x.Name)];
        static int Paper(JsonElement skin, string mode) => Convert.ToInt32(skin.GetProperty("paper").GetProperty(mode).GetString()![1..], 16);
        Skins = root.GetProperty("skins").EnumerateObject().ToDictionary(x => x.Name,
            x => (x.Value.GetProperty("dark").GetBoolean(), Paper(x.Value, "light"), Paper(x.Value, "dark")));
    }
    public static bool HasSkin(string? id) => id is not null && Skins.ContainsKey(id);
    public static bool IsDark(string id) => Skins.GetValueOrDefault(id).Dark;
    public static int Paper(string id, bool dark) => dark ? Skins[id].Night : Skins[id].Day;
    public static bool HasLanguage(string? lang) => Languages.Contains(lang);
    public static string Language(string tag) => Languages.FirstOrDefault(l => l.Equals(tag, StringComparison.OrdinalIgnoreCase))
        ?? Languages.FirstOrDefault(l => l.Equals(tag.Split('-')[0], StringComparison.OrdinalIgnoreCase)) ?? "en";
}

/// <summary>ko, en은 이전 버전과 호환되는 기본 문구다. 번역되지 않은 항목은 영어로 표시한다.</summary>
public sealed record Text(string Ko, string En, Dictionary<string, string>? Extra = null)
{
    public string Of(string lang) => lang switch { "ko" => Ko, "en" => En, _ => Extra?.GetValueOrDefault(lang) is { Length: > 0 } local ? local : En };
    public Text Map(Func<string, string> change) => new(change(Ko), change(En), Extra?.ToDictionary(x => x.Key, x => change(x.Value)));
    public static Text Read(JsonElement value) => value.Deserialize(Json.Default.Text)!;
    public JsonObject Node() => JsonSerializer.SerializeToNode(this, Json.Default.Text)!.AsObject();
}

/// <summary>
/// 통신과 저장에 쓰는 JSON. 값이 null인 필드는 적지 않는다. 받을 때는 적었든 빠졌든 같게 읽고, 필수 필드가 없으면 거절한다.
/// 모르는 필드는 무시한다.
/// </summary>
[JsonSourceGenerationOptions(PropertyNamingPolicy = JsonKnownNamingPolicy.CamelCase, DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull,
    RespectNullableAnnotations = true, RespectRequiredConstructorParameters = true)]
[JsonSerializable(typeof(FromHost.Challenge)), JsonSerializable(typeof(FromHost.Reject)), JsonSerializable(typeof(FromHost.PairCommit)), JsonSerializable(typeof(FromHost.PairReveal))]
[JsonSerializable(typeof(FromHost.Paired)), JsonSerializable(typeof(FromHost.Welcome)), JsonSerializable(typeof(FromHost.Context)), JsonSerializable(typeof(FromHost.ActionMap))]
[JsonSerializable(typeof(FromHost.Info)), JsonSerializable(typeof(FromHost.Apps)), JsonSerializable(typeof(FromHost.Icon)), JsonSerializable(typeof(FromHost.LeaseConfirm))]
[JsonSerializable(typeof(FromHost.LeaseChallenge)), JsonSerializable(typeof(FromHost.LeaseRefused)), JsonSerializable(typeof(FromHost.LeaseEnded)), JsonSerializable(typeof(FromHost.ActionResult))]
[JsonSerializable(typeof(FromHost.RecordState)), JsonSerializable(typeof(FromHost.CalReport)), JsonSerializable(typeof(FromHost.Activity)), JsonSerializable(typeof(FromHost.Beat))]
[JsonSerializable(typeof(FromHost.Bye)), JsonSerializable(typeof(FromHost.Live)), JsonSerializable(typeof(FromHost.Shot))]
[JsonSerializable(typeof(FromHost.Live.Item), TypeInfoPropertyName = "LiveItem"), JsonSerializable(typeof(FromHost.Live.Choice), TypeInfoPropertyName = "LiveChoice"), JsonSerializable(typeof(IReadOnlyList<FromHost.Live.Choice>), TypeInfoPropertyName = "LiveChoices")]
[JsonSerializable(typeof(ToHost.Hello)), JsonSerializable(typeof(ToHost.Pair)), JsonSerializable(typeof(ToHost.PairNonce)), JsonSerializable(typeof(ToHost.Probe)), JsonSerializable(typeof(ToHost.Want))]
[JsonSerializable(typeof(ToHost.LeaseRequest)), JsonSerializable(typeof(ToHost.LeaseAnswer)), JsonSerializable(typeof(ToHost.LeaseRelease)), JsonSerializable(typeof(ToHost.Action))]
[JsonSerializable(typeof(ToHost.AppSet)), JsonSerializable(typeof(ToHost.IconGet)), JsonSerializable(typeof(ToHost.ShotGet)), JsonSerializable(typeof(ToHost.Record)), JsonSerializable(typeof(ToHost.RecordCancel))]
[JsonSerializable(typeof(ToHost.ShortcutPropose)), JsonSerializable(typeof(ToHost.CalBegin)), JsonSerializable(typeof(ToHost.CalMark)), JsonSerializable(typeof(ToHost.CalEnd))]
[JsonSerializable(typeof(string[])), JsonSerializable(typeof(Text))]
[JsonSerializable(typeof(HostSaved)), JsonSerializable(typeof(Pack)), JsonSerializable(typeof(Texts.Table))]
internal sealed partial class Json : JsonSerializerContext
{
    /// <summary>한글을 \u로 풀어 쓰지 않는다. 통신에서만 쓰고 HTML에 끼워 넣지 않는다.</summary>
    public static Json Wire => Relaxed.Value;
    /// <summary>만들어진 코드의 Default가 먼저 준비되도록 따로 둔다.</summary>
    private static class Relaxed { public static readonly Json Value = new(new JsonSerializerOptions(Default.Options) { Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping }); }
}
