using System.Text.Json;
using System.Text.Json.Serialization;

namespace Deck.Pc;

/// <summary>프로그램의 설정. 태블릿, 앱, 단축키는 <see cref="HostSaved"/>에 있다.</summary>
/// <param name="Tray">창이 열려 있을 때도 트레이에 표시한다. 예전 설정에 이 항목이 없으면 켠다. 창을 닫으면 항상 표시한다.</param>
internal sealed record Settings(bool Tray = true)
{
    /// <summary>태블릿이 이 컴퓨터를 알아보는 이름표. 처음 켤 때 한 번 정한다.</summary>
    public string Id { get; init => field = value ?? ""; } = "";
    /// <summary>앱의 이름표를 만들 때 섞는다. 실행 파일의 경로가 밖으로 나가지 않는다.</summary>
    public string Salt { get; init => field = value ?? ""; } = "";
    /// <summary>태블릿에 보이는 이름</summary>
    public string Name { get; init => field = HostWire.Tidy(value ?? "", HostLimits.Name); } = "";
    public string Lang { get; init => field = Presentation.HasLanguage(value) ? value : "system"; } = "system";
    public string Skin { get; init => field = Presentation.HasSkin(value) ? value : "tablet"; } = "tablet";
    public string Appearance { get; init => field = value is "light" or "dark" or "preset" ? value : "system"; } = "system";
    public bool TrayHintSeen { get; init; }
    public bool Metrics { get; init; } = true;
    public string? Folder { get; init; }
    public IReadOnlyList<Watched> Nodes { get; init => field = value ?? []; } = [];
    /// <summary>쓰지 않기로 한 연동</summary>
    public IReadOnlyList<string> Unlinked { get; init => field = value ?? []; } = [];
    /// <summary>쓰기로 한 연동. 켜기 전에는 꺼져 있는 것(OBS)만 여기에 적는다.</summary>
    public IReadOnlyList<string> Linked { get; init => field = value ?? []; } = [];
    /// <summary>창의 자리</summary>
    public int[]? Place { get; init; }

    /// <param name="Kind">folder 또는 web</param>
    /// <param name="Where">폴더나 주소. 화면과 태블릿에 보내지 않는다.</param>
    public sealed record Watched(string Id, string Name, string Kind, string Where);

    public static Settings? Read(string text)
    {
        try { return JsonSerializer.Deserialize(text, Plain.Default.Settings) is { } s && Proof.Plain(s.Id) && Proof.Plain(s.Salt) && !s.Nodes.Contains(null!) && !s.Unlinked.Contains(null!) && !s.Linked.Contains(null!) ? s : null; }
        catch (Exception e) when (e is JsonException or ArgumentException or InvalidOperationException) { return null; }
    }
    public string Write() => JsonSerializer.Serialize(this, Plain.Default.Settings);
}

[JsonSourceGenerationOptions(PropertyNamingPolicy = JsonKnownNamingPolicy.CamelCase, DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull, RespectNullableAnnotations = true, RespectRequiredConstructorParameters = true)]
[JsonSerializable(typeof(Settings))]
internal sealed partial class Plain : JsonSerializerContext;

/// <summary>지금의 설정. 어느 스레드에서나 읽고 바꾼다. 바꾸면 저장하고 알린다.</summary>
internal sealed class Setup
{
    private readonly Vault vault;
    private readonly Lock gate = new();
    private volatile Settings now;
    public Settings Now => now;
    /// <summary>바뀌었다. 바꾼 스레드에서 부른다.</summary>
    public event Action? Changed;

    public Setup(Vault vault, string name)
    {
        this.vault = vault;
        if (vault.Load("settings", Settings.Read) is { } s) { now = s.Name.Length > 0 ? s : s with { Name = name }; return; }
        now = new Settings { Id = "h-" + Chance.Text(16), Salt = Chance.Text(24), Name = name };
        vault.Save("settings", now.Write());
    }
    public void Change(Func<Settings, Settings> how)
    {
        lock (gate) { var next = how(now); if (next == now) return; now = next; vault.Save("settings", next.Write()); }
        Changed?.Invoke();
    }
}

/// <summary>짐작할 수 없는 글자열</summary>
internal static class Chance
{
    private const string Alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
    public static string Text(int length) => System.Security.Cryptography.RandomNumberGenerator.GetString(Alphabet, length);
}
