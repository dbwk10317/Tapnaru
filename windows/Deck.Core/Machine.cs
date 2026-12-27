using System.Text.Json;

namespace Deck;

/// <summary>앞에 있는 창. Window는 창마다 다른 값이다. Link와 Mode는 그 앱의 연동이 알려 준 상태</summary>
public sealed record Front(object Window, string Ref, string Name, string? Pack, string Link = "none", string? Mode = null)
{
    /// <summary>대화상자면 그것이 딸린 창</summary>
    public object Root { get; init; } = Window;
}
/// <summary>설치됐거나 켜져 있는 앱</summary>
public sealed record Seen(string Ref, string Name, string? Pack, bool Running, bool Icon = true, string? Link = null);
/// <summary>지금의 소리. Report의 Shared와 Speaker는 비워 두면 <see cref="Host"/>가 채운다.</summary>
/// <param name="Node">지금 출력이 달린 USB 장치. <see cref="IMachine.Devices"/>의 Id와 같은 값이다.</param>
/// <param name="Nodes">쓸 수 있는 모든 출력이 달린 USB 장치</param>
public sealed record Heard(AudioReport Report, string? Node, IReadOnlySet<string> Nodes);
/// <summary>실행한 결과. State는 sent, done, cancelled, failed</summary>
/// <param name="Key">눌려 있어서 막은 수정 키</param>
public sealed record Done(string State, string? Code = null, string? Key = null);

/// <summary>운영체제에 묻고 부탁하는 일. 물을 때마다 새로 읽는다. 명령마다 부르므로 앞서 읽은 것이 그대로인지 확인하는 정도로 빨라야 한다.</summary>
public interface IMachine
{
    HostCard Card { get; }
    /// <summary>절전 시간까지 흐르는 단조 시계(ms)</summary>
    long Now();
    /// <summary>달력의 시각(epoch ms). 기록과 목록에 보일 때만 쓴다.</summary>
    long Wall();
    /// <summary>창에 쓰는 말. ko 또는 en</summary>
    string Lang();
    /// <summary>ready, offline, blocked(방화벽이 막음)</summary>
    string Network();
    string Random();
    IReadOnlyList<string> Addresses();
    IReadOnlyList<string> Features();
    IReadOnlyList<UsbNode> Devices();
    /// <summary>ready, locked, asleep</summary>
    string Screen();
    Front? Front();
    /// <summary>
    /// Lock은 언제나 새로 읽는다. exact면 글자 칸과 한글 상태도 지금 그 앱에 물어본다. 답이 없으면 막힌 것으로 본다.
    /// exact가 아니면 Text와 Ime는 마지막으로 살핀 값이어도 된다. 문자 단축키가 아니면 쓰지 않는 값이다.
    /// </summary>
    Input Input(bool exact);
    /// <summary>실제 키보드에서 눌려 있는 수정 키</summary>
    IReadOnlyList<string> Held();
    Heard Audio();
    IReadOnlyList<Seen> Apps();
    string? Icon(string app);
    /// <summary>떨어져서 조종하는 앱에 있는 것(장면)의 지금 모습. base64 JPEG를 done으로 한 번만 알린다. 찍을 수 없으면 null</summary>
    void Shot(string pack, string item, Action<string?> done);
    Metrics? Metrics();
    /// <summary>결과는 done으로 한 번만 알린다. 앱이 답해야 아는 일이면 나중에 알려도 된다. 답이 없어도 태블릿이 기다리는 시간 안에는 알린다.</summary>
    void Execute(Verdict.Run how, ToHost.Action a, Action<Done> done);
    /// <summary>사용자가 이 컴퓨터에서 답해야 하는 작은 창. null이면 닫는다.</summary>
    void Ask(Ask? what);
}

public abstract record Ask
{
    /// <summary>직접 고르기. 공유 키보드로 Key를 누르면 <see cref="Host.Confirm"/></summary>
    public sealed record Confirm(string Tablet, string Key) : Ask;
    /// <summary>단축키 기록. 누른 조합은 <see cref="Host.Captured"/></summary>
    public sealed record Record(string? App, string Label) : Ask;
    /// <summary>여섯 자리 비교. 사용자가 답하면 <see cref="Host.Match"/></summary>
    public sealed record Compare(string Tablet, string Code) : Ask;
}

/// <summary>태블릿과 이어진 줄. 여기서 부르는 두 함수는 곧바로 돌아오고, 그 안에서 <see cref="Host"/>를 부르지 않는다.</summary>
public interface ISocket
{
    void Send(string text);
    void Close();
}

/// <param name="Paired">등록한 때(epoch ms)</param>
/// <param name="Seen">마지막으로 이어져 있던 때(epoch ms)</param>
public sealed record PairedTablet(string Id, string Name, string Key, string Role, long Paired = 0, long? Seen = null);

/// <summary>이 컴퓨터에 남기는 것. 태블릿의 배열은 여기 없다.</summary>
public sealed record HostSaved
{
    // 만들어진 읽기 코드는 글에 없는 칸에 처음 값 대신 null을 넣는다. 그때도 비어 있게 한다.
    public IReadOnlyList<PairedTablet> Tablets { get; init => field = value ?? []; } = [];
    /// <summary>앱별 선택 → active, excluded, blocked, available(자동 등록 끔)</summary>
    public OrderedDictionary<string, string> Apps { get; init => field = value ?? []; } = [];
    /// <summary>등록할 때의 앱 이름. 앱을 지운 뒤에도 목록에 보인다.</summary>
    public OrderedDictionary<string, string> Names { get; init => field = value ?? []; } = [];
    public OrderedDictionary<string, UserKey> User { get; init => field = value ?? []; } = [];
    /// <summary>가져온 단축키. 이 컴퓨터에서 승인하면 User로 옮긴다.</summary>
    public OrderedDictionary<string, UserKey> Proposals { get; init => field = value ?? []; } = [];
    public Boundary? Boundary { get; init; }

    /// <summary>저장한 글을 읽는다. 빠진 칸은 비었다고 보고 모르는 칸은 무시한다. 읽을 수 없으면 null</summary>
    public static HostSaved? Read(string text)
    {
        try
        {
            var s = JsonSerializer.Deserialize(text, Json.Wire.HostSaved);
            var holes = s is null || s.Tablets.Contains(null!) || s.Apps.Values.Contains(null!) || s.Names.Values.Contains(null!) || s.User.Values.Contains(null!) || s.Proposals.Values.Contains(null!)
                || s.Boundary is { } b && (b.Keyboards.Contains(null!) || b.Speakers.Contains(null!));
            return holes ? null : s;
        }
        // ArgumentException: 같은 이름이 두 번 나온다. InvalidOperationException: 짝이 없는 대리 문자
        catch (Exception e) when (e is JsonException or ArgumentException or InvalidOperationException) { return null; }
    }
    public string Write() => JsonSerializer.Serialize(this, Json.Wire.HostSaved);
}

internal static class Maps
{
    /// <summary>있던 키는 자리를 지키고 새 키는 끝에 붙는다.</summary>
    public static OrderedDictionary<string, V> With<V>(this OrderedDictionary<string, V> m, string key, V value) => new(m) { [key] = value };
    public static OrderedDictionary<string, V> Without<V>(this OrderedDictionary<string, V> m, string key) => m.Filter(p => p.Key != key);
    public static OrderedDictionary<string, V> Filter<V>(this IEnumerable<KeyValuePair<string, V>> m, Func<KeyValuePair<string, V>, bool> keep) => new(m.Where(keep));
}
