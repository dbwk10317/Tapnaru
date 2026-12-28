using Windows.Win32;
using Windows.Win32.Foundation;
using Windows.Win32.UI.Accessibility;
using Windows.Win32.UI.Input.KeyboardAndMouse;
using Windows.Win32.UI.WindowsAndMessaging;

namespace Deck.Pc;

/// <summary>
/// 진짜 Windows. 물을 때마다 새로 읽고, 부탁받은 것만 한다. 판단은 하지 않는다. 모두 판단하는 스레드에서 돈다.
/// 창, 세션, 전원의 알림은 다시 읽을 때가 됐다는 신호로만 쓴다.
/// </summary>
internal sealed class Desk : IDesk
{
    private const nuint Beat = 1;
    private const uint Every = 250;
    /// <summary>글자 칸과 한글 상태를 미리 살피는 간격. 실행하기 직전에는 이와 상관없이 다시 본다.</summary>
    private const long Glance = 120, AppsEvery = 3000, CatalogEvery = 300_000, ScoutEvery = 60_000;
    private static readonly WINEVENTPROC Seen = (_, _, _, _, _, _, _) => current?.Stir();
    [ThreadStatic] private static Desk? current;

    private readonly Setup setup;
    private readonly Net net;
    private readonly Programs programs;
    private readonly IReadOnlyList<ILink> links;
    private readonly Sound sound;
    private readonly Processes processes = new();
    private readonly Foreground foreground;
    private readonly Eyes eyes = new();
    private readonly Gauge gauge = new();
    private readonly Outposts outposts;
    private readonly Quota quota;
    private readonly Recorder recorder;
    private readonly List<IDisposable> hooks = [];
    private Runner runner = null!;
    private Pane pane = null!;
    private IDisposable? display;
    private Host? host;

    // 알림으로 아는 상태
    private long sessionsAt;
    private bool locked, dark, connected, typing, measuring, watchingSessions;
    /// <summary>
    /// 절전에 들어간다는 알림을 받았다. 실제로 잠들기까지 몇 초가 걸리는데, 그사이에 다시 붙은 태블릿이 누른 것을 받지 않는다.
    /// 깨어난 알림이 오면 풀린다. 잠들지 못했을 때를 위해, 깨어 있는 채로 이 박자가 지나도 풀린다. 잠든 동안에는 박자가 뛰지 않는다.
    /// </summary>
    private int dozing;
    internal static int Doze { get; set; } = 40;
    private Sight sight = Sight.Mute;
    private object? sightOf;
    private int glancing;
    private long lookedAt = long.MinValue / 2, cataloguedAt = long.MinValue / 2, scoutedAt = long.MinValue / 2;
    /// <summary>팩과 앱의 키 설정에 있는 조합, 그 가운데 다른 프로그램이 먼저 가져가는 것</summary>
    private Chord[] chords = []; private HashSet<string> taken = [];

    /// <summary>알림을 받는 창. 시험에서 알림을 보내 본다.</summary>
    internal HWND Handle => pane.Handle;
    /// <summary>창이 열려 있다. 태블릿이 없어도 앱 목록과 지켜보는 장비를 살핀다. 어느 스레드에서나 정한다.</summary>
    public volatile bool Shown;
    /// <summary>지켜보는 장비의 마지막 상태. 어느 스레드에서나 읽는다.</summary>
    public IReadOnlyList<Node> Nodes => outposts.List();
    /// <summary>지켜보는 장비나 앱의 작업이 달라졌다. 판단하는 스레드에서 부른다.</summary>
    public Action? Observed { get; set; }

    public Desk(Setup setup, Net net, Programs programs, IReadOnlyList<ILink> links)
    {
        this.setup = setup; this.net = net; this.programs = programs; this.links = links;
        foreground = new Foreground(processes);
        sound = new Sound(() => runner?.Changed());
        outposts = new Outposts(() => runner?.OnThread(Observe)); quota = new Quota(list => runner?.Post(h => h.Usage(list)));
        recorder = new Recorder(c => runner.Post(h => h.Captured(c)));
    }

    public void Begin(Runner to, IEnumerable<string> savedRefs)
    {
        programs.Remember(savedRefs);
        runner = to; current = this;
        pane = new Pane(Hear);
        PInvoke.WTSRegisterSessionNotification(pane.Handle, 0);
        display = Station.PowerOf(pane.Handle);
        foreach (var (from, until) in new (uint, uint)[] { (3, 7), (0x10, 0x11), (0x14, 0x17), (0x20, 0x20) })
            hooks.Add(PInvoke.SetWinEventHook(from, until, null, Seen, 0, 0, PInvoke.WINEVENT_OUTOFCONTEXT | PInvoke.WINEVENT_SKIPOWNPROCESS));
        locked = Station.Locked();
        programs.WatchMenu(Environment.GetFolderPath(Environment.SpecialFolder.Programs), Environment.GetFolderPath(Environment.SpecialFolder.CommonPrograms));
        foreach (var l in links) l.Begin(new Ears(runner.OnThread, () => { runner.Changed(); runner.AppsChanged(); }, Observe, Learn, () => { runner.AppsChanged(); Observed?.Invoke(); }, () => Show(l)));
        setup.Changed += () => runner.OnThread(Set); Set();
        PInvoke.SetTimer(pane.Handle, Beat, Every, null);
    }
    public void Dispose()
    {
        foreach (var h in hooks) h.Dispose();
        display?.Dispose();
        if (!pane.Handle.IsNull) { PInvoke.WTSUnRegisterSessionNotification(pane.Handle); pane.Dispose(); }
        recorder.Dispose(); outposts.Dispose(); quota.Dispose(); gauge.Dispose(); eyes.Dispose(); sound.Dispose(); processes.Dispose();
        foreach (var l in links) l.Dispose();
        current = null;
    }

    // ── 알림 ──

    /// <summary>앞 창이나 메뉴, 대화상자가 바뀌었다.</summary>
    private void Stir() { runner.Changed(); if (connected) programs.Look(catalog: false); }

    private nint? Hear(uint message, nuint w, nint l)
    {
        switch (message)
        {
            case PInvoke.WM_TIMER when w == Beat: Pulse(); return 0;
            case PInvoke.WM_WTSSESSION_CHANGE: locked = Station.Locked(); runner.Changed(); return 0;
            case PInvoke.WM_POWERBROADCAST:
                if (w == PInvoke.PBT_APMSUSPEND) { dozing = Doze; runner.Post(h => h.Shutdown("asleep")); }
                else if (w == PInvoke.PBT_APMRESUMEAUTOMATIC || w == PInvoke.PBT_APMRESUMESUSPEND || w == PInvoke.PBT_APMRESUMECRITICAL) dozing = 0;
                else if (w == PInvoke.PBT_POWERSETTINGCHANGE && Station.Display(l) is { } on) dark = !on;
                locked = Station.Locked(); runner.Changed();
                return 1;
        }
        return null;
    }

    /// <summary>알림이 오지 않는 것들을 가끔 살핀다.</summary>
    private void Pulse()
    {
        var now = Environment.TickCount64;
        if (dozing > 0 && --dozing == 0) runner.Changed();
        quota.Look(measuring, setup.Now.Metrics);
        var busy = connected || Shown;
        if (programs.MenuDue(now) || now - cataloguedAt >= (busy ? CatalogEvery : 4 * CatalogEvery)) { cataloguedAt = lookedAt = now; programs.Look(catalog: true); }
        if (watchingSessions && !locked && !dark && now >= sessionsAt)
        {
            sessionsAt = now + 1500;
            sound.Poll(host?.SpotifyEnabled == true);
        }
        if (!busy) return;
        if (now - lookedAt >= AppsEvery) { lookedAt = now; programs.Look(catalog: false); locked = Station.Locked(); if (connected && !locked) Scout(now); }
        outposts.Look();
    }
    /// <summary>
    /// 다른 프로그램이 전역 단축키로 가져가는 조합을 살핀다. 누르기 전에 잠그고, 그 프로그램이 놓으면 푼다.
    /// 해 보는 동안 사용자가 바로 그 조합을 누르면 앱에 닿지 않으므로 전부 보는 일은 드물게 한다. 이미 가져간 것은 다시 해 봐도 등록되지 않아 자주 보아도 된다.
    /// </summary>
    private void Scout(long now)
    {
        var all = now - scoutedAt >= ScoutEvery; if (!all && taken.Count == 0) return; if (all) scoutedAt = now;
        var next = chords.Where(c => (all || taken.Contains(c.Text)) && Typist.Taken(c)).Select(c => c.Text).ToHashSet();
        if (taken.SetEquals(next)) return;
        taken = next; runner.Post(h => h.TakeKeys(next));
    }

    public void Rest(Host host)
    {
        this.host = host;
        var on = host.Connected; var ahead = foreground.App;
        if (on != connected) { connected = on; if (on) { lookedAt = Environment.TickCount64; programs.Look(catalog: false); scoutedAt = long.MinValue / 2; if (!locked) Scout(lookedAt); } }
        foreach (var l in links) l.Watch(on || Shown, ahead);
        if (watchingSessions != host.WatchSessions)
        {
            watchingSessions = host.WatchSessions;
            if (watchingSessions) sessionsAt = 0;
            else sound.Forget();
        }
        measuring = host.Measuring; typing = host.Typing;
        if (typing) Peek();
    }
    /// <summary>글자 칸과 한글 상태를 뒤에서 살펴 둔다. 앱이 바쁘면 오래 걸리므로 판단하는 스레드에서 기다리지 않는다.</summary>
    private void Peek()
    {
        if (foreground.App is not { Settled: true } a || Interlocked.CompareExchange(ref glancing, 1, 0) != 0) return;
        var pack = PackOf(a);
        _ = Task.Run(async () =>
        {
            var s = eyes.Look(a, pack, Eyes.Calm); await Task.Delay((int)Glance).ConfigureAwait(false); Volatile.Write(ref glancing, 0);
            // 잠깐 답하지 않는다고 화면의 키를 잠그지 않는다. 누르면 그때 다시 묻는다.
            runner.OnThread(() => { if (Equals(sightOf, a.Key) && (!s.Known || sight == s)) return; sight = s; sightOf = a.Key; runner.Changed(); });
        });
    }
    private string? PackOf(Foreground.Ahead a) => a.Process is { } p ? programs.Of(p).Pack : null;

    // ── 상태 ──

    public HostCard Card => new(setup.Now.Id, setup.Now.Name, "windows", Station.Form, App.Version);
    public long Now() => Station.Now();
    public long Wall() => DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
    public string Lang() => App.Lang(setup.Now.Lang);
    public string Network() => net.State;
    public string Random() => Chance.Text(24);
    public IReadOnlyList<string> Addresses() => net.Addresses;
    public IReadOnlyList<string> Features() => ["host.focus"];
    public IReadOnlyList<UsbNode> Devices() => [];
    public string Screen() => dozing > 0 ? "asleep" : locked ? "locked" : dark ? "asleep" : "ready";

    public Front? Front()
    {
        foreground.Look();
        if (locked || foreground.App is not { Process: { } p } a) return null;
        var program = programs.Of(p); var link = links.FirstOrDefault(l => l.Pack == program.Pack);
        if (link is null)
        {
            var pack = program.Pack;
            if (pack is null && Packs.OfWindow(a.Class) is { } shape) { pack = shape.Id; programs.Learn(program.Ref, pack); }
            return new Front(a.Key, program.Ref, program.Name, pack) { Root = a.Root };
        }
        var (state, mode) = link.Of(p.Id);
        return new Front(a.Key, program.Ref, program.Name, program.Pack, state, mode) { Root = a.Root };
    }
    public Input Input(bool exact)
    {
        if (locked) return new Input(false, false, null);                                // 화면 상태가 이미 막는다.
        var why = foreground.Lock ?? (Foreground.Reachable() ? null : "secure_input");
        if (exact && why is null && foreground.App is { } a)
        {
            var seen = eyes.Look(a, PackOf(a)); if (seen.Known || !Equals(sightOf, a.Key)) { sight = seen; sightOf = a.Key; }
            // 지금 답하지 않는 앱에는 앞서 들은 답으로 문자를 누르지 않는다.
            if (!seen.Known) why = "app_busy";
        }
        // 아직 살피지 않은 앱이면 글자를 쓰는 중으로 본다. 곧 살핀 값으로 바뀐다.
        var known = Equals(sightOf, foreground.App?.Key);
        // 한글 상태는 키를 넣는 동안만 영문으로 바꾸면 되므로 막을 까닭이 아니다.
        return typing || exact ? new Input(known ? sight.Text : true, known && sight is { Ime: true, Hangul: false }, why) : new Input(false, false, why);
    }
    public IReadOnlyList<string> Held() => Typist.Held();
    private static readonly IReadOnlySet<string> NoNodes = new HashSet<string>();
    public Heard Audio() => new(sound.Now.Report, null, NoNodes);
    public IReadOnlyList<Seen> Apps() => [.. programs.List().Select(a => links.FirstOrDefault(l => l.Pack == a.Pack) is { } l ? a with { Link = l.Card.Told(l.Up) } : a)];
    public string? Icon(string app) => programs.Icon(app);
    public Metrics? Metrics() => setup.Now.Metrics ? gauge.Read() : null;

    private void Set() { outposts.Set(setup.Now.Nodes); Learn(); runner.Changed(); }
    /// <summary>연동이 알려 준 키 설정</summary>
    public void Learn()
    {
        var keys = new Dictionary<string, string?>();
        foreach (var l in links) foreach (var (id, chord) in l.Keys) keys[id] = chord;
        chords = [.. Packs.All.Values.SelectMany(p => p.Actions.Values.Select(a => a.Win).Concat(p.Common?.Values.Select(c => c?.Win) ?? [])).Concat(keys.Values).OfType<string>().Distinct().Select(c => Chord.Parse(c, Os.Windows)).OfType<Chord>().Where(c => !c.Blocked)];
        runner.Post(h => h.LearnKeys(keys));
    }
    public void Observe() { runner.Post(h => h.Observed([.. links.SelectMany(l => l.Jobs)], outposts.List())); Observed?.Invoke(); }
    /// <summary>떨어져서 조종하는 앱의 지금 모습</summary>
    private void Show(ILink l) { if (l is ILive live) runner.Post(h => h.Live(live.Now)); }
    public void Teach() { Learn(); Observe(); foreach (var l in links) Show(l); }

    // ── 실행 ──

    public void Execute(Verdict.Run how, ToHost.Action a, Action<Done> done)
    {
#pragma warning disable CS8524 // 이름 없는 값은 생기지 않는다. 이름 있는 방법을 빠뜨리면 CS8509로 빌드가 멈춘다.
        Action run = how.Way switch
        {
            Way.Keys => () => done(Type(how.Chord!, own: a.Name.StartsWith("user.", StringComparison.Ordinal))),
            Way.Link when Packs.Owner(a.Name) is not null => () => Afar(a, done),
            Way.Link => () => Inside(a.Name, done),
            Way.Audio => () => sound.Set(a, r => runner.OnThread(() => done(r))),
            Way.Host => () => Open(a, done),
        };
#pragma warning restore CS8524
        run();
    }
    private ILive? LiveOf(string pack) => links.OfType<ILive>().FirstOrDefault(l => l.Pack == pack);
    /// <summary>다른 앱을 쓰는 동안에도 부리는 앱. 앞에 있는 창은 상관없다. 달라진 모습을 먼저 보내고 결과를 보낸다.</summary>
    private void Afar(ToHost.Action a, Action<Done> done)
    {
        var (pack, name) = Packs.Split(a.Name);
        if (LiveOf(pack) is { } l) l.Press(name, a.Args ?? new Args(), r => runner.OnThread(() => done(r))); else done(new Done("failed", "link_lost"));
    }
    public void Shot(string pack, string item, Action<string?> done) { if (LiveOf(pack) is { } l) l.Shoot(item, jpg => runner.OnThread(() => done(jpg))); else done(null); }
    /// <summary>앱 안의 연동에 부탁한다. 글자 칸이나 대화상자가 열렸는지는 판단하는 쪽이 바로 앞에서 새로 물었다. 그사이에 창이 바뀌었는지만 본다.</summary>
    private void Inside(string action, Action<Done> done)
    {
        if (foreground.App is not { } app || links.FirstOrDefault(l => l.Pack == Packs.Split(action).Pack) is not { } link) { done(new Done("failed", "link_lost")); return; }
        if (!foreground.Still) { done(new Done("cancelled", "focus_changed")); return; }
        link.Run(app.Key.Process, action, r => done(r.State == "key" ? Hand(app, link, action) : r));
    }
    /// <summary>옮기는 도중에 회전을 부탁한 것처럼, 앱이 지금은 키로만 받는 때</summary>
    private Done Hand(Foreground.Ahead app, ILink link, string action)
    {
        if (foreground.App?.Key != app.Key) return new Done("cancelled", "focus_changed");
        if (Typist.Held() is [var held, ..]) return new Done("cancelled", "modifiers_held", held);
        return (link.Keys.TryGetValue(action, out var own) ? own : Packs.Action(action)?.Win) is { } c && Chord.Parse(c, Os.Windows) is { Blocked: false } chord ? Type(chord) : new Done("failed", "app_refused");
    }
    /// <param name="own">사용자가 직접 기록한 단축키. 다른 프로그램을 부리려고 만든 것일 수 있어 겹쳐도 누른다.</param>
    private Done Type(Chord chord, bool own = false)
    {
        // 살핀 뒤 여기까지 오는 사이에 창이 바뀌었으면 보내지 않는다.
        if (!foreground.Still) return new Done("cancelled", "focus_changed");
        // 방금 켜진 프로그램이 가져갔을 수 있다. 다음 박자에 다시 살펴 화면의 키도 잠근다.
        if (!own && Typist.Taken(chord)) { scoutedAt = lookedAt = long.MinValue / 2; return new Done("cancelled", "chord_taken"); }
        return Typist.Press(chord, chord.Composing && sight.Hangul && Equals(sightOf, foreground.App?.Key)) ? new Done("sent") : new Done("failed", "send_blocked");
    }
    private void Open(ToHost.Action a, Action<Done> done)
    {
        void Back(Done r) => runner.OnThread(() => done(r));
        switch (a.Name is "host.open" or "host.focus" or "host.output.open" ? a.Name : Packs.Action(a.Name)?.Host)
        {
            case "host.focus": programs.Focus(a.Args!.Ref!, Back); break;
            case "host.open": programs.Open(a.Args!.Ref!, Back); break;
            case "host.output.open": programs.Run("ms-settings:sound", Back); break;
            case "capture.region": Capture(Keys.Of("S"), "image", "&rectangle&enabledModes=All"); break;
            case "capture.video": Capture(Keys.Of("R"), "video", ""); break;
            case "folder.work" when setup.Now.Folder is { } folder: programs.Run(folder, Back); break;
            case "folder.work": programs.Open("windows:explorer", Back); break;
            case "window.last": programs.Back(foreground.Trail, Back); break;
            case "windows.overview": done(Shortcut(Win, Keys.Of("Tab"))); break;
            case "windows.desktop": done(Shortcut(Win, Keys.Of("D"))); break;
            case "window.left": done(foreground.Still ? Shortcut(Win, Keys.Of("Left")) : new Done("cancelled", "focus_changed")); break;
            case "window.right": done(foreground.Still ? Shortcut(Win, Keys.Of("Right")) : new Done("cancelled", "focus_changed")); break;
            case "window.maximize": done(Window(WINDOW_STYLE.WS_MAXIMIZEBOX, h => PInvoke.IsZoomed(h) ? SHOW_WINDOW_CMD.SW_RESTORE : SHOW_WINDOW_CMD.SW_MAXIMIZE)); break;
            case "window.minimize": done(Window(WINDOW_STYLE.WS_MINIMIZEBOX, _ => SHOW_WINDOW_CMD.SW_MINIMIZE)); break;
            case "desktop.previous": done(Shortcut(Keys.Of("Ctrl"), Win, Keys.Of("Left"))); break;
            case "desktop.next": done(Shortcut(Keys.Of("Ctrl"), Win, Keys.Of("Right"))); break;
            case "media.toggle": done(Shortcut(new Keys.Code((ushort)VIRTUAL_KEY.VK_MEDIA_PLAY_PAUSE, 0x22, true))); break;
            case "media.previous": done(Shortcut(new Keys.Code((ushort)VIRTUAL_KEY.VK_MEDIA_PREV_TRACK, 0x10, true))); break;
            case "media.next": done(Shortcut(new Keys.Code((ushort)VIRTUAL_KEY.VK_MEDIA_NEXT_TRACK, 0x19, true))); break;
            case "screen.lock": done(PInvoke.LockWorkStation() ? new Done("done") : new Done("failed", "app_refused")); break;
            case "search.open": done(Shortcut(Win, Keys.Of("S"))); break;
            case "emoji.open": done(Shortcut(Win, Keys.Of("Period"))); break;
            case "clipboard.history": done(Shortcut(Win, Keys.Of("V"))); break;
            case "dictation.start": done(Shortcut(Win, Keys.Of("H"))); break;
            default: done(new Done("failed", "update_host")); break;
        }
        // 키로 부르면 사용자가 Windows에서 정해 둔 대로 열린다. 관리자 권한 창 앞에서는 Windows가 키를 버리므로 주소로 부른다.
        void Capture(Keys.Code key, string what, string more)
        {
            var r = Shortcut(Win, Keys.Of("Shift"), key);
            if (r.Code == "elevated_window") programs.Run($"ms-screenclip://capture/{what}?api-version=1.2&auto-save&user-agent={App.Name}{more}", Back); else done(r);
        }
    }

    private static readonly Keys.Code Win = new((ushort)VIRTUAL_KEY.VK_LWIN, 0x5B, true);
    /// <summary>Windows가 듣는 키를 누른다. 다른 수정 키가 눌려 있으면 뜻이 달라지고, 관리자 권한 창이 앞에 있으면 Windows가 말없이 버린다.</summary>
    private Done Shortcut(params ReadOnlySpan<Keys.Code> keys)
    {
        foreground.Look();
        if (foreground.Lock == "elevated_window") return new Done("cancelled", "elevated_window");
        if (!Foreground.Reachable()) return new Done("cancelled", "secure_input");
        if (Typist.Held() is [var held, ..]) return new Done("cancelled", "modifiers_held", held);
        return Typist.Press(keys) ? new Done("sent") : new Done("failed", "send_blocked");
    }
    /// <summary>앞에 있는 앱의 창을 바꾼다. 그 단추(need)가 없는 창은 바꾸지 않는다.</summary>
    private Done Window(WINDOW_STYLE need, Func<HWND, SHOW_WINDOW_CMD> to)
    {
        if (foreground.App is not { Window: var h } || !foreground.Still) return new Done("cancelled", "focus_changed");
        var able = ((WINDOW_STYLE)PInvoke.GetWindowLong(h, WINDOW_LONG_PTR_INDEX.GWL_STYLE) & need) != 0;
        return able && PInvoke.ShowWindowAsync(h, to(h)) ? new Done("done") : new Done("failed", "app_refused");
    }

    // ── 사용자가 이 컴퓨터에서 답할 때 ──

    public void Ask(Ask? what) => recorder.Listen(what is Deck.Ask.Record);
}
