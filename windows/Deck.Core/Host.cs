namespace Deck;

/// <summary>
/// 컴퓨터 쪽 프로그램의 판단 전부. 기준은 android/host의 Kotlin 구현이고 순서까지 그대로 따른다.
/// contract/vectors/host.json의 기록을 되풀이해 한 글자까지 같은지 확인한다.
///
/// 스레드 하나에서만 부른다. 운영체제의 알림은 <see cref="Changed"/>로 모은다. 알림의 내용을 믿지 않고 상태를 새로 읽는다.
/// 명령을 실행하기 직전과 확인 요청에 답할 때도 새로 읽는다. 알림이 늦거나 프로그램이 멈췄다 깨어나도 옛 상태로 실행하지 않는다.
/// 밖에서 부르는 함수는 모두 <see cref="Settle"/>로 끝난다.
/// </summary>
public sealed class Host
{
    internal static readonly int[] Version = [1, 0];
    private static readonly HashSet<string> None = [];
    /// <summary>직접 고르기를 확인하는 키. 혼자 누르면 앞에 있는 앱에서 아무 일도 일어나지 않는 키여야 한다.</summary>
    public const string ConfirmKey = "Shift";
    private const long MetricsEvery = 1000, Quiet = 2000;
    private const int MostEntries = 50, AppsPerPart = 120, MostProposals = 100;

    private readonly IMachine machine;
    private readonly string spki;
    private readonly Action<HostSaved> save;
    internal HostSaved Saved { get; private set; }
    private readonly Keymap keymap;
    internal Keymap Shortcuts => keymap;
    private readonly Gate gate;
    private readonly List<Session> sessions = [];
    private readonly OrderedDictionary<string, HostLease> leases = [];

    // 마지막으로 읽은 상태
    internal UsbWatch Usb { get; }
    private string screen = "ready";
    public bool Paused { get; private set; }
    private object? ahead;
    /// <summary>앞에 왔던 창과 그때의 epoch. 마지막에 온 것이 뒤에 있다.</summary>
    private readonly List<(object Root, long First)> known = [];
    private Focus focus = new(0, 0, null, "none", null, 0, 0);
    private Input input = new(false, false, null);
    private AudioReport? audio;
    // 전용 팩이 생기기 전에 등록한 앱도 해당 사용자가 저장한 별칭과 권한을 그대로 따른다.
    private string spotifyRef = "windows:spotify";
    public bool SpotifyEnabled => Saved.Apps.GetValueOrDefault(spotifyRef) == "active";
    /// <summary>공유 스피커가 여기 있어야 하는데 보이지 않기 시작한 시각</summary>
    private long? missingAt;
    internal IReadOnlyList<App> Apps { get; private set; } = [];
    private int appsRev;
    private IReadOnlyList<Job> jobs = [];
    private IReadOnlyList<Node> nodes = [];
    private long observedAt;
    /// <summary>이 컴퓨터가 아는 에이전트의 사용량. 아직 읽지 못했으면 null</summary>
    private IReadOnlyList<Agent>? agents;
    private long agentsAt;
    internal long UsageRevision { get; private set; }
    internal IReadOnlyList<Agent>? CurrentAgents()
    {
        var more = machine.Now() - agentsAt;
        return agents?.Select(a => a.After(more)).ToList();
    }
    /// <summary>떨어져서 조종하는 앱의 팩 → 지금 모습. 연동을 켜지 않았어도 그렇다고 알려 준다.</summary>
    private readonly OrderedDictionary<string, FromHost.Live> lives = new(Packs.Far.Select(p => KeyValuePair.Create(p.Id, new FromHost.Live(p.Id, "none", "link_off", new Dictionary<string, FromHost.Live.Item>(), [], null, null))));
    private readonly Queue<long> accepted = [];

    private sealed record Sheet(Focus.FrontApp? App, bool Linked, int Rev, OrderedDictionary<string, MapItem> Items, bool Typing);
    /// <summary>앱 → 동작표. 등록하지 않은 앱이 함께 쓰는 공통 표의 이름은 빈 문자열이다.</summary>
    private readonly OrderedDictionary<string, Sheet> sheets = [];
    private int revs;

    // 이전 호스트와 공유하는 규약 시험에서만 과거 장치 메시지를 재생한다.
    internal bool LegacyDevices { get; }

    public Host(IMachine machine, string spki, HostSaved saved, Action<HostSaved> save, bool legacyDevices = false)
    {
        LegacyDevices = legacyDevices;
        if (!legacyDevices && saved.Boundary is not null) saved = saved with { Boundary = null };
        this.machine = machine; this.spki = spki; this.save = save; Saved = saved;
        keymap = new Keymap(Os.Of(machine.Card.Os));
        LearnUser();
        gate = new Gate(keymap);
        Usb = new UsbWatch(saved.Boundary, r => Control()?.Send(r), b => Store(Saved with { Boundary = b }));
        Read(None); List();
    }

    private HostCard Card => machine.Card;
    private void Store(HostSaved next) { Saved = next; save(next); }
    private void LearnUser() { foreach (var (id, k) in Saved.User) keymap.User[id] = k; }

    // ── 상태 읽기 ──

    /// <summary>무엇이든 바뀌었다는 알림. 새로 읽고 달라진 것만 보낸다. replugged는 그 사이 떨어졌다 붙은 USB 장치</summary>
    public void Changed(IReadOnlySet<string>? replugged = null) { Read(replugged ?? None); Publish(); Settle(); }
    public void AppsChanged() { if (List()) foreach (var s in sessions.ToList()) s.Apps(); }
    /// <summary>앞에 있는 앱의 표에 문자 단축키가 있고 그것을 보는 태블릿이 있는가. 아니면 글자 칸과 한글 상태를 살피지 않아도 된다.</summary>
    public bool Typing => Connected && sheets.Values.Any(s => s.Rev == focus.Map && s.Typing);
    /// <summary>등록한 태블릿이 붙어 있는가</summary>
    public bool Connected => sessions.Any(s => s.Ready);
    // 두 컴퓨터에 동시에 연결해도 선택한 쪽에서만 앱별 소리와 곡 정보를 확인한다.
    internal bool WatchSessions => !Paused && screen == "ready" && Control()?.Tablet is { } t && LeaseOf(t.Id)?.Holding is not null;
    /// <summary>앱이 하는 일과 지켜보는 장비. AgeMs는 지금 이 순간의 값이다.</summary>
    public void Observed(IReadOnlyList<Job> jobs, IReadOnlyList<Node> nodes)
    {
        if (jobs.SequenceEqual(this.jobs) && nodes.SequenceEqual(this.nodes)) return;
        this.jobs = jobs; this.nodes = nodes; observedAt = machine.Now();
        foreach (var s in sessions.ToList()) s.Info();
    }

    /// <summary>부하와 사용량을 보고 있는 태블릿이 있는가. 없으면 사용량을 읽지 않는다.</summary>
    public bool Measuring => sessions.Any(s => s.Measuring);
    /// <summary>새로 읽은 에이전트의 사용량. 시각은 지금 이 순간의 값이다. 이 컴퓨터에서 읽을 수 없으면 빈 목록</summary>
    public void Usage(IReadOnlyList<Agent> agents)
    {
        if (agents.Count == 0 && this.agents is { Count: 0 }) return;
        this.agents = agents; agentsAt = machine.Now(); UsageRevision++;
        foreach (var s in sessions.ToList()) if (s.Ready) s.Send(new FromHost.Info(Agents: agents));
    }

    /// <summary>떨어져서 조종하는 앱의 모습이 달라졌다.</summary>
    public void Live(FromHost.Live m)
    {
        if (!lives.TryGetValue(m.Pack, out var before) || before == m) return;
        lives[m.Pack] = m;
        foreach (var s in sessions.ToList()) if (s.Ready) s.Send(m);
    }

    internal FromHost.Live LiveOf(string pack) => lives[pack];

    /// <param name="action">지금 실행하려는 동작</param>
    private void Read(IReadOnlySet<string> replugged, string? action = null)
    {
        Usb.Seen(machine.Devices(), machine.Now(), replugged);
        screen = machine.Screen();
        Look(machine.Front());
        input = machine.Input(exact: action is not null && keymap.Typing(action, focus.App?.Pack, focus.Link == "on"));
        // 소리와 상관없는 명령은 소리를 읽느라 늦어지지 않는다.
        if (action is null || action.StartsWith("host.", StringComparison.Ordinal)) Hear();
        Env();
    }
    /// <summary>공유 스피커는 허브보다 늦게 나타난다. 기다리는 동안과 끝내 오지 않은 것을 구별해 알린다.</summary>
    private void Hear()
    {
        var now = machine.Now();
        var h = machine.Audio(); var id = Usb.SpeakerId;
        var there = id is not null && h.Nodes.Contains(id);
        if (!Usb.SpeakerDue || there) missingAt = null; else missingAt ??= now;
        var speaker = there ? "here" : missingAt is not { } at ? "none" : now - at < Limits.Speaker ? "pending" : "absent";
        audio = h.Report with {
            Spotify = SpotifyEnabled && !Paused && screen == "ready" ? h.Report.Spotify : null,
            Mixer = !Paused && screen == "ready" ? h.Report.Mixer : null,
            Output = h.Report.Output is { } o ? o with { Shared = id is not null && h.Node == id } : null, Speaker = speaker };
    }
    private void Env()
    {
        var env = new HostEnv(Paused, screen, Usb.Usb.Cal, Usb.Boundary?.Basis ?? "hub", Usb.Usb.Hub, Usb.Usb.Keyboard, Usb.Usb.Gen);
        foreach (var l in leases.Values) l.Update(env);
    }

    private void Look(Front? f)
    {
        var app = f is null ? null : new Focus.FrontApp(f.Ref, f.Name, f.Pack, Saved.Apps.GetValueOrDefault(f.Ref) ?? "available");
        var link = f?.Link ?? "none";
        var sheet = SheetOf(app, link == "on");
        var epoch = focus.Epoch + (Equals(f?.Window, ahead) ? 0 : 1); long first = 0;
        if (f is not null)
        {
            var i = known.FindIndex(k => k.Root.Equals(f.Root)); first = i < 0 ? epoch : known[i].First;
            if (i >= 0) known.RemoveAt(i);
            known.Add((f.Root, first)); if (known.Count > Limits.Windows) known.RemoveAt(0);
        }
        focus = new Focus(
            epoch, first, app, link, f?.Mode,
            focus.ModeEpoch + (link != focus.Link || f?.Mode != focus.Mode ? 1 : 0), sheet.Rev);
        ahead = f?.Window;
    }
    /// <summary>앱 하나의 동작표. 내용이 달라질 때만 새 번호를 준다.</summary>
    private Sheet SheetOf(Focus.FrontApp? app, bool linked)
    {
        var own = app is not null && Keymap.Apart(app) ? app : null;
        var items = keymap.Items(own, linked && own is { State: "active" });
        if (sheets.TryGetValue(own?.Ref ?? "", out var old) && old.Items.Count == items.Count && items.All(i => old.Items.TryGetValue(i.Key, out var was) && was == i.Value)) return old;
        return sheets[own?.Ref ?? ""] = new Sheet(own, linked, ++revs, items, items.Values.Any(keymap.Typing));
    }
    /// <summary>단축키나 앱의 등록 상태가 바뀌었다. 태블릿이 이미 받은 표까지 다시 계산한다.</summary>
    private void KeysChanged()
    {
        // 표는 처음 만든 순서대로 다시 센다. 번호와 보내는 순서가 구현마다 같아야 한다.
        foreach (var s in sheets.Values.ToList())
        {
            var app = s.App is { } a ? a with { State = Saved.Apps.GetValueOrDefault(a.Ref) ?? "available" } : null;
            if (app is null || Keymap.Apart(app)) SheetOf(app, s.Linked); else sheets.Remove(app.Ref);
        }
        Look(machine.Front()); Publish();
    }

    // Windows가 팩의 실행 파일을 직접 식별한 경우만 자동으로 쓴다.
    // 제목으로 추측한 앱이나 일반 프로그램은 사용자가 직접 추가한다.
    private static Pack? KnownProgram(string id) =>
        id.StartsWith("windows:", StringComparison.Ordinal) ? Packs.OfProgram(id[8..] + ".exe") : null;

    private bool List()
    {
        var seen = machine.Apps();
        // 자동 등록하는 앱은 사용자가 고르지 않아도 전용 배열을 쓴다. 처음 본 때 적어 두고 그 뒤로는 사용자가 정한 대로 둔다.
        var given = seen.Where(a => !Saved.Apps.ContainsKey(a.Ref) && Packs.Of(a.Pack) is { } pack &&
            (pack.Always || !LegacyDevices && pack == KnownProgram(a.Ref))).ToList();
        if (given.Count > 0) { Store(given.Aggregate(Saved, (s, a) => s with { Apps = s.Apps.With(a.Ref, "active"), Names = s.Names.With(a.Ref, a.Name) })); KeysChanged(); }
        var next = seen.Select(a => new App(a.Ref, a.Name, a.Pack, a.Icon, Saved.Apps.GetValueOrDefault(a.Ref) ?? "available", a.Running, a.Link)).ToList();
        if (next.SequenceEqual(Apps)) return false;
        spotifyRef = next.FirstOrDefault(a => a.Pack == "spotify" && a.Running)?.Ref
            ?? next.FirstOrDefault(a => a.Pack == "spotify")?.Ref ?? "windows:spotify";
        Apps = next; appsRev++;
        return true;
    }

    private void Publish() { foreach (var s in sessions.ToList()) s.Publish(); }

    // ── 연결 ──

    /// <summary>새 연결. 돌려준 <see cref="Session"/>으로 받은 글자와 끊김을 알린다.</summary>
    public Session Connect(ISocket socket)
    {
        var s = new Session(this, socket);
        // 인사를 마치지 않은 연결이 쌓이면 오래된 것부터 끊는다. 사용자가 숫자를 견주고 있는 연결은 밀려나지 않는다.
        if (sessions.Count(x => !x.Settled) >= Limits.Strangers) sessions.First(x => !x.Settled).End();
        sessions.Add(s);
        s.Send(new FromHost.Challenge(Version, Card.Id, s.Nonce));
        return s;
    }
    private Session? Control() => sessions.FirstOrDefault(s => s.Tablet?.Role == "control");

    internal ToHost.Want? TabletLook => Control()?.Look;

    public sealed class Session
    {
        private readonly Host host;
        private readonly ISocket socket;
        internal string Nonce { get; }
        public PairedTablet? Tablet { get; private set; }
        internal bool Ready => Tablet is not null;
        /// <summary>인사를 마쳤거나 사용자가 숫자를 견주고 있다.</summary>
        internal bool Settled => Ready || host.Window?.Session == this;
        private readonly long openedAt;
        private long heardAt, saidAt, seq, metricsAt, activityAt = long.MinValue / 2;
        private FromHost.Context? sent;
        private readonly Dictionary<string, int> maps = [];
        /// <summary>실행한 명령과 그 결과. 결과가 null이면 앱의 답을 기다리는 중</summary>
        private readonly OrderedDictionary<int, (ToHost.Action Action, FromHost.ActionResult? Result)> done = [];
        private ToHost.Want want = new(false, false);
        internal ToHost.Want? Look => want.Dark.HasValue && Presentation.HasSkin(want.Skin) ? want : null;
        /// <summary>장면의 모습을 찍는 중이다. 한 번에 한 장만 찍는다.</summary>
        private bool shooting;

        internal Session(Host host, ISocket socket)
        {
            this.host = host; this.socket = socket;
            Nonce = host.machine.Random();
            openedAt = heardAt = saidAt = host.machine.Now();
        }
        private bool Open => host.sessions.Contains(this);
        private HostLease Lease => host.leases[Tablet!.Id];

        internal long WakeAt => !Settled ? openedAt + Limits.Hello : Math.Min(Math.Min(heardAt + Limits.Silent, saidAt + Limits.Beat), want.Metrics ? metricsAt + MetricsEvery : long.MaxValue);

        internal void Send(FromHost m) { if (Open) { saidAt = host.machine.Now(); socket.Send(HostWire.Write(m)); } }
        internal void End() { if (host.sessions.Remove(this)) { Gone(); socket.Close(); } }
        internal void Bye(string code) { Send(new FromHost.Bye(code)); End(); }
        private void Reject(string code) { Send(new FromHost.Reject(code)); End(); }

        public void Closed() { if (host.sessions.Remove(this)) Gone(); host.Settle(); }
        private void Gone()
        {
            // 끊긴 연결의 자격, 기록, 비교는 그 자리에서 끝난다.
            if (Tablet is { } t)
            {
                host.leases.GetValueOrDefault(t.Id)?.Close();
                if (host.Saved.Tablets.Any(x => x.Id == t.Id))
                {
                    host.Store(host.Saved with { Tablets = [.. host.Saved.Tablets.Select(x => x.Id == t.Id ? x with { Seen = host.machine.Wall() } : x)] });
                    // 같은 태블릿이 새 연결로 바꿔 탔으면 끊긴 것이 아니다.
                    if (!host.Up(t.Id)) host.Note("link", "down", name: t.Name);
                }
            }
            if (host.Recording?.Session == this) host.Recording = null;
            if (host.Window?.Session == this) host.Window = new Pairing(host.Window.Token, host.Window.Until);
        }

        internal void Tick(long now)
        {
            if (!Settled) { if (now >= openedAt + Limits.Hello) End(); }
            else if (now - heardAt >= Limits.Silent) End();
            else
            {
                if (want.Metrics && now >= metricsAt + MetricsEvery) { metricsAt = now; Send(new FromHost.Info(host.machine.Metrics())); }
                if (now - saidAt >= Limits.Beat) Send(new FromHost.Beat());
            }
        }

        public void Text(string text)
        {
            if (!Open) return;
            heardAt = host.machine.Now();
            if (!HostWire.Read(text, Ready ? Limits.MessageBytes : Limits.HelloBytes, out var m)) { End(); host.Settle(); return; }
            if (m is null) return;
            if (Ready) Known(m); else Stranger(m);
            host.Settle();
        }

        // 아직 누구인지 모른다.
        private void Stranger(ToHost m)
        {
            switch (m)
            {
                case ToHost.Hello h:
                    if (Older(h.V) is { } old) { Reject(old); return; }
                    var t = host.Saved.Tablets.FirstOrDefault(x => x.Id == h.Tablet);
                    if (t is null || !Proof.Verify(t.Key, h.Proof, "deck.1 hello", host.Card.Id, t.Id, Nonce, host.spki)) { host.Note("security", "stranger", within: Quiet); Reject("unpaired"); return; }
                    Welcome(t with { Name = Clean(h.Name) });
                    break;
                case ToHost.Pair p: Pair(p); break;
                case ToHost.PairNonce n when host.Window is { } w && w.Session == this && w.Theirs is null && Proof.Plain(n.Nonce):
                    host.Window = w with { Theirs = n.Nonce };
                    Send(new FromHost.PairReveal(w.Nonce!));
                    break;
                case ToHost.PairAccept when host.Window is { } w && w.Session == this && w.Theirs is not null:
                    host.Window = w with { Accepted = true };
                    host.Compared();
                    break;
            }
        }
        private static string? Older(int[] v) => v.Length > 0 && v[0] == Version[0] ? null : v.FirstOrDefault() > Version[0] ? "update_host" : "update_tablet";

        private void Pair(ToHost.Pair m)
        {
            if (Older(m.V) is { } old) { Reject(old); return; }
            if (host.Window is not { } w) { Reject("pair_expired"); return; }
            if (!Proof.Plain(m.Tablet) || !Proof.Verify(m.Key, m.Proof, "deck.1 pair", host.Card.Id, m.Tablet, Nonce, host.spki, m.Token ?? "")) { Reject("pair_denied"); return; }
            var t = new PairedTablet(m.Tablet, Clean(m.Name), m.Key, "");
            if (m.Token is not null)
            {
                // 토큰은 짐작할 수 없을 만큼 길다. 틀린 연결만 끊고 창은 그대로 둔다. 닫으면 옆 기기가 등록을 방해할 수 있다.
                if (!Proof.Same(m.Token, w.Token)) { Reject("pair_expired"); return; }
                Register(t); return;
            }
            if (w.Session is not null) { Reject("pair_denied"); return; }
            var mine = host.machine.Random();
            host.Window = w with { Session = this, Tablet = t, Nonce = mine };
            Send(new FromHost.PairCommit(Proof.Commit(host.spki, Proof.Hash(Proof.Decode(t.Key)), mine)));
        }

        internal void Register(PairedTablet t)
        {
            var others = host.Saved.Tablets.Where(x => x.Id != t.Id).ToList();
            host.Store(host.Saved with { Tablets = [.. others, t with { Role = others.Any(x => x.Role == "control") ? "observe" : "control", Paired = host.machine.Wall() }] });
            host.Window = null; host.Last = new Outcome("done", t.Name, null); host.Note("security", "paired", name: t.Name);
            // 태블릿은 이 연결을 닫고 새로 인사한다. 등록과 평소 연결이 같은 길을 지난다.
            Send(new FromHost.Paired()); End();
        }

        private void Welcome(PairedTablet t)
        {
            Tablet = t;
            var others = host.sessions.Where(s => s != this && s.Tablet?.Id == t.Id).ToList();
            if (others.Count == 0) host.Note("link", "up", name: t.Name);
            if (!host.Saved.Tablets.Contains(t)) host.Store(host.Saved with { Tablets = [.. host.Saved.Tablets.Select(x => x.Id == t.Id ? x with { Name = t.Name } : x)] });
            foreach (var s in others) s.Bye("replaced");
            if (!host.leases.TryGetValue(t.Id, out var lease))
                host.leases[t.Id] = lease = new HostLease(host.machine.Random, () => ConfirmKey, m => host.sessions.FirstOrDefault(s => s.Tablet?.Id == t.Id)?.Send(m));
            host.Read(None);
            Send(new FromHost.Welcome(host.machine.Random(), t.Role, lease.Highest, host.Card, host.machine.Addresses(), host.machine.Features()));
            foreach (var l in host.lives.Values) Send(l);
            Publish(full: true);
            Apps(); Info();
            if (host.CurrentAgents() is { } list) Send(new FromHost.Info(Agents: list));
        }

        // ── 상태 알리기 ──

        /// <summary>달라진 구획만 보낸다. 단축키 표는 그 번호를 쓰는 상태보다 먼저 간다.</summary>
        internal void Publish(bool full = false, string? probe = null)
        {
            if (!Ready) return;
            foreach (var (name, s) in host.sheets)
                if (!(maps.TryGetValue(name, out var rev) && rev == s.Rev) && (name.Length == 0 || maps.ContainsKey(name) || s.Rev == host.focus.Map))
                {
                    maps[name] = s.Rev;
                    Send(new FromHost.ActionMap(name.Length == 0 ? null : name, s.Rev, s.Items));
                }
            var old = full ? null : sent;
            var audio = host.audio?.ForTablet(Tablet?.Role, host.WatchSessions);
            var usb = host.Usb.Usb;
            var c = new FromHost.Context(
                0, full, probe,
                probe is not null || usb != old?.Usb ? usb : null, probe is not null || host.screen != old?.Screen ? host.screen : null,
                host.Paused != old?.Paused ? host.Paused : null, host.focus != old?.Focus ? host.focus : null, host.input != old?.Input ? host.input : null,
                Equals(audio, old?.Audio) ? null : audio);
            if (!full && probe is null && c is { Usb: null, Screen: null, Paused: null, Focus: null, Input: null, Audio: null }) return;
            sent = new FromHost.Context(0, true, null, usb, host.screen, host.Paused, host.focus, host.input, audio);
            Send(c with { Seq = ++seq });
        }
        internal void Apps()
        {
            if (!Ready) return;
            var parts = Math.Max(1, (host.Apps.Count + AppsPerPart - 1) / AppsPerPart);
            for (var i = 0; i < parts; i++) Send(new FromHost.Apps(host.appsRev, i + 1, parts, [.. host.Apps.Skip(i * AppsPerPart).Take(AppsPerPart)]));
        }
        internal void Info()
        {
            if (!Ready) return;
            var more = host.machine.Now() - host.observedAt;                             // 나이는 보내는 순간의 값이다.
            Send(new FromHost.Info(Jobs: [.. host.jobs.Select(j => j with { AgeMs = j.AgeMs + more })], Nodes: [.. host.nodes.Select(n => n with { AgeMs = n.AgeMs + more })]));
        }
        internal bool Watching => Ready && want.Activity;
        internal bool Measuring => Ready && want.Metrics;
        internal void Activity(long now) { if (Watching && now - activityAt >= 1000) { activityAt = now; Send(new FromHost.Activity()); } }

        // ── 태블릿의 요청 ──

        private void Known(ToHost message)
        {
            var now = host.machine.Now();
            var mine = Tablet!.Role == "control";
            switch (message)
            {
                case ToHost.Resync: foreach (var name in maps.Keys.ToList()) maps[name] = 0; Publish(full: true); break;
                case ToHost.Probe m:
                    host.Read(None);
                    foreach (var s in host.sessions.ToList()) if (s != this) s.Publish();
                    Publish(probe: m.Id);
                    break;
                case ToHost.Want m:
                    if (m.Metrics && !want.Metrics) metricsAt = now - MetricsEvery;
                    // 관찰 전용 태블릿의 테마는 반영하지 않는다. 알 수 없는 테마도 저장하지 않는다.
                    want = mine && Presentation.HasSkin(m.Skin) && m.Dark.HasValue ? m : new(m.Metrics, m.Activity);
                    break;
                case ToHost.IconGet m: Send(new FromHost.Icon(m.Ref, host.machine.Icon(m.Ref))); break;
                case ToHost.ShotGet m: Shoot(m); break;
                case ToHost.LeaseRequest m:
                    if (!mine) { Send(new FromHost.LeaseRefused(m.Epoch, "observe_only")); break; }
                    if (!host.LegacyDevices && m.Basis != "single") { Send(new FromHost.LeaseRefused(m.Epoch, "update_tablet")); break; }
                    host.Read(None); host.Publish(); Lease.Request(m.Epoch, m.Basis, now);
                    break;
                case ToHost.LeaseAnswer m: Lease.Answer(m.Epoch, m.Nonce, now); break;
                case ToHost.LeaseRelease m: Lease.Release(m.Epoch); break;
                case ToHost.Action m: Act(m, now); break;
                case ToHost.RecordCancel m: if (host.Recording is { } r && r.Session == this && r.Req == m.Req) host.Recording = null; break;
                // 아래는 제어 태블릿만 할 수 있다.
                case ToHost.AppSet m when mine: host.SetApp(m.Ref, m.State); break;
                case ToHost.Record m when mine: host.Begin(this, m, now); break;
                case ToHost.ShortcutPropose m when mine: host.Propose(m.Items); break;
                case ToHost.CalBegin m when host.LegacyDevices && mine && Proof.Plain(m.Run): host.Read(None); host.Usb.Begin(m.Run, now); host.Publish(); break;
                case ToHost.CalMark m when host.LegacyDevices && mine: host.Read(None); host.Usb.Mark(m.Run, m.Leg, now); host.Publish(); break;
                case ToHost.CalEnd m when host.LegacyDevices && mine: host.Usb.End(m.Run, m.Accept, m.Basis); host.Env(); host.Publish(); break;
            }
        }

        private void Shoot(ToHost.ShotGet m)
        {
            if (shooting || !(host.lives.TryGetValue(m.Pack, out var live) && live.Link == "on" && live.List.Any(c => c.Ref == m.Ref))) { Send(new FromHost.Shot(m.Pack, m.Ref, null)); return; }
            shooting = true;
            host.machine.Shot(m.Pack, m.Ref, jpg => { if (!shooting) return; shooting = false; Send(new FromHost.Shot(m.Pack, m.Ref, jpg?.Length <= LiveLimits.Shot ? jpg : null)); });
        }

        private void Act(ToHost.Action a, long now)
        {
            if (done.TryGetValue(a.Id, out var before))
            {
                if (before.Action != a) Send(new FromHost.ActionResult(a.Id, "cancelled", "duplicate_mismatch")); else if (before.Result is not null) Send(before.Result);
                return;
            }
            host.Read(None, action: a.Name); host.Publish();
            while (host.accepted.TryPeek(out var at) && now - at >= 1000) host.accepted.Dequeue();
            var verdict = host.gate.Judge(a, Tablet!.Role == "control" ? Lease.Check(a.Epoch, a.Nonce, now) : "observe_only",
                new Now(host.focus, host.input, host.machine.Held(), host.Saved.Apps, host.audio, host.accepted.Count, host.lives, host.spotifyRef));
            done[a.Id] = (a, null);
            if (done.Count > Limits.Results) done.RemoveAt(0);
            var app = a.Name is "host.focus" or "host.open" ? host.Apps.FirstOrDefault(x => x.Ref == a.Args?.Ref)?.Name :
                a.Name.StartsWith("host.", StringComparison.Ordinal) ? null : Packs.Owner(a.Name)?.Name.Ko ?? host.focus.App?.Name;
            var text = host.Named(a);
            var waiting = true;
            void Finish(Done r)
            {
                if (!waiting) return;
                waiting = false;
                var m = new FromHost.ActionResult(a.Id, r.State, r.Code, r.Key);
                if (done.ContainsKey(a.Id)) done[a.Id] = (a, m);
                host.Note("command", a.Name, text: text, result: r.State, code: r.Code, app: app, key: r.Key, within: Quiet); Send(m);
            }
            switch (verdict)
            {
                case Verdict.No n: Finish(new Done("cancelled", n.Code, n.Key)); break;
                case Verdict.Run r: host.accepted.Enqueue(now); host.machine.Execute(r, a, Finish); break;
            }
        }
    }

    // ── 등록 ──

    /// <summary>등록 창</summary>
    /// <param name="Session">숫자를 비교하고 있는 연결 하나</param>
    /// <param name="Yes">컴퓨터에서 같다고 했다.</param>
    /// <param name="Accepted">태블릿에서 같다고 했다.</param>
    internal sealed record Pairing(string Token, long Until, Session? Session = null, PairedTablet? Tablet = null, string? Nonce = null, string? Theirs = null, bool Yes = false, bool Accepted = false);
    /// <summary>끝난 등록의 결과. 창에서 닫을 때까지 보여 준다.</summary>
    internal sealed record Outcome(string Step, string? Tablet, string? Code);
    internal Pairing? Window { get; private set; }
    internal Outcome? Last { get; private set; }
    public bool PairingOpen => Window is not null;

    /// <summary>등록 창을 연다. 돌려주는 글자열을 QR로 보여 준다.</summary>
    public string OpenPairing()
    {
        Window?.Session?.End();
        Last = null;
        var w = new Pairing(machine.Random(), machine.Now() + Limits.Pair);
        Window = w; Settle();
        return LinkOf(w);
    }
    internal string LinkOf(Pairing w) =>
        $"deck://pair?v=1&h={Card.Id}&n={Uri.EscapeDataString(Card.Name)}&o={Card.Os}&a={string.Join(',', machine.Addresses().Take(4))}&k={spki}&t={w.Token}";
    /// <summary>사용자가 등록 창이나 그 결과를 닫았다.</summary>
    public void ClosePairing() { Shut(null); Settle(); }
    private void Shut(string? code)
    {
        var w = Window;
        Window = null; Last = w is not null && code is not null ? new Outcome("failed", w.Tablet?.Name, code) : null;
        if (Last is not null) Note("security", "pair", code: code);
        if (w?.Session is { } s) { s.Send(new FromHost.Reject(code ?? "pair_expired")); s.End(); }
    }
    /// <summary>사용자가 이 컴퓨터에서 숫자가 같다고(다르다고) 했다.</summary>
    public void Match(bool same)
    {
        if (Window is not { Theirs: not null } w) return;
        if (same) { Window = w with { Yes = true }; Compared(); } else Shut("pair_denied");
        Settle();
    }
    private void Compared() { if (Window is { Yes: true, Accepted: true } w) w.Session!.Register(w.Tablet!); }

    public void Role(string id, string role)
    {
        if (Saved.Tablets.FirstOrDefault(t => t.Id == id) is not { } t) return;
        if (role != t.Role) Note("security", role, name: t.Name);
        Store(Saved with { Tablets = [.. Saved.Tablets.Select(x => x.Id == id ? x with { Role = role } : role == "control" ? x with { Role = "observe" } : x)] });
        // 역할은 인사할 때 정해진다. 바뀐 태블릿은 다시 붙게 한다.
        foreach (var s in sessions.Where(s => s.Tablet is { } mine && Saved.Tablets.Any(x => x.Id == mine.Id && x.Role != mine.Role)).ToList()) s.Bye("replaced");
        Settle();
    }
    public void Remove(string id)
    {
        if (Saved.Tablets.FirstOrDefault(t => t.Id == id) is not { } t) return;
        Store(Saved with { Tablets = [.. Saved.Tablets.Where(x => x.Id != id)] }); Note("security", "removed", name: t.Name);
        foreach (var s in sessions.Where(s => s.Tablet?.Id == id).ToList()) s.Bye("unpaired");
        leases.Remove(id);
        Settle();
    }

    // ── 직접 고르기, 멈춤, 활동 ──

    public void Pause(bool on) { if (on != Paused) { Paused = on; Note("control", on ? "pause" : "resume"); Env(); Publish(); } Settle(); }
    public void Confirm(bool yes) { Read(None); Decide(yes); Publish(); Settle(); }
    /// <summary>
    /// 확인하는 키를 혼자 눌렀다 뗐다. place는 그 키보드가 달린 USB 장치(<see cref="UsbNode.Id"/>)이고 모르면 null이다.
    /// 공유 키보드가 이 컴퓨터에 와 있으면 그것으로 누른 것만 승인이다. 키보드가 정말 여기 있다는 증거가 되어야 하기 때문이다.
    /// </summary>
    public void Tapped(string? place) { Read(None); if (Usb.Keyboards.Count == 0 || Usb.Keyboards.Contains(place)) Decide(true); Publish(); Settle(); }
    private void Decide(bool yes) => leases.Values.FirstOrDefault(l => l.Confirming)?.Confirm(yes, machine.Now());
    /// <summary>사용자가 이 컴퓨터의 키보드나 마우스를 직접 썼다. 태블릿이 보낸 입력은 세지 않는다.</summary>
    public void Activity() { var now = machine.Now(); foreach (var s in sessions) s.Activity(now); }
    /// <summary>실제 입력이 있었는지 알고 싶어 하는 태블릿이 있는가. 아니면 입력 장치를 보지 않는다.</summary>
    public bool Watching => sessions.Any(s => s.Watching);

    // ── 앱과 단축키 ──

    /// <summary>앱에서 읽은 사용자의 키 설정(동작 → 단축키, 지웠으면 null)</summary>
    public void LearnKeys(IReadOnlyDictionary<string, string?> changed) { if (keymap.Set(changed)) KeysChanged(); }
    /// <summary>다른 프로그램이 먼저 가져가는 조합</summary>
    public void TakeKeys(IReadOnlySet<string> chords) { if (keymap.Take(chords)) KeysChanged(); }

    public void SetApp(string app, string state)
    {
        if (state is not ("active" or "excluded" or "blocked" or "available") || state != "available" && !Apps.Any(a => a.Ref == app) && !Saved.Apps.ContainsKey(app)) return;
        var current = Apps.FirstOrDefault(a => a.Ref == app);
        var name = current?.Name ?? Saved.Names.GetValueOrDefault(app);
        // 지운 전용 앱을 다음 검색이나 재설치 때 되살리지 않는다. 이름과 단축키는 남기지 않는다.
        var rememberChoice = !LegacyDevices && (current is not null || Saved.Apps.ContainsKey(app)) &&
            (KnownProgram(app) is not null || Packs.Of(current?.Pack) is { Always: true } or { Match.Windows.Length: > 0 });
        // 지우기로 한 앱은 기록한 단축키까지 지운다.
        Store(state == "available"
            ? Saved with { Apps = rememberChoice ? Saved.Apps.With(app, "available") : Saved.Apps.Without(app), Names = Saved.Names.Without(app), User = Saved.User.Filter(k => k.Value.Ref != app), Proposals = Saved.Proposals.Filter(k => k.Value.Ref != app) }
            : Saved with { Apps = Saved.Apps.With(app, state), Names = name is null ? Saved.Names : Saved.Names.With(app, name) });
        keymap.User.Clear(); LearnUser();
        KeysChanged(); AppsChanged();
    }

    internal sealed record Recorder(Session Session, int Req, string? Ref, string Label, long Until)
    {
        /// <summary>사용자가 누른 조합과 받을 수 없는 이유</summary>
        public Chord? Chord;
        public string? Code;
    }
    internal Recorder? Recording { get; private set; }

    /// <summary>단축키를 더 저장할 수 있는 수. 승인을 기다리는 것의 자리도 남겨 둔다.</summary>
    private int Room => Math.Max(0, Limits.Shortcuts - Saved.User.Count - Saved.Proposals.Count);
    private void Begin(Session s, ToHost.Record m, long now)
    {
        var no = m.Ref is not null && !Saved.Apps.ContainsKey(m.Ref) ? "not_approved" : Room == 0 ? "rec_full" : null;
        if (no is not null) { s.Send(new FromHost.RecordState(m.Req, "failed", null, null, no)); return; }
        Recording = new Recorder(s, m.Req, m.Ref, Clean(m.Label), now + Limits.Record);
        s.Send(new FromHost.RecordState(m.Req, "waiting", null, null, null));
    }
    /// <summary>기록 창이 떠 있는 동안 사용자가 이 컴퓨터의 키보드로 누른 조합. 받을 만한 조합을 보인 뒤에는 Enter가 승인, Esc가 취소다.</summary>
    public void Captured(string chord)
    {
        if (Recording is not { } r) return;
        if (r is { Chord: not null, Code: null } && chord == "Enter") { Recorded(r.Chord.Text); return; }
        if (r is { Chord: not null, Code: null } && chord == "Esc") { RecordDenied(); return; }
        r.Chord = Chord.Parse(chord, keymap.Os);
        r.Code = Refusal(r.Chord, chord);
        Settle();
    }
    public void Retry() { if (Recording is { } r) { r.Chord = null; r.Code = null; } Settle(); }
    /// <summary>읽을 수 없는 조합은 수정 키만 눌렀거나, Win처럼 앱이 쓰지 않는 수정 키를 함께 누른 것이다.</summary>
    private string? Refusal(Chord? c, string chord) => c is null && chord[(chord.LastIndexOf('+') + 1)..] is var last && (last == "Win" || keymap.Os.Modifiers.Contains(last)) ? "rec_modifier_only" : c is null || c.Blocked ? "rec_os_combo" : null;
    /// <summary>사용자가 받아들인 조합을 저장한다. 쓸 수 없는 조합이면 이유를 돌려주고 계속 기다린다.</summary>
    public string? Recorded(string chord)
    {
        if (Recording is not { } r) return "rec_timeout";
        var c = Chord.Parse(chord, keymap.Os);
        if (Refusal(c, chord) is { } code) return code;
        var random = machine.Random();
        var id = "user." + random[..Math.Min(10, random.Length)];
        Store(Saved with { User = Saved.User.With(id, new UserKey(c!.Text, r.Label, r.Ref)) }); LearnUser();
        Recording = null; Note("security", "recorded", name: r.Label);
        KeysChanged();                                              // 새 단축키가 담긴 표가 먼저 간다.
        r.Session.Send(new FromHost.RecordState(r.Req, "saved", c.Text, id, null));
        Settle();
        return null;
    }
    public void RecordDenied()
    {
        if (Recording is { } r) { Recording = null; r.Session.Send(new FromHost.RecordState(r.Req, "denied", null, null, "rec_denied")); }
        Settle();
    }

    private void Propose(IReadOnlyList<ToHost.ShortcutPropose.Item> items)
    {
        var next = Saved.Proposals;
        foreach (var i in items)
            if (i.Name.StartsWith("user.", StringComparison.Ordinal) && Proof.Plain(i.Name[5..]) && !Saved.User.ContainsKey(i.Name) && Chord.Parse(i.Chord, keymap.Os) is { Blocked: false }
                && (i.Ref is null || Saved.Apps.ContainsKey(i.Ref) || Apps.Any(a => a.Ref == i.Ref))) next = next.With(i.Name, new UserKey(i.Chord, Clean(i.Label), i.Ref));
        Store(Saved with { Proposals = new(next.Skip(Math.Max(0, next.Count - Math.Min(MostProposals, Room + Saved.Proposals.Count)))) });
    }
    public void Approve(string id, bool allow)
    {
        if (!Saved.Proposals.TryGetValue(id, out var k)) return;
        Store(Saved with { Proposals = Saved.Proposals.Without(id), User = allow ? Saved.User.With(id, k) : Saved.User }); LearnUser();
        Note("security", allow ? "approved" : "denied", name: k.Label);
        if (allow) KeysChanged();
        Settle();
    }
    /// <summary>사용자가 이 컴퓨터의 창에서 단축키를 지웠다. 태블릿의 단추는 남지만 더는 눌리지 않는다.</summary>
    public void Forget(string id)
    {
        if (!Saved.User.TryGetValue(id, out var k)) return;
        Store(Saved with { User = Saved.User.Without(id) }); keymap.User.Remove(id);
        Note("security", "forgotten", name: k.Label); KeysChanged(); Settle();
    }

    // ── 시간 ──

    /// <summary>다음에 <see cref="Tick"/>을 불러야 하는 시각</summary>
    public long? WakeAt
    {
        get
        {
            long? next = Least(Least(Window?.Until, Recording?.Until), Least(Usb.WakeAt, audio?.Speaker == "pending" ? missingAt + Limits.Speaker : null));
            foreach (var l in leases.Values) next = Least(next, l.WakeAt);
            foreach (var s in sessions) next = Least(next, s.WakeAt);
            return next;
        }
    }
    private static long? Least(long? a, long? b) => a is null ? b : b is null || a <= b ? a : b;

    public void Tick()
    {
        var now = machine.Now();
        Usb.Tick(now);
        foreach (var l in leases.Values) l.Tick(now);
        foreach (var s in sessions.ToList()) s.Tick(now);
        if (now >= Window?.Until) Shut("pair_expired");
        if (audio?.Speaker == "pending" && now >= missingAt + Limits.Speaker) { Hear(); Publish(); }
        if (Recording is { } r && now >= r.Until) { Recording = null; r.Session.Send(new FromHost.RecordState(r.Req, "failed", null, null, "rec_timeout")); }
        Settle();
    }

    public void Shutdown(string code) { foreach (var s in sessions.ToList()) s.Bye(code); Settle(); }

    private Ask? asked;
    private string? holder;
    /// <summary>한 번의 부름이 끝날 때마다. 제어가 시작되거나 끝난 것을 적고, 지금 물어야 할 것 하나만 띄운다.</summary>
    private void Settle()
    {
        var held = leases.FirstOrDefault(l => l.Value.Holding is not null).Key;
        if (held != holder)
        {
            if (holder is not null) Note("control", "end", name: Named(holder), code: leases.GetValueOrDefault(holder)?.Ended);
            if (held is not null) Note("control", "begin", name: Named(held));
            holder = held;
            if (audio is { Mixer: not null } or { Spotify: not null }) Publish();
        }
        var confirming = leases.FirstOrDefault(l => l.Value.Confirming).Key;
        Ask? next = Window is { Theirs: not null } w ? new Ask.Compare(w.Tablet!.Name, CodeOf(w))
            : confirming is not null ? new Ask.Confirm(Named(confirming) ?? "", ConfirmKey)
            : Recording is { } r ? new Ask.Record(Apps.FirstOrDefault(a => a.Ref == r.Ref)?.Name, r.Label) : null;
        if (next != asked) { asked = next; machine.Ask(next); }
    }
    internal string CodeOf(Pairing w) => Proof.Code(spki, Proof.Hash(Proof.Decode(w.Tablet!.Key)), w.Theirs!, w.Nonce!);
    private string? Named(string tablet) => Saved.Tablets.FirstOrDefault(t => t.Id == tablet)?.Name;

    /// <summary>제어를 맡은 태블릿</summary>
    internal PairedTablet? Controller => Saved.Tablets.FirstOrDefault(t => t.Role == "control");
    internal bool Up(string tablet) => sessions.Any(s => s.Tablet?.Id == tablet);
    internal HostLease? LeaseOf(string tablet) => leases.GetValueOrDefault(tablet);

    // ── 기록 ──

    /// <summary>기록 화면의 한 줄. 새것이 앞에 온다. 창 제목과 입력 내용은 담지 않는다.</summary>
    public sealed record Entry(int Id, string What, long At, string Kind, Text Text, string? Result, string? Code, string? App, string? Key = null);
    public LinkedList<Entry> Entries { get; } = [];
    private int noted;
    /// <summary>within(ms) 안에 같은 일이 잇달아 일어나면 줄을 늘리지 않고 마지막 줄을 고친다.</summary>
    private void Note(string kind, string what, string? name = null, Text? text = null, string? result = null, string? code = null, string? app = null, string? key = null, long within = 0)
    {
        var at = machine.Wall(); text ??= Texts.Log(what, name);
        if (Entries.First is { Value: var last } top && last.Kind == kind && last.What == what && at - last.At < within) { top.Value = last with { At = at, Text = text, Result = result, Code = code, App = app, Key = key }; return; }
        Entries.AddFirst(new Entry(++noted, what, at, kind, text, result, code, app, key));
        if (Entries.Count > MostEntries) Entries.RemoveLast();
    }
    /// <summary>기록에 적을 이름. 끄라고 한 동작은 끄는 이름으로, 고른 장면은 장면의 이름으로 적는다.</summary>
    private Text Named(ToHost.Action a)
    {
        if (Saved.User.TryGetValue(a.Name, out var u)) return new Text(u.Label, u.Label);
        if (a.Name.Contains(':') || Packs.Action(a.Name) is not { } known) return Texts.Action(a.Name);
        if (known.List && lives.TryGetValue(Packs.Split(a.Name).Pack, out var live) && live.List.FirstOrDefault(c => c.Ref == a.Args?.Ref) is { } c) return new Text(c.Name, c.Name);
        return a.Args?.On == false && known.Lit is { } lit ? lit.Label : known.Label;
    }

    private static string Clean(string name) => HostWire.Tidy(name, 24) is { Length: > 0 } s ? s : "-";
}
