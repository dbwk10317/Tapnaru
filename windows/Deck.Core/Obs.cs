using System.Diagnostics.CodeAnalysis;
using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using Live = Deck.FromHost.Live;

namespace Deck;

/// <summary>OBS의 설정 파일에 적힌 WebSocket 서버. Password는 OBS가 묻지 않기로 했으면 null. 글로 옮겨도 비밀번호는 나오지 않는다.</summary>
public sealed record ObsServer(bool Enabled, int Port, string? Password)
{
    public override string ToString() => $"ObsServer({Enabled}, {Port})";

    /// <summary>obs-websocket의 config.json. 적혀 있지 않은 것은 OBS의 기본값이다. 읽을 수 없으면 null</summary>
    public static ObsServer? Read(string text)
    {
        if (Loose.Parse(text) is not { } o) return null;
        var port = o.Whole("server_port") is { } p and >= 1 and <= 65535 ? (int)p : 4455;
        return new ObsServer(o.Flag("server_enabled") ?? false, port, o.Flag("auth_required") == false ? null : o.Word("server_password") ?? "");
    }
}

/// <summary>
/// OBS(obs-websocket 5)와 나누는 말. 언제 붙을지, 무엇을 물을지, 누른 것이 되었는지를 모두 여기서 정한다.
/// 줄과 파일과 프로세스는 부르는 쪽이 다루고 시각도 부르는 쪽이 준다. 기준은 android/host의 Obs.kt이고 contract/vectors/obs.json으로 같은지 본다.
///
/// 부탁은 하나씩 보내고 답을 들은 뒤에 다음 것을 보낸다. OBS는 한꺼번에 받은 부탁을 여러 스레드에서 차례 없이 처리한다.
/// OBS가 보내는 알림은 다시 읽으라는 신호로만 쓴다. 태블릿에 보이는 것은 언제나 물어서 들은 값이다.
/// </summary>
public sealed class Obs(Obs.IOut to)
{
    /// <summary>기계가 시키는 일. 부르는 동안에 기계를 다시 부르지 않고 나중에 답한다.</summary>
    public interface IOut
    {
        /// <summary>OBS의 설정 파일을 읽어 <see cref="Config"/>로 알린다.</summary>
        void Read();
        /// <summary>이 컴퓨터의 이 포트에 붙는다(WebSocket, obswebsocket.json). 붙으면 <see cref="Opened"/>, 붙지 못했거나 끊겼으면 <see cref="Closed"/>로 알린다.</summary>
        void Dial(int port);
        void Send(string text);
        /// <summary>줄을 놓는다. 붙는 중이면 그만둔다. 놓은 줄에 대해서는 아무것도 알리지 않는다.</summary>
        void Hang();
        /// <summary>OBS가 아직 켜져 있는지, 묻는 창을 띄워 두었는지 살펴 <see cref="App"/>으로 알린다.</summary>
        void Look();
        void Live(Live live);
        /// <summary><see cref="Obs.Jobs"/>가 달라졌다.</summary>
        void Jobs();
        /// <summary><see cref="Obs.Card"/>가 달라졌다.</summary>
        void Card();
    }

    /// <summary>창에 보일 상태(contract/host-ui.ts의 AppLink). Steps는 contract/native-text.json의 이름</summary>
    public sealed record Sign(string State, string? Steps, string? Version);

    // ── 바깥의 사정 ──

    private bool on, wanted, installed;
    private long lingerUntil;
    private string? found;
    /// <summary>켜져 있는 OBS. 다시 켜면 다른 값이다.</summary>
    private string? run;

    // ── 줄 ──

    /// <summary>Rest: 붙지 않았다, Look: 설정 파일을 읽는 중, Dial: 붙는 중, Hello: 인사를 기다린다, Login: 비밀번호를 보냈다, Up: 이어졌다</summary>
    private enum Phase { Rest, Look, Dial, Hello, Login, Up }
    private Phase phase;
    private long phaseAt, tryAt;
    /// <summary>이어지기를 기다리기 시작한 때. 이어져 있거나 그럴 일이 없으면 null</summary>
    private long? waitingAt;
    private bool asked;
    private ObsServer? server;
    /// <summary>OBS가 비밀번호를 받지 않은 설정</summary>
    private ObsServer? denied;
    private bool old;
    /// <summary>OBS가 끝나는 중이라고 했다.</summary>
    private bool leaving;
    private string? version;

    // ── 묻고 답하기 ──

    private sealed record Ask(string Type, params (string Name, object Value)[] Data);
    /// <param name="Data">OBS가 되었다고 답했을 때만 있다.</param>
    private readonly record struct Reply(long Code, JsonElement? Data);
    /// <summary>답을 기다리는 부탁 하나</summary>
    private sealed record Flight(string Id, long At, Action<List<Reply>, long> Got);
    private Flight? flight;
    private int ids;
    private bool again;
    private long readAt, retryAt;

    /// <param name="target">방송에 내보내라는 장면</param>
    /// <param name="nth">누른 차례</param>
    private sealed class Press(string name, Args args, long at, string? target, int nth, Action<Done> done)
    {
        public string Name => name; public Args Args => args; public long At => at; public string? Target => target; public int Nth => nth; public Action<Done> Done => done; public bool On => args.On == true;
        /// <summary>미리 보기에 올리라는 장면</summary>
        public string? Raise => name == "scene" && target is null ? args.Ref : null;
        /// <summary>앞의 장면이 다 나가기를 기다렸다.</summary>
        public bool Held;
        /// <summary>OBS가 받은 때</summary>
        public long Took;
        /// <summary>시작하기를 기다리며 OBS가 창을 띄웠는지 살펴 달라고 한 횟수, 창을 보았는가</summary>
        public int Looks; public bool Asked;
    }
    private int pressed;
    private readonly List<Press> queue = [];
    /// <summary>보냈지만 아직 답이 없는 것</summary>
    private Press? sent;
    /// <summary>OBS가 받은 것. 정말 그렇게 되었는지 살핀다.</summary>
    private readonly List<Press> checks = [];

    private sealed record Shot(string Ref, long At, Action<string?> Done);
    private readonly Queue<Shot> shots = [];
    private Shot? shooting;
    private string? shotId;
    private long shotAt;

    // ── 읽은 것 ──

    /// <summary>함께 켜고 끄는 것 하나. Ref는 이름이나 자리</summary>
    private sealed record Part(string Ref, string Scene, long Id, bool Open);
    private sealed class View(long asked, int flips)
    {
        /// <summary>물은 때와 그때까지의 <see cref="Obs.flips"/></summary>
        public long Asked => asked; public int Flips => flips;
        public List<Live.Choice> Scenes = []; public string? Now, Next; public bool Studio;
        public bool Record, Paused, Pausable = true; public long Recorded;
        public bool Stream; public long Streamed;
        /// <summary>방송 서버와 끊겨 다시 붙어 보는 중이다. 이때도 방송하고 있다고 답한다.</summary>
        public bool Retrying;
        /// <summary>null이면 쓸 수 없다.</summary>
        public bool? Replay, Camera;
        public List<Part> Sounds = [], Mics = [], Cameras = [];
    }
    private View? view;
    /// <summary>OBS가 멈춰 있었다. 다시 읽을 때까지 예전에 읽은 것을 보이지 않는다.</summary>
    private bool stale;
    private IReadOnlyList<Live.Choice> scenes = [];
    /// <summary>
    /// 마지막으로 켜져 있던 것들. 끌 때는 모두 끄고 켤 때는 이것만 되돌린다. 일부러 꺼 둔 마이크나 카메라까지 켜지 않는다.
    /// 카메라는 장면마다 따로 기억한다.
    /// </summary>
    private readonly Dictionary<string, HashSet<string>> last = [];

    /// <summary>
    /// 장면이 바뀌기 시작한 때. 다 바뀌었으면 null.
    /// 스튜디오 모드의 OBS는 바뀌는 중에 다른 장면을 내보내라고 하면 내보내지 않고도 내보냈다고 하고, 그 뒤로도 그 장면이 나가고 있다고 답한다. 그래서 끝나기를 기다렸다가 보낸다.
    /// </summary>
    private long? moving;
    /// <summary>바뀌기 시작했다는 알림의 수</summary>
    private int starts;
    /// <summary>
    /// OBS는 여러 스레드에서 알리므로 가까이 붙은 두 알림은 앞뒤가 바뀔 수 있다.
    /// early는 바뀌고 있지 않은데 다 바뀌었다고 한 때다. 아주 짧은 전환은 시작했다는 알림이 뒤에 온다.
    /// extra는 바뀌는 중에 또 바뀌기 시작했다고 한 때다. 앞의 것이 끝났다는 알림이 뒤에 온다.
    /// </summary>
    private long? early, extra;
    /// <summary>내보내라는 말을 OBS가 받은 때. 바뀌기 시작했다는 알림이 아직 오지 않았다.</summary>
    private long? taken;
    /// <summary>바뀌는 중에 미리 보기에 올린 장면. OBS는 다 바뀌면 앞에 나가던 장면을 미리 보기로 되돌려 놓는다. 그 뒤에 다시 올린다. Nth는 누른 차례</summary>
    private (string Ref, int Nth)? pick;
    /// <summary>마지막으로 보낸 내보내기의 차례. 스튜디오 모드를 끄는 것도 같다. 그보다 먼저 고른 미리 보기는 지나간 것이다.</summary>
    private int passed;
    /// <summary>
    /// 누른 사람이 지금 미리 보기에 있다고 여기는 장면. OBS는 미리 보기에 올리라는 말에 답부터 하고 창이 한가해지면 올린다.
    /// 그사이에 누른 장면 전환은 방금 고른 것을 내보내라는 뜻이다.
    /// </summary>
    private string? Chosen
    {
        get
        {
            var (scene, nth) = (view?.Next, passed);
            foreach (var p in queue.Concat(checks).Append(sent)) if (p?.Raise is { } up && p.Nth > nth) (scene, nth) = (up, p.Nth);
            return pick is { } c && c.Nth > nth ? c.Ref : scene;
        }
    }
    /// <summary>스튜디오 모드를 켜거나 껐다고 들은 횟수. 읽은 것보다 많으면 지금 켜져 있는지 모른다.</summary>
    private int flips;
    /// <summary>다른 장면을 내보낼 수 없다.</summary>
    private bool Turning => moving is not null && view is { } v && (v.Studio || v.Flips != flips);
    /// <summary>내보내고 있다. 바뀌기 시작했다고 듣기 전도 마찬가지다.</summary>
    private bool Airing => Turning || taken is not null;

    /// <summary>OBS가 내보내는 것 하나</summary>
    private sealed class Output(string? kind, long patience)
    {
        public string? Kind => kind; public long Patience => patience;
        /// <summary>starting, stopping. 그 밖에는 null</summary>
        public string? Stage; public long Since;
        /// <summary>끝내라는 말이 있었다. 그런 말 없이 끝나면 실패한 것이다.</summary>
        public bool Ending;
        public bool Ran;
        /// <summary>끝났다는 알림보다 먼저 멈춘 것을 보았다.</summary>
        public long? QuietAt;
        /// <summary>끝났다고 알려 온 때. OBS는 그 뒤로도 파일을 마무리하는 동안에는 하는 중이라고 답한다. 그 답을 듣고 되살리지 않는다.</summary>
        public long? OverAt;
        /// <summary>그 뒤에 물어서 들은 시간. 마무리하는 동안에는 늘지 않는다.</summary>
        public long? OverSpan;
        /// <summary>시작하기를 기다리며 OBS가 창을 띄웠는지 살펴 달라고 한 횟수, 창을 보았는가</summary>
        public int Looks; public bool Asked;
        /// <summary>끊겼다가 다시 붙은 적이 있다. OBS는 그때부터 시간을 처음부터 다시 센다. OBS의 창에 보이는 것처럼 이어서 센다.</summary>
        public bool Loose;
        // 작업으로 보일 때(Kind가 있을 때)
        public string? State; public long Elapsed, At;
        /// <summary>하고 있거나 멈춰 둔 작업이 있다.</summary>
        public bool Busy => State is not null and not "failed";
        /// <summary>지금까지 흐른 시간</summary>
        public long Span(long now) => State is null ? 0 : State == "paused" ? Elapsed : Elapsed + now - At;
    }
    // 파일로 내보내는 것은 바로 시작하거나 바로 실패한다. 방송은 서버에 붙기까지 오래 걸리기도 한다.
    private readonly Output record = new("record", Wait), stream = new("stream", 60_000), replay = new(null, Wait), camera = new(null, Wait);
    private Output[] Outputs => field ??= [record, stream, replay, camera];
    private Output? OfEvent(string type) => type switch { "RecordStateChanged" => record, "StreamStateChanged" => stream, "ReplayBufferStateChanged" => replay, "VirtualcamStateChanged" => camera, _ => null };
    private Output? OfPress(string name) => name switch { "record" => record, "stream" => stream, "replay" => replay, "virtualCamera" => camera, _ => null };
    private long upAt;
    /// <summary>하던 작업을 남기고 줄이 끊긴 때</summary>
    private long? goneAt;

    private Live? told;
    private Sign? shown;
    private long clock;

    // ── 부르는 쪽이 알리는 것 ──

    /// <summary>사용자가 연동을 켜거나 껐다.</summary>
    public void Enable(bool on, long now)
    {
        if (this.on != on)
        {
            this.on = on;
            if (on) { denied = null; old = false; tryAt = now; }
            else { scenes = []; last.Clear(); foreach (var o in Outputs) o.State = null; to.Jobs(); }
        }
        Settle(now);
    }
    /// <summary>태블릿이 붙어 있거나 창이 열려 있다. 그럴 일이 없어져도 얼마 동안은 붙어 있는다.</summary>
    public void Want(bool wanted, long now)
    {
        if (this.wanted && !wanted) lingerUntil = now + Linger;
        this.wanted = wanted;
        Settle(now);
    }
    /// <summary>깔린 OBS와 켜져 있는 OBS. run은 프로세스마다 다른 값이고 꺼져 있으면 null. asking이면 사람이 닫아야 하는 창이 OBS에 떠 있다.</summary>
    public void App(bool installed, string? version, string? run, bool asking, long now)
    {
        this.installed = installed; found = version;
        if (run != this.run) { this.run = run; leaving = false; denied = null; old = false; asked = false; server = null; waitingAt = null; this.version = null; tryAt = now; }
        if (asking) { foreach (var p in checks) p.Asked |= p.Looks > 0; foreach (var o in Outputs) o.Asked |= o.Stage == "starting" && o.Looks > 0; }
        Settle(now);
    }
    /// <summary><see cref="IOut.Read"/>의 답. 파일이 없거나 읽을 수 없으면 null</summary>
    public void Config(ObsServer? s, long now)
    {
        if (phase != Phase.Look) return;
        asked = true; server = s;
        if (s is not { Enabled: true } || s == denied) Enter(Phase.Rest, now); else { Enter(Phase.Dial, now); to.Dial(s.Port); }
        Settle(now);
    }
    public void Opened(long now) { if (phase == Phase.Dial) Enter(Phase.Hello, now); Settle(now); }
    /// <summary>줄이 끊겼거나 붙지 못했다. code는 WebSocket을 닫은 까닭</summary>
    public void Closed(int? code, long now)
    {
        if (phase < Phase.Dial) return;
        if (code == Denied) denied = server;
        if (phase == Phase.Up) to.Look();
        Ended(now);
        Settle(now);
    }
    /// <summary>OBS가 보낸 글 하나. 알아들을 수 없는 것은 버린다.</summary>
    public void Heard(string text, long now)
    {
        if (Loose.Parse(text) is not { } m || m.Part("d") is not { } d) return;
        clock = now;
        switch (m.Whole("op"))
        {
            case 0: Hello(d, now); break;
            case 2: if (phase == Phase.Login) { Enter(Phase.Up, now); upAt = now; waitingAt = null; again = true; retryAt = now; } break;
            case 5: if (phase == Phase.Up) Event(d, now); break;
            case 9: if (phase == Phase.Up) Answer(d, now); break;
        }
        Settle(now);
    }

    /// <summary>태블릿이 누른 것. 이름은 팩 안의 이름이고 On은 바라는 상태다. 결과는 <see cref="Wait"/> 안에 한 번 알린다.</summary>
    public void Do(string name, Args args, long now, Action<Done> done)
    {
        if (phase != Phase.Up || view is null) done(new Done("cancelled", "link_lost")); else queue.Add(new Press(name, args, now, name == "transition" ? Chosen : name == "scene" && args.On == true ? args.Ref : null, ++pressed, done));
        Settle(now);
    }
    /// <summary>장면의 지금 모습. base64 JPEG를 <see cref="Wait"/> 안에 한 번 알린다. 찍을 수 없으면 null</summary>
    public void Shoot(string scene, long now, Action<string?> done)
    {
        if (phase != Phase.Up || view is null) done(null); else shots.Enqueue(new Shot(scene, now, done));
        Settle(now);
    }

    public void Tick(long now) => Settle(now);

    /// <summary>때가 지난 것들을 끝낸다.</summary>
    private void Expire(long now)
    {
        if (phase == Phase.Look && now - phaseAt >= Greet) Enter(Phase.Rest, now);
        if (phase is >= Phase.Dial and <= Phase.Login && now - phaseAt >= Greet) { to.Hang(); Ended(now); }
        // 답이 이만큼 없으면 줄이 잘못된 것이다. 새로 붙는다.
        if (flight is { } f && now - f.At >= Dead) { to.Hang(); Ended(now); }
        if (flight is { } g && now - g.At >= Stuck) stale = true;
        if (shotId is not null && now - shotAt >= Dead) shotId = null;

        if (now - moving >= Stopping) moving = null;
        if (now - taken >= Soon) taken = null;

        // 오래 기다린 것은 보내지 않는다. 늦게 실행되느니 실행하지 않는 편이 낫다.
        while (queue is [var p, ..] && now - p.At >= Late) { queue.RemoveAt(0); p.Done(new Done("cancelled", p.Held ? "working" : "app_busy")); }
        if (sent is { } s && now - s.At >= Wait) { sent = null; s.Done(new Done("sent")); }
        foreach (var x in Take(checks, c => now - c.At >= Wait)) x.Done(Overdue(x, now));
        var look = false;
        foreach (var c in checks) while (now >= Peek(c)) { c.Looks++; look = true; }
        foreach (var o in Outputs) while (now >= Peek(o)) { o.Looks++; look = true; }
        if (look) to.Look();
        Blocked(now);
        if (shooting is { } shot && now - shot.At >= Wait) { shooting = null; shot.Done(null); }
        while (shots.TryPeek(out var next) && now - next.At >= Wait) shots.Dequeue().Done(null);

        foreach (var o in Outputs) if (now - o.QuietAt >= Hush) { o.QuietAt = null; o.Ran = false; o.Ending = false; if (o.Busy) { o.State = null; to.Jobs(); } }
        if (now - goneAt >= Back) Gone(now, fell: run is null);
        foreach (var o in Outputs) if (o.State == "failed" && now - o.At >= Keep) { o.State = null; to.Jobs(); }
    }
    /// <summary>시작하라고 했는데 아직 시작하지 않았을 때 창을 띄워 묻고 있는지 다음에 볼 때. 다 보았으면 null</summary>
    private long? Peek(Press p) => p.On && OfPress(p.Name) is not null && p.Looks < Peeks.Length ? p.At + Peeks[p.Looks] : null;
    private static long? Peek(Output o) => o.Stage == "starting" && o.Looks < Peeks.Length ? o.Since + Peeks[o.Looks] : null;
    private static List<Press> Take(List<Press> from, Predicate<Press> which) { var taken = from.FindAll(which); from.RemoveAll(taken.Contains); return taken; }

    /// <summary>다음에 <see cref="Tick"/>을 불러야 하는 때. 부를 일이 없으면 null</summary>
    public long? WakeAt
    {
        get
        {
            long? next = null;
            void At(long? t) { if (t is { } at && !(next <= at)) next = at; }
            if (phase == Phase.Rest && Due(clock) && !old) At(tryAt);
            if (phase != Phase.Rest && !wanted) At(lingerUntil);
            if (phase is >= Phase.Look and <= Phase.Login) At(phaseAt + Greet);
            if (clock - waitingAt < Deaf) At(waitingAt + Deaf);
            if (flight is { } f) At(clock - f.At < Stuck ? f.At + Stuck : f.At + Dead);
            if (phase == Phase.Up && flight is null) At(again ? Math.Max(retryAt, clock) : readAt + Pace);
            if (queue is [var q, ..]) At(q.At + Late);
            At(sent?.At + Wait); foreach (var c in checks) At(Peek(c) ?? c.At + Wait);
            At(moving + (Turning && clock - moving < Slow ? Slow : Stopping)); At(taken + Soon);
            At(shooting?.At + Wait); if (shots.TryPeek(out var s)) At(s.At + Wait);
            if (shotId is not null) At(shotAt + Dead);
            foreach (var o in Outputs) { if (o.Stage is not null && clock - o.Since < Soon) At(o.Since + Soon); At(Peek(o)); At(o.QuietAt + Hush); if (o.State == "failed") At(o.At + Keep); }
            At(goneAt + Back);
            return next;
        }
    }

    /// <summary>지금 하고 있는 녹화와 방송, 실패로 끝난 것</summary>
    public IReadOnlyList<Job> Jobs(long now) => [.. Outputs.Where(o => o.State is not null).OrderByDescending(o => o.At).Select(o => new Job("obs:" + o.Kind, Name, o.Kind!, o.State!, null, null, "percent", o.Elapsed, Math.Max(0, now - o.At)))];

    public Sign Card
    {
        get
        {
            var t = Trouble(clock);
            var state = !installed && run is null ? "not_found" : !on ? "off" : view is not null ? "connected" : t is "obsPassword" or "obsOld" ? "failed" : "installed";
            return new Sign(state, state switch { "off" => "obsWhat", "connected" or "not_found" => null, _ => t }, version ?? found);
        }
    }

    // ── 붙고 끊기 ──

    private void Enter(Phase next, long now) { phase = next; phaseAt = now; }
    private bool Due(long now) => on && !leaving && run is not null && (wanted || now < lingerUntil);

    /// <summary>붙어 있어야 하면 붙고 그럴 일이 없으면 놓는다. 이어져 있는 동안에는 프로세스 목록보다 줄을 믿는다.</summary>
    private void Attend(long now)
    {
        if (!Due(now))
        {
            waitingAt = null;
            if (phase == Phase.Up && on && !leaving && (wanted || now < lingerUntil)) return;
            if (phase >= Phase.Dial) { to.Hang(); Ended(now, mine: true); } else Enter(Phase.Rest, phaseAt);
        }
        else if (phase != Phase.Up)
        {
            waitingAt ??= now;
            if (phase == Phase.Rest && !old && now >= tryAt) { Enter(Phase.Look, now); tryAt = now + Retry; to.Read(); }
        }
    }

    /// <summary>줄이 없어졌다. 기다리던 것을 모두 끝낸다. 보낸 것은 실행됐는지 알 수 없다. mine이면 쓸 일이 없어 스스로 놓은 것이다.</summary>
    private void Ended(long now, bool mine = false)
    {
        Enter(Phase.Rest, now);
        flight = null; again = false; view = null; stale = false; moving = null; taken = null; early = null; extra = null; pick = null;
        List<Press> waiting = [.. queue], doubtful = [.. sent is { } s ? [s] : Array.Empty<Press>(), .. checks]; List<Shot> pictures = [.. shooting is { } x ? [x] : Array.Empty<Shot>(), .. shots];
        queue.Clear(); sent = null; checks.Clear(); shooting = null; shots.Clear(); shotId = null;
        // 끝났다고 들은 것(OverAt)은 잊지 않는다. 곧바로 다시 붙으면 아직 마무리하고 있을 수 있다.
        foreach (var o in Outputs) { o.Stage = null; o.Ran = false; o.Ending = false; o.QuietAt = null; o.Loose = false; }
        if (Outputs.Any(o => o.Busy)) { if (leaving || mine) Gone(now, fell: false); else goneAt = now; }
        foreach (var p in waiting) p.Done(new Done("cancelled", "link_lost"));
        foreach (var p in doubtful) p.Done(new Done("failed", "link_lost"));
        foreach (var p in pictures) p.Done(null);
    }
    /// <summary>끊긴 뒤로 다시 이어지지 않았다. 스스로 끝낸 것이 아닌데 OBS가 사라졌으면 하던 것이 끝까지 가지 못한 것이다.</summary>
    private void Gone(long now, bool fell)
    {
        goneAt = null;
        if (view is not null) return;
        foreach (var o in Outputs) if (o.Busy) { if (fell) Fail(o, now); else o.State = null; }
        to.Jobs();
    }

    private void Hello(JsonElement d, long now)
    {
        if (phase != Phase.Hello) return;
        version = d.Word("obsStudioVersion") is { } name ? HostWire.Tidy(name, 16) : null;
        // 장면을 이름이 아니라 바뀌지 않는 값으로 가리키는 것은 5.4부터, 설정 파일이 지금 자리에 있는 것은 5.5(OBS 30.2)부터다.
        if (Below(d.Word("obsWebSocketVersion"), 5, 5)) { old = true; to.Hang(); Ended(now); return; }
        var body = new JsonObject { ["rpcVersion"] = 1, ["eventSubscriptions"] = Events };
        if (d.Part("authentication") is { } auth && auth.Word("salt") is { } salt && auth.Word("challenge") is { } challenge) body["authentication"] = Hash(Hash(server?.Password + salt) + challenge);
        Enter(Phase.Login, now);
        to.Send(new JsonObject { ["op"] = 1, ["d"] = body }.ToJsonString());
    }
    /// <summary>그 판보다 낮은가. 판을 모르면 낮다고 본다.</summary>
    private static bool Below(string? version, int major, int minor)
    {
        var v = (version ?? "").Split('.').Select(x => int.TryParse(x, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out var n) ? n : 0).ToArray();
        return v[0] < major || v[0] == major && v.ElementAtOrDefault(1) < minor;
    }
    private static string Hash(string text) => Convert.ToBase64String(SHA256.HashData(Encoding.UTF8.GetBytes(text)));

    /// <summary>켜져 있는데 이어지지 않는 까닭. contract/native-text.json의 이름</summary>
    private string? Trouble(long now) =>
        waitingAt is not { } since ? null
        : old ? "obsOld"
        : server is { } s && s == denied ? "obsPassword"
        : server is { Enabled: false } ? "obsServer"
        : now - since < Deaf ? null
        // 옛 OBS는 설정 파일을 남기지 않는다. 새 OBS인데 파일을 읽지 못한 것을 옛것이라고 하지는 않는다.
        : asked && server is null && Below(found, 30, 2) ? "obsOld" : "obsDeaf";

    // ── 보내기 ──

    private string Request(IReadOnlyList<Ask> asks)
    {
        var id = (++ids).ToString(CultureInfo.InvariantCulture);
        var body = new JsonObject { ["requestId"] = id };
        body["requests"] = new JsonArray([.. asks.Select(a =>
        {
            var r = new JsonObject { ["requestType"] = a.Type };
            if (a.Data.Length > 0) { var data = new JsonObject(); foreach (var (name, value) in a.Data) data[name] = value switch { bool b => b, long n => n, int n => n, _ => (string)value }; r["requestData"] = data; }
            return (JsonNode)r;
        })]);
        to.Send(new JsonObject { ["op"] = 8, ["d"] = body }.ToJsonString());
        return id;
    }
    private void Fly(IReadOnlyList<Ask> asks, long now, Action<List<Reply>, long> got) => flight = new Flight(Request(asks), now, got);

    private void Answer(JsonElement d, long now)
    {
        var id = d.Word("requestId");
        List<Reply> replies = [.. d.List("results").Select(r => { var code = r.Part("requestStatus")?.Whole("code") ?? 0; return new Reply(code, code == Ok ? r.Part("responseData") : null); })];
        if (id is null) return;
        if (id == shotId)
        {
            shotId = null;
            if (shooting is { } s) { shooting = null; s.Done(replies is [var one] ? Picture(one.Data?.Word("imageData")) : null); }
        }
        else if (flight is { } f && f.Id == id) { flight = null; f.Got(replies, now); }
    }
    private static string? Picture(string? data) => data is not null && data.StartsWith(Prefix, StringComparison.Ordinal) && data.Length - Prefix.Length is > LiveLimits.Blank and <= LiveLimits.Shot ? data[Prefix.Length..] : null;

    /// <summary>보낼 것이 있으면 하나를 보낸다. 누른 것이 읽는 것보다 먼저다.</summary>
    private void Next(long now)
    {
        if (phase != Phase.Up) return;
        if (view is not null && shotId is null && shots.TryDequeue(out var shot))
        {
            shooting = shot; shotAt = now;
            shotId = Request([new("GetSourceScreenshot", ("sourceUuid", shot.Ref), ("imageFormat", "jpg"), ("imageHeight", LiveLimits.ShotHeight), ("imageCompressionQuality", LiveLimits.ShotQuality))]);
        }
        while (flight is null && view is { } v)
        {
            // 지금 나가고 있는 장면을 또 내보내라는 말은 두 번 눌린 것이다. 기다렸다가 하면 앞의 장면으로 되돌아간다.
            if (Turning && v.Studio && queue.Find(q => q.Target is not null && q.Target == v.Now) is { } twice) { queue.Remove(twice); twice.Done(new Done("cancelled", "working")); continue; }
            if (Airing) foreach (var q in queue) if (q.Target is not null) q.Held = true;
            if (queue.Find(q => !q.Held || !Airing) is not { } p) break;
            queue.Remove(p);
            if (Asks(p, v) is not { } asks) { p.Done(new Done("cancelled", "update_host")); continue; }
            if (asks.Count == 0) { checks.Add(p); again = true; continue; }
            sent = p;
            // 내보내려고 기다리는 동안 고른 것은 그 장면이 나간 뒤에도 남아야 한다. 그보다 먼저 고른 것은 잊는다.
            if (p.Raise is { } up) pick = Airing ? (up, p.Nth) : null;
            else if (p.Name is "scene" or "transition" || p is { Name: "studio", On: false }) { passed = Math.Max(passed, p.Nth); if (pick?.Nth <= passed) pick = null; }
            var before = starts;
            Fly(asks, now, (replies, at) => { if (p.Target is not null && v.Studio && starts == before) taken = at; Replied(p, asks, replies, at); });
        }
        if (flight is null && (again && now >= retryAt || now - readAt >= Pace)) { again = false; readAt = now; Look(); }
    }

    /// <summary>누른 것을 OBS의 말로 옮긴다. 뒤집으라는 말(Toggle…)은 쓰지 않는다. 모르는 것이면 null, 할 일이 없으면 빈 목록</summary>
    private List<Ask>? Asks(Press p, View v)
    {
        switch (p.Name)
        {
            case "scene" when p.Args.Ref is { } scene: return [p.On ? OnAir(scene) : new("SetCurrentPreviewScene", ("sceneUuid", scene))];
            case "studio": return [new("SetStudioModeEnabled", ("studioModeEnabled", p.On))];
            case "transition": return [p.Target is { } next ? OnAir(next) : new("TriggerStudioModeTransition")];
            case "record": return [new(p.On ? "StartRecord" : "StopRecord")];
            case "pause": return [new(p.On ? "PauseRecord" : "ResumeRecord")];
            case "chapter": return [new("CreateRecordChapter")];
            case "stream": return [new(p.On ? "StartStream" : "StopStream")];
            case "replay": return [new(p.On ? "StartReplayBuffer" : "StopReplayBuffer")];
            case "replaySave": return [new("SaveReplayBuffer")];
            case "virtualCamera": return [new(p.On ? "StartVirtualCam" : "StopVirtualCam")];
            case "muteSound": return [.. Turn(v.Sounds, "muteSound", p.On).Select(x => new Ask("SetInputMute", ("inputName", x.Ref), ("inputMuted", p.On)))];
            case "muteMic": return [.. Turn(v.Mics, "muteMic", p.On).Select(x => new Ask("SetInputMute", ("inputName", x.Ref), ("inputMuted", p.On)))];
            case "hideCamera": return [.. Turn(v.Cameras, "camera:" + v.Now, p.On).Select(x => new Ask("SetSceneItemEnabled", ("sceneUuid", x.Scene), ("sceneItemId", x.Id), ("sceneItemEnabled", !p.On)))];
            default: return null;
        }
    }
    /// <summary>
    /// 장면을 내보낸다. 스튜디오 모드에서도 고른 전환으로 바뀌고 앞의 장면이 미리 보기로 돌아온다.
    /// 전환하라는 말(TriggerStudioModeTransition)은 그때 올라와 있는 것을 내보내므로 쓰지 않는다. 바로 앞에 올리라고 한 것이 아직 올라오지 않았으면 엉뚱한 장면이 나간다.
    /// </summary>
    private static Ask OnAir(string scene) => new("SetCurrentProgramScene", ("sceneUuid", scene));
    private List<Part> Turn(List<Part> parts, string key, bool off) => !off && last.GetValueOrDefault(key) is { } open && parts.FindAll(p => open.Contains(p.Ref)) is { Count: > 0 } some ? some : parts;

    private void Replied(Press p, List<Ask> asks, List<Reply> replies, long now)
    {
        var told = sent != p;
        sent = null; again = true; retryAt = now;
        if (p.Name == "studio") flips++;
        if (told) return;                                                                // 늦어서 이미 알렸다.
        long CodeOf(int i) => i < replies.Count ? replies[i].Code : 0;
        var bad = Enumerable.Range(0, asks.Count).FirstOrDefault(i => CodeOf(i) is var c && c != Ok && c != Already(asks[i].Type), -1);
        // 끝나는 중에 시작하라거나 시작하는 중에 끝내라는 말도 이미 그렇다는 답을 받는다.
        var midway = OfPress(p.Name) is { } o && (p.On ? o.Stage == "stopping" || o.Ending : o.Stage == "starting");
        var code = bad < 0 ? midway && replies.Any(r => r.Code != Ok) ? "working" : null
            // 여러 개 가운데 하나라도 되었으면 된 것이다. 나머지는 그사이 없어진 것이다.
            : asks.Count > 1 && replies.Any(r => r.Code == Ok) ? null
            : Why(p, CodeOf(bad));
        if (code is null) { p.Took = now; checks.Add(p); } else p.Done(new Done(code == "app_busy" ? "cancelled" : "failed", code));
    }
    private string Why(Press p, long code) => (code, p.Name) switch
    {
        (Changing, _) => "app_busy",
        (501, "chapter") => "not_recording",
        (501, "replaySave") => "replay_off",
        (506, _) => "studio_off",
        (600, "scene" or "transition") => "choice_gone",
        (600, "muteSound" or "muteMic") => "no_source",
        (600, "hideCamera") => "no_camera",
        (604, "replay" or "replaySave") => "replay_unavailable",
        (604, "virtualCamera") => "camera_unavailable",
        (702, "chapter") => view is { Paused: true } ? "record_paused" : "no_chapters",
        _ => "app_refused",
    };
    /// <summary>이미 바란 대로라는 답</summary>
    private static long Already(string type) => type switch
    {
        "StartRecord" or "StartStream" or "StartReplayBuffer" or "StartVirtualCam" => 500,
        "StopRecord" or "StopStream" or "StopReplayBuffer" or "StopVirtualCam" => 501,
        "PauseRecord" => 502, "ResumeRecord" => 503, _ => Ok,
    };

    /// <summary>OBS가 받은 뒤에 읽은 모습이 바란 대로인가. 받았다는 답만으로는 되었는지 알 수 없는 것들이 있다.</summary>
    private bool Met(Press p, View v) => p.Name switch
    {
        "record" => !p.On || v.Record,
        "pause" => v.Paused == p.On,
        "stream" => !p.On || v.Stream,
        "replay" => !p.On || v.Replay == true,
        "virtualCamera" => !p.On || v.Camera == true,
        "replaySave" => false,                                                           // 저장했다는 알림이 온다.
        // 올라온 것을 보았거나 그 뒤에 누른 것이 대신했으면 끝난 것이다. 사람이 OBS에서 곧바로 다른 것을 올렸을 수도 있으므로 오래 기다리지 않는다.
        "scene" => p.Raise is not { } up || !v.Studio || up == v.Next || p.Nth < passed || checks.Exists(c => c.Raise is not null && c.Nth > p.Nth) || v.Asked - p.Took >= Rise,
        _ => true,
    };
    /// <summary>기다려도 확인하지 못했다. 되지 않은 것을 보았을 때만 되지 않았다고 한다.</summary>
    private Done Overdue(Press p, long now)
    {
        var o = OfPress(p.Name);
        if (p.Name == "replaySave") return new Done("sent");
        if (o is null && p.Name != "pause") return new Done("done");
        if (p.On && o is { Ran: true }) return new Done("done");                         // 시작했다는 알림은 들었다.
        // 방송 서버에 아직 붙어 보는 중이거나 OBS가 답하지 않아 볼 수 없었다.
        if (o == stream && stream.Stage == "starting" || flight is { } f && now - f.At >= Pause) return new Done("sent");
        if (o?.Stage == "starting") o.Stage = null;
        return new Done("failed", "not_applied");
    }
    /// <summary>
    /// 시작하라고 했는데 끝내 시작하지 않고 창을 띄웠다. 디스크가 모자란다거나 방송 설정이 없다는 창이다. OBS는 그럴 때 아무것도 알리지 않는다.
    /// 다른 일로 떠 있는 창일 수도 있으므로 마지막으로 볼 때까지 기다린다. 창은 사람이 벌써 닫았을 수도 있다.
    /// </summary>
    private void Blocked(long now)
    {
        foreach (var o in Outputs)
        {
            if (o.Ran) continue;
            var mine = Take(checks, c => OfPress(c.Name) == o && c.Asked && c.Looks == Peeks.Length);
            if (mine.Count == 0 && (o.Stage != "starting" || !o.Asked || o.Looks < Peeks.Length)) continue;
            if (o.Stage == "starting") o.Stage = null;
            if (mine.Count == 0 && o.Kind is not null) { Fail(o, now); to.Jobs(); }
            foreach (var p in mine) p.Done(new Done("failed", "app_asking"));
        }
    }

    // ── 읽기 ──

    /// <summary>다시 읽는 간격. 누른 것이 되기를 기다리는 동안에는 알림이 오지 않더라도 자주 본다.</summary>
    private long Pace => checks.Any(c => c.Name != "replaySave") ? Haste : Every;

    /// <summary>세 번에 나누어 읽는다. 앞의 답을 알아야 다음에 물을 것이 정해진다. 장면 모음을 바꾸는 동안에는 OBS가 답하지 않는다.</summary>
    private void Look() { var v = new View(clock, flips); Fly(view is null ? First : Status, clock, (r, now) => Read(r, v, now)); }
    private void Read(List<Reply> r, View v, long now)
    {
        JsonElement? Data(int i) => i < r.Count ? r[i].Data : null;
        if (r is not [{ Code: Ok }, ..] || r.Any(x => x.Code == Changing)) { Later(now); return; }
        var list = Data(0); var found = list.List("scenes");
        if (found.Any(s => s.Word("sceneUuid") is null)) { old = true; to.Hang(); Ended(now); return; }
        // OBS는 화면에 보이는 것과 거꾸로 알려 준다.
        v.Scenes = [.. Enumerable.Reverse(found).Take(LiveLimits.List).Select(s => new Live.Choice(s.Word("sceneUuid")!, HostWire.Tidy(s.Word("sceneName") ?? "", LiveLimits.Name) is { Length: > 0 } n ? n : "…"))];
        v.Now = list.Word("currentProgramSceneUuid"); v.Studio = Data(1).Flag("studioModeEnabled") == true;
        v.Next = v.Studio ? list.Word("currentPreviewSceneUuid") ?? v.Now : null;
        v.Record = Data(2).Flag("outputActive") == true; v.Paused = v.Record && Data(2).Flag("outputPaused") == true; v.Recorded = Data(2).Span("outputDuration");
        v.Stream = Data(3).Flag("outputActive") == true; v.Retrying = v.Stream && Data(3).Flag("outputReconnecting") == true; v.Streamed = Data(3).Span("outputDuration");
        v.Replay = Data(4).Flag("outputActive"); v.Camera = Data(5).Flag("outputActive");
        v.Pausable = Pausable([.. r.Skip(7).Select(x => x.Data.Word("parameterValue") ?? "")]);
        // 이어지기 전에 바뀌기 시작한 것은 알림을 듣지 못했다. 처음에 한 번 묻는다. 장면마다 따로 정해 둔 전환은 물어도 알려 주지 않는다.
        if (moving is null && early is null && Data(Status.Length).Real("transitionCursor") is > 0 and < 1) moving = v.Asked;
        var special = Data(6);
        Details(v, [.. Desktops.Select(x => special.Word(x)).OfType<string>()], [.. Mics.Select(x => special.Word(x)).OfType<string>()]);
    }
    private void Details(View v, List<string> sounds, List<string> mics)
    {
        List<Ask> asks = [.. sounds.Concat(mics).Select(name => new Ask("GetInputMute", ("inputName", name)))];
        if (v.Now is { } scene) asks.Add(new("GetSceneItemList", ("sceneUuid", scene)));
        if (asks.Count == 0) { Finish(v, clock); return; }
        Fly(asks, clock, (r, now) =>
        {
            if (r.Any(x => x.Code == Changing)) { Later(now); return; }
            JsonElement? Data(int i) => i < r.Count ? r[i].Data : null;
            List<Part> Parts(List<string> names, int from) => [.. names.Select((name, i) => Data(from + i).Flag("inputMuted") is { } muted ? new Part(name, "", 0, !muted) : null).OfType<Part>()];
            v.Sounds = Parts(sounds, 0); v.Mics = Parts(mics, sounds.Count);
            var items = Data(sounds.Count + mics.Count).List("sceneItems");
            v.Cameras = CamerasIn(items, v.Now ?? "");
            // 켜져 있는 묶음과 장면 안까지 본다. 카메라를 따로 만든 장면에 두고 여러 장면에서 불러 쓰는 일이 많다.
            var inner = items.Where(i => i.Flag("sceneItemEnabled") == true && i.Word("sourceType") == "OBS_SOURCE_TYPE_SCENE" && i.Word("sourceUuid") is not null).DistinctBy(i => i.Word("sourceUuid")).Take(Inner).ToList();
            if (inner.Count == 0) { Finish(v, now); return; }
            Fly([.. inner.Select(i => new Ask(i.Flag("isGroup") == true ? "GetGroupSceneItemList" : "GetSceneItemList", ("sceneUuid", i.Word("sourceUuid")!)))], now, (more, then) =>
            {
                if (more.Any(x => x.Code == Changing)) { Later(then); return; }
                v.Cameras = [.. v.Cameras, .. inner.SelectMany((x, i) => CamerasIn((i < more.Count ? more[i].Data : null).List("sceneItems"), x.Word("sourceUuid")!))];
                Finish(v, then);
            });
        });
    }
    private static List<Part> CamerasIn(List<JsonElement> items, string scene) => [.. items.Where(i => i.Word("inputKind") is { } kind && Kinds.Contains(kind)).Select(i => i.Whole("sceneItemId") is { } id ? new Part($"{scene}/{id}", scene, id, i.Flag("sceneItemEnabled") == true) : null).OfType<Part>()];
    private void Later(long now) { again = true; retryAt = now + Pause; }

    /// <summary>OBS와 같은 셈. 방송과 같은 인코더로 녹화하면 멈출 수 없다. 처음 깔았을 때의 설정이 그렇다.</summary>
    private static bool Pausable(string[] p)
    {
        static bool Same(string a, string b) => a.Equals(b, StringComparison.OrdinalIgnoreCase);
        return p is not [var mode, var quality, var type, var encoder, var toFile, ..] || (!Same(mode, "Advanced") ? quality != "Stream" : Same(type, "FFmpeg") ? !Same(toFile, "true") : !Same(encoder, "none"));
    }

    private void Finish(View v, long now)
    {
        view = v; scenes = v.Scenes; readAt = now; stale = false;
        if (!v.Studio) pick = null;
        foreach (var (key, parts) in new[] { ("muteSound", v.Sounds), ("muteMic", v.Mics), ("camera:" + v.Now, v.Cameras) }) if (parts.Any(p => p.Open)) last[key] = [.. parts.Where(p => p.Open).Select(p => p.Ref)];
        // 없어진 장면의 것까지 끝없이 기억하지 않는다.
        foreach (var key in last.Keys.ToList()) if (key.StartsWith("camera:", StringComparison.Ordinal) && key != "camera:" + v.Now && v.Scenes.All(s => key != "camera:" + s.Ref)) last.Remove(key);
        goneAt = null;
        Track(record, v.Record, v.Paused ? "paused" : "running", v.Recorded, v.Asked, now); Track(stream, v.Stream, v.Retrying ? "reconnecting" : "running", v.Streamed, v.Asked, now);
        Track(replay, v.Replay == true, "running", 0, v.Asked, now); Track(camera, v.Camera == true, "running", 0, v.Asked, now);
        Show(now);
        foreach (var p in Take(checks, c => Met(c, v))) p.Done(new Done("done"));
    }

    // ── 내보내는 것들 ──

    private void Track(Output o, bool active, string state, long elapsed, long asked, long now)
    {
        if (o.OverAt is { } over)
        {
            // 끝났다고 듣기 전에 물은 것은 끝나기 전의, 어쩌면 시작하기도 전의 모습이다. 들은 뒤에 다시 읽는다.
            if (asked < over) return;
            // 시간이 늘면 마무리하는 것이 아니라 하고 있는 것이다. 끝나자마자 다시 시작해서 알림의 앞뒤가 바뀐 때가 그렇다.
            var going = now - over >= Stopping || elapsed > o.OverSpan;
            if (active && !going)
            {
                o.OverSpan = elapsed;
                // 시간을 알려 주지 않는 것은 가릴 수 없다. 끝났는지 계속 묻되 누르지 못하게 오래 붙잡지는 않는다.
                if (o.Kind is null && now - over >= Back) o.Stage = null;
                var then = now + (now - over < Brief ? Calm : Haste);
                retryAt = again ? Math.Min(retryAt, then) : then; again = true;
                return;
            }
            o.OverAt = null; if (o.Stage == "stopping") o.Stage = null;
        }
        if (o.Stage == "starting")
        {
            if (active) o.Stage = null;
            // 시작한다고 해 놓고 되지도 끝나지도 않았다. 설정이 모자라면 OBS는 창만 띄우고 알리지 않는다.
            else if (now - o.Since >= o.Patience) { o.Stage = null; if (o == stream) { Fail(o, now); to.Jobs(); } }
        }
        if (o.Stage == "stopping" && (!active || now - o.Since >= Stopping)) o.Stage = null;
        if (active)
        {
            o.Ran = true; o.QuietAt = null;
            if (o.Kind is null) return;
            o.Loose |= state == "reconnecting";
            var ours = o.Span(now); var real = o.Loose && o.Busy ? ours : elapsed;
            if (o.State == state && Math.Abs(ours - real) <= Drift) return;
            o.State = state; o.Elapsed = real; o.At = now; to.Jobs();
        }
        else if (o.Ran && o.QuietAt is null) o.QuietAt = now;
        else if (!o.Ran && o.Busy) { o.State = null; to.Jobs(); }
    }
    private static void Fail(Output o, long now) { o.Elapsed = o.Span(now); o.State = "failed"; o.At = now; }

    private void Event(JsonElement d, long now)
    {
        if (d.Word("eventType") is not { } type) return;
        if (OfEvent(type) is { } o)
            switch (d.Part("eventData").Word("outputState")?.Replace("OBS_WEBSOCKET_OUTPUT_", ""))
            {
                case "STARTING": o.Stage = "starting"; o.Since = now; o.Looks = 0; o.Asked = false; o.Loose = false; o.Ending = false; o.OverAt = null; if (o.State == "failed") { o.State = null; to.Jobs(); } break;
                // 끝났다고 들은 바로 뒤에, 시작한다는 말도 없이 시작했다고 하면 앞뒤가 바뀐 것이다. 시작하자마자 끝났다.
                case "STARTED" when o.Kind is not null && now - o.OverAt < Calm: break;
                case "STARTED": o.Stage = null; o.Loose = false; o.Ending = false; o.Ran = true; o.QuietAt = null; o.OverAt = null; break;
                case "STOPPING": o.Stage = "stopping"; o.Since = now; o.Ending = true; break;
                case "STOPPED": Stopped(o, now); break;
                case "RECONNECTING" or "RECONNECTED": o.Loose = true; break;
            }
        switch (type)
        {
            case "ReplayBufferSaved": if (checks.Find(c => c.Name == "replaySave") is { } save) { checks.Remove(save); save.Done(new Done("done")); } break;
            case "SceneTransitionStarted":
                starts++; taken = null;
                if (!(now - early < Calm)) { extra = moving is null ? null : now; moving = now; }
                early = null;
                break;
            case "SceneTransitionEnded":
                if (now - extra < Calm) { extra = null; break; }
                if (moving is null) early = now;
                moving = null;
                if (pick is var (scene, nth)) { pick = null; if (!queue.Exists(q => q.Nth > nth && (q.Target is not null || q.Name == "scene"))) queue.Add(new Press("scene", new Args(Ref: scene, On: false), now, null, nth, _ => { })); }
                break;
            case "CurrentSceneCollectionChanged": moving = null; pick = null; break;
            case "StudioModeStateChanged": flips++; break;
            case "ExitStarted": leaving = true; to.Hang(); Ended(now); return;
        }
        if (!News.Contains(type)) return;
        // 첫 알림에는 곧바로 읽고, 알림이 쏟아지면 쉬어 가며 읽는다. 장면 모음이나 스튜디오 모드가 바뀐 것과 누른 것이 되었는지는 기다리지 않는다.
        var whole = type is "CurrentSceneCollectionChanged" or "StudioModeStateChanged";
        var soon = whole || checks.Count > 0 ? now : Math.Max(now, readAt + Calm);
        retryAt = again && !whole ? Math.Max(retryAt, soon) : soon;
        again = true;
    }
    private void Stopped(Output o, long now)
    {
        // 붙자마자 온 것은 끝내라는 말을 우리가 듣지 못했을 뿐일 수 있다.
        var fell = !o.Ending && now - upAt >= Back && (o.Ran || o.Stage == "starting" && now - o.Since >= Wait);
        if (o.Kind is not null) { if (fell) Fail(o, now); else if (o.State != "failed") o.State = null; to.Jobs(); }
        // 마무리가 끝나 멈췄다고 답할 때까지는 끝나는 중이다.
        if (o.Stage != "stopping") { o.Stage = "stopping"; o.Since = now; }
        o.OverAt = now; o.OverSpan = null; o.Loose = false; o.Ending = false; o.Ran = false; o.QuietAt = null;
        foreach (var p in Take(checks, c => c.On && OfPress(c.Name) == o)) p.Done(new Done("failed", "not_applied"));
    }

    // ── 보이기 ──

    private void Settle(long now) { clock = now; Expire(now); Attend(now); Next(now); Show(now); }
    private void Show(long now)
    {
        clock = now;
        var live = Compose(now); if (live != told) { told = live; to.Live(live); }
        var card = Card; if (card != shown) { shown = card; to.Card(); }
    }
    private Live Compose(long now)
    {
        if (!on) return new Live(Pack, "none", "link_off", new Dictionary<string, Live.Item>(), [], null, null);
        if (view is not { } v || stale)
            return new Live(Pack, "lost", leaving || run is null && view is null ? "app_closed" : Trouble(now) is not null ? "link_closed" : stale ? "app_busy" : "observing", new Dictionary<string, Live.Item>(), scenes, null, null);
        // 금방 끝나는 것은 하는 중이라고 하지 않는다. 화면이 깜박일 뿐이다.
        string? Busy(Output o) => o.Stage is not null && now - o.Since >= Soon ? "working" : null;
        static Live.Item Bunch(List<Part> parts, string none) => parts.Count == 0 ? new(null, none) : new(!parts.Any(p => p.Open), null);
        // 오래 걸리는 전환이 끝날 때까지 다른 것을 내보낼 수 없다. 미리 보기에 올리는 것은 된다.
        var wait = v.Studio && now - moving >= Slow ? "working" : null;
        return new Live(Pack, "on", null, new Dictionary<string, Live.Item>
        {
            ["scene"] = new(null, wait),
            ["studio"] = new(v.Studio, null),
            ["transition"] = new(null, v.Studio ? wait : "studio_off"),
            ["record"] = new(v.Record, Busy(record)),
            ["pause"] = new(v.Paused, Busy(record) ?? (!v.Record ? "not_recording" : !v.Pausable && !v.Paused ? "pause_unavailable" : null)),
            ["chapter"] = new(null, Busy(record) ?? (!v.Record ? "not_recording" : v.Paused ? "record_paused" : null)),
            ["stream"] = new(v.Stream, Busy(stream)),
            ["replay"] = new(v.Replay, v.Replay is null ? "replay_unavailable" : Busy(replay)),
            ["replaySave"] = new(null, v.Replay is null ? "replay_unavailable" : Busy(replay) ?? (v.Replay == false ? "replay_off" : v.Paused ? "record_paused" : null)),
            ["virtualCamera"] = new(v.Camera, v.Camera is null ? "camera_unavailable" : Busy(camera)),
            ["muteSound"] = Bunch(v.Sounds, "no_source"), ["muteMic"] = Bunch(v.Mics, "no_source"), ["hideCamera"] = Bunch(v.Cameras, "no_camera"),
        }, v.Scenes, v.Now, v.Next);
    }

    public const string Pack = "obs", Name = "OBS Studio";
    /// <summary>누른 것의 결과를 이 안에 알린다. 태블릿은 3초까지 기다린다.</summary>
    public const long Wait = 2500;
    /// <summary>이만큼 기다리고도 보내지 못한 것은 보내지 않는다.</summary>
    private const long Late = 1000;
    /// <summary>시작하라고 한 지 이만큼 지나도록 시작하지 않으면 OBS가 창을 띄워 묻고 있는지 본다. 뜨자마자 닫는 사람도 있으므로 여러 번 보고 마지막에 정한다.</summary>
    private static readonly long[] Peeks = [150, 800, 2000];
    /// <summary>붙어 보는 간격, 인사까지 기다리는 시간, 이어지지 않는 까닭을 말하기까지</summary>
    private const long Retry = 3000, Greet = 5000, Deaf = 20_000;
    /// <summary>쓸 일이 없어져도 붙어 있는 시간. 태블릿이 잠깐 끊겼다 이어지는 일이 잦다.</summary>
    private const long Linger = 30_000;
    /// <summary>알림이 없어도 이만큼마다 다시 읽는다. 장면의 차례를 바꾸면 OBS는 알리지 않는다.</summary>
    private const long Every = 5000, Haste = 250;
    /// <summary>알림이 이어질 때 다시 읽는 간격</summary>
    private const long Calm = 50;
    /// <summary>파일을 마무리하는 동안 Calm마다 다시 묻는 시간. 대개는 몇 밀리초면 끝난다. 더 걸리면 Haste마다 묻는다.</summary>
    private const long Brief = 1000;
    /// <summary>장면 모음을 바꾸는 중일 때 다시 묻기까지</summary>
    private const long Pause = 500;
    /// <summary>답이 이만큼 없으면 OBS가 멈춘 것, 이만큼 없으면 줄이 잘못된 것</summary>
    private const long Stuck = 3000, Dead = 20_000;
    /// <summary>하는 중이라고 보이기까지. 장면 전환은 대개 0.3초쯤 걸리므로 더 기다린다.</summary>
    private const long Soon = 200, Slow = 500;
    /// <summary>미리 보기에 올라오기를 기다리는 시간. 대개는 1밀리초도 걸리지 않지만 OBS의 창이 바쁘면 늦는다.</summary>
    private const long Rise = 500;
    /// <summary>끝내는 데 이만큼 걸리면 다시 끝내 볼 수 있게 한다. OBS는 두 번째에는 마무리를 기다리지 않는다. 장면이 바뀌는 데 이만큼 걸리면 끝났다는 알림을 놓친 것이다.</summary>
    private const long Stopping = 60_000;
    /// <summary>줄이 끊긴 뒤 다시 이어지기를 기다리는 시간, 끝났다는 알림을 기다리는 시간, 실패를 보여 두는 시간</summary>
    private const long Back = 3000, Hush = 1000, Keep = 3_600_000;
    private const long Drift = 1000;

    private const int Inner = 20;
    private const long Ok = 100, Changing = 207;
    private const int Denied = 4009;
    /// <summary>일반, 설정, 장면, 입력, 전환, 출력, 장면의 항목, 화면의 알림</summary>
    private const int Events = 1 | 2 | 4 | 8 | 16 | 64 | 128 | 1024;
    private const string Prefix = "data:image/jpg;base64,";
    private static readonly HashSet<string> News =
    [
        "CurrentProgramSceneChanged", "CurrentPreviewSceneChanged", "SceneListChanged", "SceneCreated", "SceneRemoved", "SceneNameChanged", "StudioModeStateChanged", "SceneTransitionStarted", "SceneTransitionEnded",
        "RecordStateChanged", "StreamStateChanged", "ReplayBufferStateChanged", "VirtualcamStateChanged", "InputMuteStateChanged", "InputCreated", "InputRemoved", "InputNameChanged",
        "SceneItemEnableStateChanged", "SceneItemCreated", "SceneItemRemoved", "CurrentSceneCollectionChanged", "CurrentProfileChanged",
    ];
    private static Ask Setting(string category, string name) => new("GetProfileParameter", ("parameterCategory", category), ("parameterName", name));
    private static readonly Ask[] Status =
    [
        new("GetSceneList"), new("GetStudioModeEnabled"), new("GetRecordStatus"), new("GetStreamStatus"), new("GetReplayBufferStatus"), new("GetVirtualCamStatus"), new("GetSpecialInputs"),
        Setting("Output", "Mode"), Setting("SimpleOutput", "RecQuality"), Setting("AdvOut", "RecType"), Setting("AdvOut", "RecEncoder"), Setting("AdvOut", "FFOutputToFile"),
    ];
    private static readonly Ask[] First = [.. Status, new("GetCurrentSceneTransitionCursor")];
    private static readonly string[] Desktops = ["desktop1", "desktop2"], Mics = ["mic1", "mic2", "mic3", "mic4"];
    private static readonly HashSet<string> Kinds = ["dshow_input", "av_capture_input", "av_capture_input_v2", "macos-avcapture", "macos-avcapture-fast", "v4l2_input"];
}

/// <summary>바깥에서 온 JSON을 믿지 않고 읽는다. 없거나 종류가 다르면 null이다.</summary>
internal static class Loose
{
    public static JsonElement? Parse(string text)
    {
        var bytes = Encoding.UTF8.GetBytes(text); if (!HostWire.Sound(bytes)) return null;
        using var doc = JsonDocument.Parse(bytes);
        return doc.RootElement.ValueKind == JsonValueKind.Object ? doc.RootElement.Clone() : null;
    }
    private static bool Has(JsonElement? o, string name, [NotNullWhen(true)] out JsonElement? value) { value = null; if (o is not { ValueKind: JsonValueKind.Object } x || !x.TryGetProperty(name, out var v)) return false; value = v; return true; }

    public static JsonElement? Part(this JsonElement? o, string name) => Has(o, name, out var v) && v.Value.ValueKind == JsonValueKind.Object ? v : null;
    public static string? Word(this JsonElement? o, string name) => Has(o, name, out var v) && v.Value.ValueKind == JsonValueKind.String ? v.Value.GetString() : null;
    public static bool? Flag(this JsonElement? o, string name) => Has(o, name, out var v) ? v.Value.ValueKind switch { JsonValueKind.True => true, JsonValueKind.False => false, _ => null } : null;
    /// <summary>소수점이나 지수가 없는 수만 읽는다.</summary>
    public static long? Whole(this JsonElement? o, string name) => Has(o, name, out var v) && v.Value.ValueKind == JsonValueKind.Number && v.Value.TryGetInt64(out var n) ? n : null;
    public static double Real(this JsonElement? o, string name) => Has(o, name, out var v) && v.Value.ValueKind == JsonValueKind.Number && v.Value.TryGetDouble(out var n) ? n : 0;
    public static long Span(this JsonElement? o, string name) => Math.Clamp(o.Whole(name) ?? 0, 0, 1_000_000_000_000);
    public static List<JsonElement> List(this JsonElement? o, string name) => Has(o, name, out var v) && v.Value.ValueKind == JsonValueKind.Array ? [.. v.Value.EnumerateArray().Where(x => x.ValueKind == JsonValueKind.Object)] : [];

    public static JsonElement? Part(this JsonElement o, string name) => Part((JsonElement?)o, name);
    public static string? Word(this JsonElement o, string name) => Word((JsonElement?)o, name);
    public static bool? Flag(this JsonElement o, string name) => Flag((JsonElement?)o, name);
    public static long? Whole(this JsonElement o, string name) => Whole((JsonElement?)o, name);
    public static List<JsonElement> List(this JsonElement o, string name) => List((JsonElement?)o, name);
}
