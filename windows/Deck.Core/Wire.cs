using System.Text.Json;
using System.Text.Json.Serialization;

namespace Deck;

// contract/protocol.ts의 메시지. 이름과 값은 그 파일이 기준이다. 뜻은 그쪽 주석을 본다.

public static class Limits
{
    public const int MessageBytes = 65536;
    public const long Lease = 900;
    public const int Epochs = 1_000_000_000;
    public const long Renew = 250;
    public const long Beat = 1000;
    public const long Silent = 3000;
    public const long Pair = 120_000;
    public const long Confirm = 20_000;
    public const long Record = 20_000;
    public const long Result = 3000;
    public const int ActionsPerSecond = 40;
    public const int Results = 64;
    public const int Shortcuts = 200;
    public const int HelloBytes = 4096;
    public const long Hello = 5000;
    public const int Strangers = 8;
    public const long Speaker = 8000;
    public const long Settle = 700;
    public const long Cal = 900_000;
    public const int Windows = 32;
}
/// <summary>떨어져서 조종하는 앱의 모습(규약의 LIVE_LIMITS). 장면의 수, 이름의 길이, 그림의 크기(base64 글자 수)와 찍는 법</summary>
public static class LiveLimits
{
    public const int List = 100, Name = 48, Shot = 45_000;
    /// <summary>아무것도 비치지 않은 그림의 크기. 이보다 크지 않으면 보여 줄 것이 없다.</summary>
    public const int Blank = 4400;
    public const int ShotHeight = 288, ShotQuality = 60;
}

public sealed record HostCard(string Id, string Name, string Os, string Form, string Version);

public abstract record FromHost
{
    public sealed record Challenge(int[] V, string Host, string Nonce) : FromHost { [JsonPropertyOrder(-1)] public string T => "challenge"; }
    public sealed record Reject(string Code) : FromHost { [JsonPropertyOrder(-1)] public string T => "reject"; }
    public sealed record PairCommit(string Commit) : FromHost { [JsonPropertyOrder(-1)] public string T => "pair.commit"; }
    public sealed record PairReveal(string Nonce) : FromHost { [JsonPropertyOrder(-1)] public string T => "pair.reveal"; }
    public sealed record Paired : FromHost { public string T => "paired"; }
    public sealed record Welcome(string Session, string Role, int Epoch, HostCard Host, IReadOnlyList<string> Addresses, IReadOnlyList<string> Features) : FromHost { [JsonPropertyOrder(-1)] public string T => "welcome"; }
    public sealed record Context(
        long Seq, bool Full, string? Probe = null, Usb? Usb = null, string? Screen = null, bool? Paused = null,
        Focus? Focus = null, Input? Input = null, AudioReport? Audio = null) : FromHost { [JsonPropertyOrder(-1)] public string T => "context"; }
    public sealed record ActionMap(string? Ref, int Rev, IReadOnlyDictionary<string, MapItem> Items) : FromHost { [JsonPropertyOrder(-1)] public string T => "map"; }
    public sealed record Info(Metrics? Metrics = null, IReadOnlyList<Job>? Jobs = null, IReadOnlyList<Node>? Nodes = null, IReadOnlyList<Agent>? Agents = null) : FromHost { [JsonPropertyOrder(-1)] public string T => "info"; }
    /// <summary>떨어져서 조종하는 앱의 지금 모습. 적지 않은 동작은 할 수 있다.</summary>
    public sealed record Live(string Pack, string Link, string? Code, IReadOnlyDictionary<string, Live.Item> Items, IReadOnlyList<Live.Choice> List, string? Now, string? Next) : FromHost
    {
        [JsonPropertyOrder(-1)] public string T => "live";
        public sealed record Item(bool? On, string? Code);
        public sealed record Choice(string Ref, string Name);

        public bool Equals(Live? o) => o is not null && Pack == o.Pack && Link == o.Link && Code == o.Code && Now == o.Now && Next == o.Next && List.SequenceEqual(o.List)
            && Items.Count == o.Items.Count && Items.All(i => o.Items.TryGetValue(i.Key, out var x) && x == i.Value);
        public override int GetHashCode() => HashCode.Combine(Pack, Link, Code, Now, Next, Items.Count, List.Count);
    }
    /// <summary>장면의 지금 모습. base64 JPEG. 찍을 수 없으면 null</summary>
    public sealed record Shot(string Pack, string Ref, string? Jpg) : FromHost { [JsonPropertyOrder(-1)] public string T => "shot"; }
    public sealed record Apps(int Rev, int Part, int Parts, IReadOnlyList<App> Items) : FromHost { [JsonPropertyOrder(-1)] public string T => "apps"; }
    public sealed record Icon(string Ref, string? Png) : FromHost { [JsonPropertyOrder(-1)] public string T => "icon"; }
    public sealed record LeaseConfirm(int Epoch, string Key, long Ms) : FromHost { [JsonPropertyOrder(-1)] public string T => "lease.confirm"; }
    public sealed record LeaseChallenge(int Epoch, string Nonce) : FromHost { [JsonPropertyOrder(-1)] public string T => "lease.challenge"; }
    public sealed record LeaseRefused(int Epoch, string Code) : FromHost { [JsonPropertyOrder(-1)] public string T => "lease.refused"; }
    public sealed record LeaseEnded(int Epoch, string Code) : FromHost { [JsonPropertyOrder(-1)] public string T => "lease.ended"; }
    public sealed record ActionResult(int Id, string State, string? Code, string? Key = null, long? Us = null) : FromHost { [JsonPropertyOrder(-1)] public string T => "result"; }
    public sealed record RecordState(int Req, string State, string? Chord, string? Action, string? Code) : FromHost { [JsonPropertyOrder(-1)] public string T => "record.state"; }
    public sealed record CalReport(string Run, int Leg, bool Settled, CalCount Gained, CalCount Lost, bool? Hub, bool? Keyboard, bool? Speaker, bool? Tablet) : FromHost { [JsonPropertyOrder(-1)] public string T => "cal.report"; }
    public sealed record Activity : FromHost { public string T => "activity"; }
    public sealed record Beat : FromHost { public string T => "beat"; }
    public sealed record Bye(string Code) : FromHost { [JsonPropertyOrder(-1)] public string T => "bye"; }
}

public sealed record Usb(string? Cal, long Gen, string Hub, string Keyboard);
public sealed record Focus(long Epoch, long Window, Focus.FrontApp? App, string Link, string? Mode, long ModeEpoch, int Map)
{
    public sealed record FrontApp(string Ref, string Name, string? Pack, string State);
}
public sealed record Input(bool Text, bool Ime, string? Lock);
public sealed record MapItem(string? Chord, string Via, string? Code = null, string? Label = null);
public sealed record AudioReport(AudioReport.Endpoint? Output, string Speaker, IReadOnlyList<AudioReport.Choice> Choices, bool Switchable, AudioReport.Microphone? Mic,
    IReadOnlyList<AudioReport.Channel>? Mixer = null, AudioReport.Player? Spotify = null)
{
    public sealed record Channel(string Ref, string Name, int Volume, bool Muted);
    public sealed record Player(long Gen, string Title, string Artist, bool Playing, bool Previous, bool Toggle, bool Next, int? ElapsedSec = null, int? DurationSec = null);
    public sealed record Endpoint(string Ref, long Gen, string Name, string Kind, bool Shared, int? Volume, bool? Muted, bool CanVolume, bool CanMute);
    public sealed record Choice(string Ref, string Name, string Kind);
    public sealed record Microphone(string Ref, long Gen, string Name, bool? Live, bool CanMute);

    // 보기 전용 연결에 재생 기록과 프로그램별 소리 세션 식별자를 남기지 않는다.
    internal AudioReport ForTablet(string? role, bool ready) =>
        role == "control" && ready || Mixer == null && Spotify == null ? this : this with { Mixer = null, Spotify = null };

    public bool Equals(AudioReport? o) => o is not null && Output == o.Output && Speaker == o.Speaker && Switchable == o.Switchable && Mic == o.Mic
        && Spotify == o.Spotify && (Mixer == o.Mixer || Mixer != null && o.Mixer != null && Mixer.SequenceEqual(o.Mixer)) && Choices.SequenceEqual(o.Choices);
    public override int GetHashCode() => HashCode.Combine(Output, Speaker, Switchable, Mic, Choices.Count);
}
public sealed record Metrics(int? Cpu = null, int? Gpu = null, double[]? Ram = null, double[]? Vram = null, int? Temp = null, int? Disk = null);
public sealed record Job(string Id, string App, string Kind, string State, int? Done, int? Total, string Unit, long? ElapsedMs, long AgeMs);
public sealed record Node(string Id, string Name, string State, int? Storage, Text? Detail, long? AgeMs);
public sealed record App(string Ref, string Name, string? Pack, bool Icon, string State, bool Running, string? Link);
public sealed record CalCount(int Hub, int Keyboard, int Mouse, int Speaker, int Other);

public abstract record ToHost
{
    public sealed record Hello(int[] V, string Tablet, string Name, string App, string Proof) : ToHost;
    public sealed record Pair(int[] V, string Tablet, string Name, string App, string Key, string Proof, string? Token = null) : ToHost;
    public sealed record PairNonce(string Nonce) : ToHost;
    public sealed record PairAccept : ToHost;
    public sealed record Resync : ToHost;
    public sealed record Probe(string Id) : ToHost;
    public sealed record Want(bool Metrics, bool Activity, string? Skin = null, bool? Dark = null) : ToHost;
    public sealed record Beat : ToHost;
    public sealed record LeaseRequest(int Epoch, string Basis) : ToHost;
    public sealed record LeaseAnswer(int Epoch, string Nonce) : ToHost;
    public sealed record LeaseRelease(int Epoch) : ToHost;
    // 속성은 이 안의 형식과 같은 이름을 쓸 수 없다. 통신에서는 둘 다 action이다.
    public sealed record Action(
        int Id, int Epoch, string Nonce, [property: JsonPropertyName("action")] string Name,
        long? Focus = null, long? Mode = null, int? Map = null, Args? Args = null) : ToHost;
    public sealed record AppSet(string Ref, string State) : ToHost;
    public sealed record IconGet(string Ref) : ToHost;
    public sealed record ShotGet(string Pack, string Ref) : ToHost;
    public sealed record Record(int Req, string Label, string? Ref = null) : ToHost;
    public sealed record RecordCancel(int Req) : ToHost;
    public sealed record ShortcutPropose(IReadOnlyList<ShortcutPropose.Item> Items) : ToHost
    {
        public sealed record Item([property: JsonPropertyName("action")] string Name, string Chord, string Label, string? Pack = null, string? Ref = null);
    }
    public sealed record CalBegin(string Run) : ToHost;
    public sealed record CalMark(string Run, int Leg) : ToHost;
    public sealed record CalEnd(string Run, bool Accept, string Basis) : ToHost;
}
public sealed record Args(string? Ref = null, long? Gen = null, int? Value = null, bool? On = null);

/// <summary>컴퓨터 쪽의 읽고 쓰기</summary>
public static class HostWire
{
    /// <summary>false면 형식이 다르다. 그 연결을 끊는다. 모르는 종류면 true이고 m은 null이다.</summary>
    public static bool Read(string text, int limit, out ToHost? m)
    {
        m = null;
        if (Over(text, limit)) return false;
        var bytes = System.Text.Encoding.UTF8.GetBytes(text); if (!Sound(bytes)) return false;
        try
        {
            using var doc = JsonDocument.Parse(bytes);
            var o = doc.RootElement;
            if (o.ValueKind != JsonValueKind.Object || !o.TryGetProperty("t", out var t) || t.ValueKind is JsonValueKind.Object or JsonValueKind.Array) return false;
            if (t.ValueKind != JsonValueKind.String) return true;
            var w = Json.Wire;
            m = t.GetString() switch
            {
                "hello" => o.Deserialize(w.Hello),
                "pair" => o.Deserialize(w.Pair),
                "pair.nonce" => o.Deserialize(w.PairNonce),
                "pair.accept" => new ToHost.PairAccept(),
                "resync" => new ToHost.Resync(),
                "probe" => o.Deserialize(w.Probe),
                "want" => o.Deserialize(w.Want),
                "beat" => new ToHost.Beat(),
                "lease.request" => o.Deserialize(w.LeaseRequest),
                "lease.answer" => o.Deserialize(w.LeaseAnswer),
                "lease.release" => o.Deserialize(w.LeaseRelease),
                "action" => o.Deserialize(w.Action),
                "app.set" => o.Deserialize(w.AppSet),
                "icon.get" => o.Deserialize(w.IconGet),
                "shot.get" => o.Deserialize(w.ShotGet),
                "record" => o.Deserialize(w.Record),
                "record.cancel" => o.Deserialize(w.RecordCancel),
                "shortcut.propose" => o.Deserialize(w.ShortcutPropose),
                "cal.begin" => o.Deserialize(w.CalBegin),
                "cal.mark" => o.Deserialize(w.CalMark),
                "cal.end" => o.Deserialize(w.CalEnd),
                _ => null,
            };
            return m is not ToHost.ShortcutPropose p || !p.Items.Contains(null!);
        }
        catch (JsonException) { return false; }
    }
    /// <summary>
    /// 바깥에서 온 글을 읽어도 되는가. 깊이가 64를 넘지 않고, 짝이 없는 대리 문자나 64비트 실수에 담기지 않는 수가 없다. 읽지 않는 칸에 있어도 같다.
    /// JsonDocument는 그 글자를 꺼낼 때에야 잘못을 안다. 세 언어가 같은 글만 받도록 읽기 전에 훑는다. 사례는 contract/vectors/json.json에 있다.
    /// </summary>
    internal static bool Sound(ReadOnlySpan<byte> text)
    {
        if (!System.Text.Unicode.Utf8.IsValid(text)) return false;
        try
        {
            var r = new Utf8JsonReader(text);
            while (r.Read())
                if (r.TokenType == JsonTokenType.Number) { if (!r.TryGetDouble(out var n) || !double.IsFinite(n)) return false; }
                else if (r.ValueIsEscaped) _ = r.GetString();
            return true;
        }
        catch (Exception e) when (e is JsonException or InvalidOperationException) { return false; }
    }

    public static string Write(FromHost m) => JsonSerializer.Serialize(m, m.GetType(), Json.Wire);

    /// <summary>UTF-8로 적으면 limit바이트를 넘는가. 대개는 글자 수만 보고 안다.</summary>
    internal static bool Over(string text, int limit) => text.Length > limit || text.Length * 3L > limit && System.Text.Encoding.UTF8.GetByteCount(text) > limit;

    /// <summary>화면에 그대로 나가는 이름. 제어 문자와 글의 방향을 뒤집는 문자를 빼고 UTF-16으로 max자까지. 이모지를 반으로 자르지 않는다. 태블릿과 같은 규칙이다.</summary>
    public static string Tidy(string text, int max)
    {
        var t = string.Concat(text.Where(c => !char.IsControl(c) && c is not (>= '\u202A' and <= '\u202E' or >= '\u2066' and <= '\u2069'))).Trim();
        return t.Length <= max ? t : t[..(char.IsHighSurrogate(t[max - 1]) ? max - 1 : max)].Trim();
    }
}
