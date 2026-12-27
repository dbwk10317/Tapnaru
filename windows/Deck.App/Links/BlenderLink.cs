using System.Drawing;
using System.Text.Json.Nodes;
using Windows.Win32;
using Windows.Win32.Foundation;
using Windows.Win32.UI.WindowsAndMessaging;

namespace Deck.Pc;

/// <summary>Blender 안의 애드온(addons/blender)과 이어진 줄. 켜져 있는 Blender마다 하나씩이다.</summary>
internal sealed class BlenderLink : ILink
{
    /// <summary>이만큼 지나도록 Blender가 시작하지 못하면 하지 않는다. 사용자는 이미 다른 일을 하고 있다.</summary>
    private const int Late = 800;
    /// <summary>시작했다는 말이 오는 데 드는 시간</summary>
    private const int Transit = 200;
    /// <summary>시작한 일이 이보다 오래 걸리면 보냈다고만 알린다. 태블릿이 기다리는 시간보다 짧다.</summary>
    private const int Long = 2500;
    /// <summary>줄이 끊긴 뒤 애드온이 다시 이어 오기를 기다리는 시간. 애드온은 2초마다 찾는다.</summary>
    private const int Grace = 10_000;
    private const string Name = "Blender";
    /// <summary>시작하지 않은 까닭. 그 밖의 까닭은 Blender가 거절한 것이다.</summary>
    private static readonly HashSet<string> Unstarted = ["wrong_area", "wrong_mode", "unsupported_version", "unfinished"];

    private readonly string file;
    private readonly BlenderAddon addon;
    private readonly Dictionary<uint, Peer> peers = [];
    /// <summary>방금 끊긴 Blender → 기다리는 끝</summary>
    private readonly Dictionary<uint, long> lost = [];
    private readonly Board board;
    private Ears ears = null!;
    private Inlet? inlet;
    private bool connected;
    private Foreground.Ahead? ahead;
    private long ids;
    /// <summary>이어진 Blender가 하나도 없기 시작한 때</summary>
    private long alone;

    public string Pack => "blender";
    public LinkCard Card { get; private set => Volatile.Write(ref field, value); } = new("blender", Name, "not_found");
    public bool Up { get; private set => Volatile.Write(ref field, value); }
    public IReadOnlyDictionary<string, string?> Keys { get; private set; } = new Dictionary<string, string?>();
    public IReadOnlyList<Job> Jobs => board.List;

    /// <param name="folder">프로그램의 자료 폴더. 애드온이 여기서 통로를 찾는다.</param>
    /// <param name="places">Blender의 실행 파일이 있는 자리들</param>
    public BlenderLink(string folder, Func<IReadOnlyList<string>> places)
    {
        file = Path.Combine(folder, "link.json");
        addon = new BlenderAddon(folder, places, () => ears?.Post(Show)); board = new Board(() => ears);
    }
    public void Begin(Ears to)
    {
        ears = to; Wait(); Look();
        // 통로를 열지 못해도 단축키는 그대로 쓸 수 있다.
        try { inlet = new Inlet(file, to.Post, Join); } catch (Exception e) when (e is IOException or UnauthorizedAccessException or System.Net.Sockets.SocketException) { }
    }
    public void Dispose() { inlet?.Dispose(); addon.Dispose(); }

    public void Look() => addon.Look();
    public void Do(string action) => addon.Do(action);

    private void Wait() { alone = Environment.TickCount64; ears.After(Grace, Show); }
    private void Show()
    {
        var up = peers.Values.FirstOrDefault(p => p.Ready); Up = up is not null;
        var next = addon.Card(up?.Addon, up?.App, Environment.TickCount64 - alone >= Grace) with { Id = "blender", Name = Name };
        if (next == Card) return;
        Card = next; ears.Card();
    }

    // ── 이어진 Blender ──

    private IInlaidEar? Join(IInlaid line, JsonObject hello)
    {
        if (Inlet.Num(hello, "v") != 1 || Inlet.Num(hello, "pid") is not (> 0 and <= uint.MaxValue and var pid)) return null;
        var p = new Peer(this, line, (uint)pid, Short(hello, "app"), Short(hello, "addon"));
        if (peers.Remove(p.Process, out var old)) old.Leave();
        peers[p.Process] = p;
        return p;
    }
    private static string Short(JsonObject m, string name) => HostWire.Tidy(Inlet.Str(m, name) ?? "", 16);

    /// <summary>
    /// 앞에 있는 창이 Blender의 어느 창인지 가리키는 값. 애드온은 창의 손잡이를 알 수 없고 창의 왼쪽과 크기만 안다.
    /// 그것이 같은 창이 여럿이면 위에서 몇 번째인지로 가린다. Blender가 아는 위아래 자리는 화면의 아래에서 센 값이라 그대로 견줄 수 없다.
    /// </summary>
    /// <param name="Child">다른 창에 딸린 창</param>
    /// <param name="Nth">왼쪽과 크기가 같은 Same개 가운데 위에서 몇 번째(0부터). 똑같은 자리에 겹쳐 있어 가릴 수 없으면 null</param>
    private sealed record Frame(int X, int Width, int Height, bool Child, int? Nth, int Same)
    {
        private static Rectangle? Box(HWND w) { var at = default(Point); return PInvoke.GetClientRect(w, out var r) && PInvoke.ClientToScreen(w, ref at) ? new Rectangle(at.X, at.Y, r.right, r.bottom) : null; }
        private static bool Owned(HWND w) => !PInvoke.GetWindow(w, GET_WINDOW_CMD.GW_OWNER).IsNull;
        public static Frame? Of(Foreground.Ahead a)
        {
            if (Box(a.Window) is not { } me) return null;
            var child = Owned(a.Window); int above = 0, all = 1; var hidden = false;
            PInvoke.EnumThreadWindows(a.Thread, (w, _) =>
            {
                if (w == a.Window || !PInvoke.IsWindowVisible(w) || Foreground.ClassOf(w) != a.Class || Owned(w) != child || Box(w) is not { } b || (b.X, b.Width, b.Height) != (me.X, me.Width, me.Height)) return true;
                all++; if (b.Y < me.Y) above++; else if (b.Y == me.Y) hidden = true;
                return true;
            }, 0);
            return new Frame(me.X, me.Width, me.Height, child, hidden ? null : above, all);
        }
    }

    /// <param name="App">Blender의 판</param>
    /// <param name="Addon">애드온의 판</param>
    private sealed class Peer(BlenderLink link, IInlaid line, uint process, string app, string addon) : IInlaidEar
    {
        public uint Process => process;
        public string App => app;
        public string Addon => addon;
        /// <summary>모드를 알렸다. 그 전에는 이어지지 않은 것으로 본다.</summary>
        public bool Ready { get; private set; }
        public string? Mode { get; private set; }
        public Dictionary<string, string?>? Keys { get; private set; }
        private readonly Dictionary<long, Call> calls = [];
        private (bool On, bool Ahead, Frame? Frame)? said;
        private sealed class Call(Action<Done> done) { public Action<Done> Done => done; public bool Started; }

        /// <summary>앞에 있는가, 앞에 있는 창은 어디에 있는가. 달라졌을 때만 알린다.</summary>
        public void Watch()
        {
            var front = link.connected && link.ahead is { } a && a.Key.Process == process ? link.ahead : null;
            var now = (link.connected, front is not null, front is null ? null : Frame.Of(front));
            if (now == said) return;
            said = now;
            line.Send(new JsonObject { ["t"] = "watch", ["on"] = now.Item1, ["ahead"] = now.Item2, ["frame"] = now.Item3 is { } f ? new JsonArray(f.X, f.Width, f.Height) : null, ["child"] = now.Item3?.Child, ["nth"] = now.Item3 is { Nth: { } i, Same: var n } ? new JsonArray(i, n) : null });
        }

        public void Run(string action, Action<Done> done)
        {
            Watch();                                                                     // 창을 방금 옮겼을 수도 있다.
            var id = ++link.ids; calls[id] = new Call(done);
            line.Send(new JsonObject { ["t"] = "run", ["id"] = id, ["action"] = action, ["by"] = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds() + Late });
            link.ears.After(Late + Transit, () => { if (calls.TryGetValue(id, out var c) && !c.Started) End(id, new Done("cancelled", "app_busy")); });
            link.ears.After(Long, () => End(id, new Done("sent")));
        }
        private void End(long id, Done r) { if (calls.Remove(id, out var c)) c.Done(r); }

        public void Hear(JsonObject m)
        {
            switch (Inlet.Str(m, "t"))
            {
                case "state":
                    var mode = Inlet.Str(m, "mode"); if (Ready && mode == Mode) break;
                    (Ready, Mode) = (true, mode); link.lost.Remove(process); link.Show(); link.ears.Linked();
                    break;
                case "start" when Inlet.Num(m, "id") is { } id && calls.TryGetValue(id, out var c): c.Started = true; break;
                case "result" when Inlet.Num(m, "id") is { } id: End(id, Said(Inlet.Str(m, "why"))); break;
                case "keys" when m["keys"] is JsonObject all:
                    Keys = [];
                    foreach (var name in Packs.All[link.Pack].Actions.Keys) if (all.ContainsKey(name)) Keys[$"{link.Pack}.{name}"] = Inlet.Str(all, name);
                    link.Learn(this);
                    break;
                case "job" when Inlet.Num(m, "id") is { } id && Inlet.Str(m, "state") is "running" or "done" or "cancelled" or "failed":
                    int? Count(string name) => Inlet.Num(m, name) is >= 0 and <= 10_000_000 and var n ? (int)n : null;
                    link.board.Put(process, new Job($"blender:{process}:{id}", Name, "render", Inlet.Str(m, "state")!, Count("done"), Count("total"), "frame", Inlet.Num(m, "elapsed") is >= 0 and var ms ? ms : null, 0), Math.Clamp(Inlet.Num(m, "age") ?? 0, 0, 2L * Board.Keep));
                    break;
            }
        }
        private static Done Said(string? why) => why switch
        {
            null => new Done("done"),
            "key" => new Done("key"),
            "expired" => new Done("cancelled", "app_busy"),
            _ => Unstarted.Contains(why) ? new Done("cancelled", why) : new Done("failed", "app_refused"),
        };

        public void Closed()
        {
            if (link.peers.GetValueOrDefault(process) == this) { link.peers.Remove(process); link.Left(this); }
            Leave();
        }
        /// <summary>하던 부탁을 끝낸다. 실행됐는지는 알 수 없다.</summary>
        public void Leave() { line.Close(); foreach (var id in calls.Keys.ToList()) End(id, new Done("failed", "link_lost")); }
    }

    private void Left(Peer p)
    {
        if (!p.Ready) return;
        lost[p.Process] = Environment.TickCount64 + Grace; ears.After(Grace, () => { if (lost.TryGetValue(p.Process, out var until) && Environment.TickCount64 >= until) lost.Remove(p.Process); ears.Linked(); });
        if (peers.Count == 0) Wait();
        Show(); ears.Linked();
        board.Lost(p.Process, () => peers.ContainsKey(p.Process));
    }

    // ── 묻고 부탁하는 쪽 ──

    public (string State, string? Mode) Of(uint process) => peers.GetValueOrDefault(process) is { Ready: true } p ? ("on", p.Mode) : lost.TryGetValue(process, out var until) && Environment.TickCount64 < until ? ("lost", null) : ("none", null);

    public void Run(uint process, string action, Action<Done> done)
    {
        if (peers.GetValueOrDefault(process) is { Ready: true } p) p.Run(action[(Pack.Length + 1)..], done); else done(new Done("failed", "link_lost"));
    }

    public void Watch(bool connected, Foreground.Ahead? ahead)
    {
        if (peers.Count == 0) return;
        var moved = this.ahead?.Key != ahead?.Key;
        (this.connected, this.ahead) = (connected, ahead);
        foreach (var p in peers.Values) p.Watch();
        if (moved && ahead is not null && peers.GetValueOrDefault(ahead.Key.Process) is { } front) Learn(front);
    }
    /// <summary>판이 다른 Blender가 함께 켜져 있으면 키 설정도 다를 수 있다. 앞에 있는 것을 따른다.</summary>
    private void Learn(Peer p)
    {
        if (p.Keys is not { } keys || peers.Count > 1 && ahead is { } a && a.Key.Process != p.Process && peers.ContainsKey(a.Key.Process)) return;
        if (keys.Count == Keys.Count && keys.All(k => Keys.TryGetValue(k.Key, out var v) && v == k.Value)) return;
        Keys = keys; ears.Keys();
    }
}
