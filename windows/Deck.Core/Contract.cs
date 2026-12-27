using System.Text.Encodings.Web;
using System.Text.Json;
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

/// <summary>두 언어를 항상 함께 싣는다. 사용자가 쓴 이름은 양쪽에 같은 값이 들어간다.</summary>
public sealed record Text(string Ko, string En)
{
    public string Of(string lang) => lang == "ko" ? Ko : En;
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
[JsonSerializable(typeof(string[]))]
[JsonSerializable(typeof(HostSaved)), JsonSerializable(typeof(Pack)), JsonSerializable(typeof(Texts.Table))]
internal sealed partial class Json : JsonSerializerContext
{
    /// <summary>한글을 \u로 풀어 쓰지 않는다. 통신에서만 쓰고 HTML에 끼워 넣지 않는다.</summary>
    public static Json Wire => Relaxed.Value;
    /// <summary>만들어진 코드의 Default가 먼저 준비되도록 따로 둔다.</summary>
    private static class Relaxed { public static readonly Json Value = new(new JsonSerializerOptions(Default.Options) { Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping }); }
}
