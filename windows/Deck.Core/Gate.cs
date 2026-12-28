namespace Deck;

/// <summary>사용자가 이 컴퓨터의 키보드로 기록했거나 승인한 단축키. Ref가 null이면 어느 앱에서나 쓴다.</summary>
public sealed record UserKey(string Chord, string Label, string? Ref = null);

/// <summary>
/// 이 컴퓨터에서 앱 하나에 쓰는 동작표. 태블릿에 보내는 map과 실행 직전의 검사가 같은 값을 쓴다.
/// 화면에 보인 단축키와 실제로 보내는 단축키가 달라질 수 없다.
/// </summary>
public sealed class Keymap(Os os)
{
    public Os Os => os;
    public OrderedDictionary<string, UserKey> User { get; } = [];
    /// <summary>앱의 키 설정에서 읽은 값. 동작 → 단축키. 값이 null이면 사용자가 그 단축키를 지웠다.</summary>
    public Dictionary<string, string?> Changed { get; private set; } = [];

    /// <summary>다른 프로그램이 전역 단축키로 먼저 가져가는 조합. 눌러도 앞에 있는 앱에 닿지 않고 그 프로그램이 움직인다.</summary>
    public HashSet<string> Taken { get; private set; } = [];

    /// <summary>달라졌으면 true</summary>
    public bool Take(IReadOnlySet<string> taken) { if (Taken.SetEquals(taken)) return false; Taken = [.. taken]; return true; }
    /// <summary>달라졌으면 true</summary>
    public bool Set(IReadOnlyDictionary<string, string?> changed)
    {
        if (Changed.Count == changed.Count && changed.All(p => Changed.TryGetValue(p.Key, out var v) && v == p.Value)) return false;
        Changed = new(changed);
        return true;
    }

    /// <summary>제 표가 따로 있는 앱인가. 쓰기로 했거나 공통 동작의 조합이 다른 앱이다. 나머지는 모두 표 하나를 함께 쓴다.</summary>
    public static bool Apart(Focus.FrontApp app) => app.State == "active" || Packs.Of(app.Pack)?.Common is { Count: > 0 };

    public OrderedDictionary<string, MapItem> Items(Focus.FrontApp? app, bool linked)
    {
        var own = app is { State: "active" } ? Packs.Of(app.Pack) : null;
        var result = new OrderedDictionary<string, MapItem>();
        // 떨어져서 조종하는 동작은 표에 없다. 앞에 있는 앱과 상관없고 지금 모습은 live가 알려 준다.
        void Add(Pack p) { foreach (var (name, a) in p.Actions) if (!a.Far) { var id = p.Id + "." + name; result[id] = Item(id, app?.Pack, linked && p == own)!; } }
        var common = Packs.All["common"];
        if (own is not null && own != common) Add(own);
        Add(common);
        foreach (var (id, k) in User) if (k.Ref is null || app is { State: "active" } && k.Ref == app.Ref) result[id] = Own(k);
        return result;
    }
    /// <summary>기록한 뒤에 규칙이 바뀌어 이제는 보내면 안 되는 조합일 수도 있다.</summary>
    private MapItem Own(UserKey k) => Chord.Parse(k.Chord, os) is { Blocked: false } ? new MapItem(k.Chord, "keys", Label: k.Label) : new MapItem(null, "none", "unsupported_os", k.Label);

    /// <summary>문자 단축키로 보내거나 앱 안에서 실행하는 동작인가. 그러면 글자 칸과 한글 상태를 정확히 알아야 한다.</summary>
    public bool Typing(string id, string? pack, bool linked) => Packs.Action(id) is not { Command: true } && Item(id, pack, linked) is { } i && Typing(i);
    public bool Typing(MapItem i) => i.Via == "link" || i.Via == "keys" && Chord.Parse(i.Chord!, os) is { Typing: true };

    /// <summary>이 동작을 pack의 앱에서 지금 어떤 방법으로 실행하는가. 모르는 동작이거나 표에 없는 동작이면 null</summary>
    public MapItem? Item(string id, string? pack, bool linked)
    {
        if (User.TryGetValue(id, out var u)) return Own(u);
        if (Packs.Action(id) is not { Far: false } a) return null;
        if (a.Os is not null && Os.Of(a.Os) != os) return new MapItem(null, "none", "unsupported_os");
        if (a.Host is not null) return new MapItem(null, "host");
        var usual = Packs.Chord(id, pack, os, out var absent);
        if (absent) return new MapItem(null, "none", "not_in_app");
        // 앱에서 바꿔 둔 단축키라도 읽을 수 없거나 보내면 안 되는 조합이면 없는 것으로 본다.
        var chord = Changed.TryGetValue(id, out var c) ? c : usual;
        if (chord is not null && Chord.Parse(chord, os) is not { Blocked: false }) chord = null;
        if (a.Link && linked) return new MapItem(chord, "link");
        if (chord is null) return new MapItem(null, "none", a.Link ? "link_needed" : "unsupported_os");
        // 사용자가 직접 기록한 단축키는 막지 않는다. 그 프로그램을 부리려고 만든 것일 수 있다.
        return Taken.Contains(chord) ? new MapItem(chord, "none", "chord_taken") : new MapItem(chord, "keys");
    }
}

/// <summary>실행 직전에 새로 읽은 이 컴퓨터의 상태</summary>
/// <param name="Held">키보드에서 지금 눌려 있는 수정 키</param>
/// <param name="Apps">보관함의 앱 → 상태</param>
/// <param name="Recent">최근 1초 동안 받은 명령 수</param>
/// <param name="Lives">떨어져서 조종하는 앱의 팩 → 지금 모습</param>
/// <param name="SpotifyRef">일반 앱으로 등록했던 Spotify도 기존 권한을 유지한다.</param>
public sealed record Now(Focus Focus, Input Input, IReadOnlyList<string> Held, IReadOnlyDictionary<string, string> Apps, AudioReport? Audio, int Recent, IReadOnlyDictionary<string, FromHost.Live> Lives, string SpotifyRef = "windows:spotify");

/// <summary>명령을 실행하는 방법. 새로 생기면 실행하는 쪽이 받아 줄 때까지 빌드되지 않는다.</summary>
public enum Way { Keys, Link, Host, Audio }

public abstract record Verdict
{
    /// <param name="Chord">Keys일 때 누를 조합</param>
    public sealed record Run(Way Way, Chord? Chord = null) : Verdict;
    /// <param name="Key">눌려 있어서 막은 수정 키</param>
    public sealed record No(string Code, string? Key = null) : Verdict;
}

/// <summary>
/// 명령을 실행하기 직전의 마지막 검사. 태블릿이 이미 같은 조건을 봤어도 여기서 처음부터 다시 본다.
/// 하나라도 다르면 실행하지 않는다. contract/vectors/gate.json이 기준이다.
/// </summary>
public sealed class Gate(Keymap keymap)
{
    /// <summary>lease는 자격 검사의 결과. null이면 유효하다.</summary>
    public Verdict Judge(ToHost.Action a, string? lease, Now now)
    {
        static Verdict No(string code) => new Verdict.No(code);
        if (lease is not null) return No(lease);
        if (now.Recent >= Limits.ActionsPerSecond) return No("rate_limited");
        if (a.Name.StartsWith("host.", StringComparison.Ordinal)) return Host(a.Name, a.Args ?? new Args(), now);

        var known = a.Name.Contains(':') ? null : Packs.Action(a.Name);
        if (known is { Far: true }) return Far(known, a.Name, a.Args ?? new Args(), now);
        var mine = keymap.User.GetValueOrDefault(a.Name);
        if (known is null && !a.Name.StartsWith("user.", StringComparison.Ordinal)) return No("update_host");
        if (known is null && mine is null) return No("not_approved");
        var scope = known?.Scope ?? (mine!.Ref is null ? "foreground" : "app");
        var focus = now.Focus;

        if (scope != "host")
        {
            if (focus.App is not { } app || a.Focus != focus.Epoch) return No("focus_changed");
            if (app.State == "blocked") return No("app_blocked");
            if (scope == "app")
            {
                if (known is not null ? app.Pack != Packs.Split(a.Name).Pack : mine!.Ref != app.Ref) return No("focus_changed");
                if (app.State != "active") return No("not_approved");
            }
            if (a.Map != focus.Map) return No("keys_changed");
            // 열린 프로젝트가 없으면 받은 키를 버리는 앱이다. 사용자가 기록한 키는 바로 그 창에서 쓰려는 것일 수 있어 막지 않는다.
            if (known is not null && scope == "app" && focus is { Link: "on", Mode: null } && Packs.Of(app.Pack) is { Blank: true }) return No("no_project");
            if (known?.Modes is { } modes)
            {
                if (focus.Link == "on" && (a.Mode != focus.ModeEpoch || !modes.Contains(Mode(app.Pack, focus.Mode)))) return No("mode_changed");
                if (focus.Link == "lost") return No("link_lost");
            }
        }

        var item = keymap.Item(a.Name, focus.App?.Pack, linked: focus.Link == "on" && scope == "app")!;
        // 연동이 있어야만 하는 동작이다. 끊긴 것은 곧 돌아온다. 새로 깔라고 하지 않는다.
        if (item.Code is not null) return No(item.Code == "link_needed" && focus.Link == "lost" ? "link_lost" : item.Code);
        if (item.Via == "host" && scope == "host") return new Verdict.Run(Way.Host);

        if (now.Input.Lock is not null) return No(now.Input.Lock);
        if (item.Via == "host") return new Verdict.Run(Way.Host);
        // 앱 안에서 실행해도 열려 있던 글자 칸은 쓰던 글자를 잃을 수 있다. 한글 상태와 눌린 수정 키는 상관없다.
        if (item.Via == "link") return now.Input.Text ? No("text_input") : new Verdict.Run(Way.Link);
        if (Chord.Parse(item.Chord!, keymap.Os) is not { } chord) return No("unsupported_os");
        if (now.Input.Text && chord.Typing && known is not { Command: true }) return No("text_input");
        if (now.Input.Ime && chord.Composing && known is not { Command: true }) return No("ime_active");
        if (now.Held.Count > 0) return new Verdict.No("modifiers_held", now.Held[0]);
        return new Verdict.Run(Way.Keys, chord);
    }

    /// <summary>
    /// 떨어져서 조종하는 동작. 그 앱이 앞에 있는지, 글자를 쓰는 중인지, 어떤 키가 눌려 있는지는 상관없다. 그 앱의 연동이 알려 준 모습만 본다.
    /// 뒤집으라는 말은 받지 않는다. 바라는 상태가 적혀 있어야 한다.
    /// </summary>
    private static Verdict Far(PackAction known, string id, Args args, Now now)
    {
        static Verdict No(string code) => new Verdict.No(code);
        var (pack, name) = Packs.Split(id);
        if (now.Lives.GetValueOrDefault(pack) is not { } live) return No("link_off");
        if (live.Link != "on") return No(live.Code ?? (live.Link == "none" ? "link_off" : "link_lost"));
        var item = live.Items.GetValueOrDefault(name);
        // 고르는 것에 붙은 까닭은 지금 내보낼 수 없다는 뜻이다. 다음에 내보내려고 올려 두는 것은 된다.
        if (item?.Code is { } code && !(known.List && args.On == false)) return No(code);
        if ((known.List || known.Lit is not null) && args.On is null || known.List && args.Ref is null) return No("update_host");
        if (known.Lit is not null && item?.On is null) return No("observing");
        if (known.List)
        {
            if (live.List.All(c => c.Ref != args.Ref)) return No("choice_gone");
            // 다음에 내보내려고 올려 두는 자리는 그런 방식일 때만 있다.
            if (args.On == false && live.Next is null) return No("mode_changed");
        }
        return new Verdict.Run(Way.Link);
    }

    private static string Mode(string? pack, string? state) => state is null ? "" : Packs.Of(pack)?.Modes.FirstOrDefault(m => m.Link?.Contains(state) == true)?.Id ?? "";

    private static Verdict Host(string name, Args a, Now now)
    {
        static Verdict No(string code) => new Verdict.No(code);
        static Verdict Audio(bool ok, string code) => ok ? new Verdict.Run(Way.Audio) : No(code);
        var o = now.Audio?.Output is { } x && x.Ref == a.Ref && x.Gen == a.Gen ? x : null;
        var channel = a.Gen is not null && a.Gen == now.Audio?.Output?.Gen && now.Audio?.Mixer?.Any(c => c.Ref == a.Ref) == true;
        var player = now.Apps.GetValueOrDefault(now.SpotifyRef) == "active" && now.Audio?.Spotify is { } p && p.Gen == a.Gen ? p : null;
        var m = now.Audio?.Mic is { } y && y.Ref == a.Ref && y.Gen == a.Gen ? y : null;
        return name switch
        {
            "host.app.volume" => a.Value is not (>= 0 and <= 100) ? No("update_host") : Audio(channel, "endpoint_changed"),
            "host.app.mute" => a.On is null ? No("update_host") : Audio(channel, "endpoint_changed"),
            "host.spotify.previous" => Audio(player?.Previous == true, "choice_gone"),
            "host.spotify.play" => Audio(player?.Toggle == true && a.On is not null, "choice_gone"),
            "host.spotify.next" => Audio(player?.Next == true, "choice_gone"),
            "host.volume" => a.Value is not (>= 0 and <= 100) ? No("update_host") : o is null ? No("endpoint_changed") : Audio(o.CanVolume, "output_no_volume"),
            "host.mute" => a.On is null ? No("update_host") : o is null ? No("endpoint_changed") : Audio(o.CanMute, "output_no_volume"),
            "host.mic" => a.On is null ? No("update_host") : m is null ? No("endpoint_changed") : Audio(m.CanMute, "mic_unreadable"),
            "host.output" => now.Audio?.Switchable != true ? No("output_switch_unsupported") : Audio(now.Audio.Choices.Any(c => c.Ref == a.Ref), "endpoint_changed"),
            "host.output.open" => new Verdict.Run(Way.Host),
            "host.focus" => a.Ref is not null && now.Apps.GetValueOrDefault(a.Ref) == "active" ? new Verdict.Run(Way.Host) : No("not_approved"),
            "host.open" => a.Ref is not null && now.Apps.GetValueOrDefault(a.Ref) is "active" or "excluded" ? new Verdict.Run(Way.Host) : No("not_approved"),
            _ => No("update_host"),
        };
    }
}
