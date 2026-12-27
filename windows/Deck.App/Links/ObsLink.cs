using System.Buffers;
using System.ComponentModel;
using System.Diagnostics;
using System.Net;
using System.Net.Sockets;
using System.Net.WebSockets;
using System.Text;
using System.Threading.Channels;
using Windows.Win32;
using Windows.Win32.Foundation;
using Windows.Win32.NetworkManagement.IpHelper;
using Windows.Win32.UI.WindowsAndMessaging;
using Child = System.Diagnostics.Process;
using Live = Deck.FromHost.Live;

namespace Deck.Pc;

/// <summary>
/// OBS Studio와 이어진 줄(obs-websocket). 언제 붙고 무엇을 묻고 정말 되었는지는 <see cref="Obs"/>가 정한다. 여기서는 그 말대로 파일을 읽고 소켓을 다룬다.
/// 사용자가 이 컴퓨터에서 켠 뒤에만 붙는다. 비밀번호는 붙을 때마다 OBS의 설정 파일에서 읽어 쓰고, 저장하거나 적거나 보이지 않는다.
/// </summary>
internal sealed class ObsLink : ILive, Obs.IOut
{
    private const string Exe = "obs64.exe";

    private readonly Func<IReadOnlyList<string>> places;
    private readonly Setup setup;
    private readonly Obs obs;
    private readonly Timer alarm;
    private Ears ears = null!;
    private Line? line;
    private bool wanted;
    /// <summary>울리기로 한 때</summary>
    private long? armed;
    /// <summary>앞에 있는 것을 본 마지막 프로세스</summary>
    private uint met;
    /// <summary>살펴 달라고 한 횟수. 0이면 살피고 있지 않다.</summary>
    private int asked;
    /// <summary>켜져 있거나 깔려 있는 OBS의 실행 파일</summary>
    private volatile string? exe;
    /// <summary>다시 살피기로 해 두었다.</summary>
    private bool waiting;

    /// <summary>이 사용자가 켜 둔 OBS와, 사람이 답할 창이 떠 있는지. 시험에서 바꾼다.</summary>
    internal Func<(string? Path, string Run, bool Asking)?> Find { get; init; } = Running;
    /// <summary>문의 번호와 우리 쪽 번호로 맺은 줄의 맞은편이 이 사용자의 OBS인가. 시험에서 바꾼다.</summary>
    internal Func<int, int, bool> Known { get; init; } = Theirs;
    /// <summary>사용자의 앱 자료 폴더. 시험에서 바꾼다.</summary>
    internal string Roaming { get; init; } = Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData);
    /// <summary>이어져 있지 않은 동안 다시 살피는 간격(ms). 앱 목록만 보아서는 두 번 살피는 사이에 꺼졌다 켜진 것을 모른다. OBS는 줄을 닫고도 몇 초 뒤에야 사라지기도 한다.</summary>
    internal int Every { get; init; } = 5000;

    public string Pack => Obs.Pack;
    public LinkCard Card { get; private set => Volatile.Write(ref field, value); } = new(Obs.Pack, Obs.Name, "not_found");
    public bool Up => Card.State == "connected";
    public IReadOnlyDictionary<string, string?> Keys { get; } = new Dictionary<string, string?>();
    public IReadOnlyList<Job> Jobs => obs.Jobs(Station.Now());
    public Live Now { get; private set; } = new(Obs.Pack, "none", "link_off", new Dictionary<string, Live.Item>(), [], null, null);

    /// <param name="places">OBS의 실행 파일이 있는 자리들</param>
    public ObsLink(Func<IReadOnlyList<string>> places, Setup setup) { this.places = places; this.setup = setup; obs = new Obs(this); alarm = new Timer(_ => ears.Post(() => { armed = null; Tell(obs.Tick); })); }
    public void Begin(Ears to) { ears = to; Tell(t => obs.Enable(On, t)); Look(); }
    public void Dispose() { alarm.Dispose(); line?.Drop(); line = null; }

    private bool On => setup.Now.Linked.Contains(Pack);
    /// <summary>볼 사람이 있는데 이어져 있지 않다.</summary>
    private bool Alone => wanted && !Up && On;
    public void Do(string action)
    {
        var on = action == "enable";
        setup.Change(s => s with { Linked = on ? [.. s.Linked.Append(Pack).Distinct()] : [.. s.Linked.Where(x => x != Pack)] });
        ears.Post(() => Tell(t => obs.Enable(On, t)));
    }
    /// <summary>기계에 알리고, 다음에 다시 불러야 하는 때를 맞춘다.</summary>
    private void Tell(Action<long> what)
    {
        what(Station.Now());
        if (Alone && !waiting) { waiting = true; ears.After(Every, () => { waiting = false; if (Alone) { Look(); Tell(_ => { }); } }); }
        if (obs.WakeAt is var at && at == armed) return;
        armed = at; alarm.Change(at is { } t ? Math.Clamp(t - Station.Now(), 1, 60_000) : Timeout.Infinite, Timeout.Infinite);
    }

    // ── 살피기 ──

    /// <summary>깔렸는지, 켜져 있는지 본다. 뒤에서 하나씩 한다. 보는 동안 또 부르면 마치고 한 번 더 본다. 먼저 본 것이 나중에 전해지는 일이 없다.</summary>
    public void Look()
    {
        if (Interlocked.Increment(ref asked) > 1) return;
        _ = Aside.Run(() =>
        {
            int seen;
            do
            {
                seen = Volatile.Read(ref asked);
                var open = Find(); var file = open?.Path ?? places().FirstOrDefault(File.Exists); exe = file;
                var version = file is null ? null : VersionOf(file);
                ears?.Post(() => Tell(t => obs.App(file is not null, version, open?.Run, open?.Asking ?? false, t)));
            }
            while (Interlocked.Add(ref asked, -seen) > 0);
            return true;
        });
    }
    private static string? VersionOf(string file)
    {
        try { var v = FileVersionInfo.GetVersionInfo(file); return $"{v.FileMajorPart}.{v.FileMinorPart}.{v.FileBuildPart}"; }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException) { return null; }
    }
    /// <summary>먼저 켠 것 하나. 다른 사용자가 켜 둔 것은 세지 않는다.</summary>
    private static (string? Path, string Run, bool Asking)? Running()
    {
        using var processes = new Processes(); using var mine = Child.GetCurrentProcess(); (string? Path, string, uint Id)? first = null; var least = DateTime.MaxValue;
        foreach (var p in Child.GetProcessesByName(Path.GetFileNameWithoutExtension(Exe)))
            using (p)
                try { if (p.SessionId == mine.SessionId && p.StartTime is var at && at < least) { least = at; first = (processes.Of((uint)p.Id)?.Path is { Length: > 0 } path ? path : null, $"{p.Id}/{at.Ticks}", (uint)p.Id); } }
                catch (Exception e) when (e is Win32Exception or InvalidOperationException) { }  // 막 끝났다.
        return first is var (path_, run, id) ? (path_, run, Asking(id)) : null;
    }
    /// <summary>사람이 답할 창이 떠 있다. OBS의 본 창은 그동안 잠긴다. 내려가 있거나 트레이에 숨어 있어도 같다.</summary>
    private static unsafe bool Asking(uint process)
    {
        var asking = false;
        PInvoke.EnumWindows((h, unused) =>
        {
            uint owner; _ = PInvoke.GetWindowThreadProcessId(h, &owner);
            asking = owner == process && !PInvoke.IsWindowEnabled(h) && PInvoke.GetWindow(h, GET_WINDOW_CMD.GW_OWNER).IsNull && Foreground.ClassOf(h).StartsWith("Qt", StringComparison.Ordinal);
            return !asking;
        }, default);
        return asking;
    }
    /// <summary>같은 컴퓨터를 쓰는 다른 사람이 OBS보다 먼저 그 문을 차지하고 있을 수 있다. 그런 곳에는 말을 걸지 않는다. 누구인지 알 수 없으면 OBS로 본다.</summary>
    internal static unsafe bool Theirs(int port, int ours)
    {
        static int Of(uint raw) => IPAddress.NetworkToHostOrder((short)raw) & 0xFFFF;
        for (uint size = 1 << 15, tries = 0; tries < 4; tries++, size += 1 << 13)
        {
            var b = new byte[size];
            fixed (byte* at = b)
            {
                var e = (WIN32_ERROR)PInvoke.GetExtendedTcpTable(at, &size, false, (uint)AddressFamily.InterNetwork, TCP_TABLE_CLASS.TCP_TABLE_OWNER_PID_CONNECTIONS, 0);
                if (e == WIN32_ERROR.ERROR_INSUFFICIENT_BUFFER) continue;
                if (e != WIN32_ERROR.ERROR_SUCCESS) return true;
                foreach (var row in ((MIB_TCPTABLE_OWNER_PID*)at)->table.AsSpan((int)((MIB_TCPTABLE_OWNER_PID*)at)->dwNumEntries))
                    if (Of(row.dwLocalPort) == port && Of(row.dwRemotePort) == ours && row.dwLocalAddr == row.dwRemoteAddr)
                        try { using var it = Child.GetProcessById((int)row.dwOwningPid); using var mine = Child.GetCurrentProcess(); return it.SessionId == mine.SessionId && Exe.StartsWith(it.ProcessName, StringComparison.OrdinalIgnoreCase); }
                        catch (Exception x) when (x is ArgumentException or InvalidOperationException or Win32Exception) { return false; }  // 받자마자 사라졌다.
                return true;
            }
        }
        return true;
    }

    public void Watch(bool connected, Foreground.Ahead? ahead)
    {
        if (connected != wanted) { wanted = connected; Tell(t => obs.Want(connected, t)); }
        // 앱 목록은 몇 초마다 살핀다. 앞에 나온 OBS는 그보다 먼저 안다.
        if (ahead?.Process is not { } p || p.Id == met) return;
        met = p.Id; if (Path.GetFileName(p.Path).Equals(Exe, StringComparison.OrdinalIgnoreCase)) Look();
    }

    // ── 태블릿이 시키는 일 ──

    public void Press(string name, Args args, Action<Done> done) => Tell(t => obs.Do(name, args, t, done));
    public void Shoot(string item, Action<string?> done) => Tell(t => obs.Shoot(item, t, done));
    /// <summary>OBS의 동작은 앞에 있는 창과 상관없다. 지금 모습은 <see cref="Now"/>에 있다.</summary>
    public (string State, string? Mode) Of(uint process) => ("none", null);
    public void Run(uint process, string action, Action<Done> done) => done(new Done("failed", "update_host"));

    // ── 기계가 시키는 일 ──

    void Obs.IOut.Read() { var file = exe; _ = Aside.Run(() => { var s = Server(file); ears.Post(() => Tell(t => obs.Config(s, t))); return true; }); }
    void Obs.IOut.Dial(int port) => line = new Line(this, port);
    void Obs.IOut.Send(string text) => line?.Send(text);
    void Obs.IOut.Hang() { line?.Drop(); line = null; }
    /// <summary>줄이 먼저 끊기고 프로세스는 조금 뒤에 사라진다.</summary>
    void Obs.IOut.Look() { Look(); ears.After(1000, Look); ears.After(2500, Look); }
    void Obs.IOut.Live(Live live) { Now = live; ears.Live?.Invoke(); }
    void Obs.IOut.Jobs() => ears.Jobs();
    void Obs.IOut.Card()
    {
        var c = obs.Card; var next = new LinkCard(Pack, Obs.Name, c.State, null, c.Version, c.Steps is { } s ? App.Say(s) : null, c.State switch { "not_found" => null, "off" => "enable", _ => "disable" });
        if (next == Card) return;
        Card = next; ears.Card();
    }

    /// <summary>OBS의 WebSocket 설정. 들고 다니는(portable) OBS는 자기 폴더에 둔다.</summary>
    private ObsServer? Server(string? exe)
    {
        // <뿌리>\bin\64bit\obs64.exe
        var root = Path.GetDirectoryName(Path.GetDirectoryName(Path.GetDirectoryName(exe))); var own = root is null ? null : Path.Combine(root, "config");
        var portable = root is not null && new[] { "portable_mode", "obs_portable_mode", "portable_mode.txt", "obs_portable_mode.txt" }.Any(f => File.Exists(Path.Combine(root, f)));
        foreach (var folder in portable ? [own] : new[] { Roaming, own })
        {
            if (folder is null) continue;
            try
            {
                using var file = new FileStream(Path.Combine(folder, @"obs-studio\plugin_config\obs-websocket\config.json"), FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
                if (file.Length > 1 << 16) return null;
                using var text = new StreamReader(file); return ObsServer.Read(text.ReadToEnd());
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        }
        return null;
    }

    // ── 줄 ──

    private void From(Line from, Action<long> what) => ears.Post(() => { if (from == line) Tell(what); });
    private void Ended(Line from, int? code) => ears.Post(() => { if (from != line) return; line = null; Tell(t => obs.Closed(code, t)); });

    /// <summary>OBS로 가는 줄 하나. 놓은 줄에 대해서는 아무것도 알리지 않는다.</summary>
    private sealed class Line
    {
        /// <summary>한 번에 받는 글의 크기. 이보다 큰 것을 보내는 것은 OBS가 아니다.</summary>
        private const int Most = 4 << 20;
        /// <summary>놓기로 한 뒤 인사하고 끊기까지</summary>
        private const int Farewell = 500;

        private const string Proto = "obswebsocket.json";

        private readonly ObsLink link;
        private readonly ClientWebSocket socket = new();
        private readonly CancellationTokenSource stop = new();
        private readonly Channel<string> outbox = Channel.CreateUnbounded<string>(new UnboundedChannelOptions { SingleReader = true, SingleWriter = true });
        private volatile bool open, over;

        public Line(ObsLink link, int port) { this.link = link; _ = Task.Run(() => Hold(port)); }
        public void Send(string text) => outbox.Writer.TryWrite(text);
        /// <summary>놓는다. 아직 보내지 않은 것은 보내지 않는다.</summary>
        public void Drop() { over = true; outbox.Writer.TryComplete(); if (open) stop.CancelAfter(Farewell); else stop.Cancel(); }

        private async Task Hold(int port)
        {
            try
            {
                socket.Options.AddSubProtocol(Proto); socket.Options.Proxy = null; socket.Options.KeepAliveInterval = TimeSpan.Zero;
                using (var way = new SocketsHttpHandler { UseProxy = false, ConnectCallback = Reach }) using (var by = new HttpMessageInvoker(way)) await socket.ConnectAsync(new Uri($"ws://127.0.0.1:{port}"), by, stop.Token).ConfigureAwait(false);
                if (socket.SubProtocol != Proto) throw new IOException("OBS의 말을 하지 않는다");
                open = true; link.From(this, link.obs.Opened); _ = Write();
                await Read().ConfigureAwait(false);
            }
            catch (Exception e) when (Usual(e)) { }
            var code = (int?)socket.CloseStatus; outbox.Writer.TryComplete(); stop.Cancel(); socket.Dispose();
            link.Ended(this, code);
        }
        /// <summary>줄을 잇고, 말을 걸기 전에 맞은편이 누구인지 본다.</summary>
        private async ValueTask<Stream> Reach(SocketsHttpConnectionContext to, CancellationToken cancel)
        {
            var s = new Socket(AddressFamily.InterNetwork, SocketType.Stream, ProtocolType.Tcp) { NoDelay = true };
            try
            {
                await s.ConnectAsync(IPAddress.Loopback, to.DnsEndPoint.Port, cancel).ConfigureAwait(false);
                return link.Known(to.DnsEndPoint.Port, ((IPEndPoint)s.LocalEndPoint!).Port) ? new NetworkStream(s, true) : throw new IOException("그 문에는 다른 프로그램이 있다");
            }
            catch { s.Dispose(); throw; }
        }
        private async Task Read()
        {
            var all = new ArrayBufferWriter<byte>(1 << 14);
            while (all.WrittenCount <= Most)
            {
                var r = await socket.ReceiveAsync(all.GetMemory(1 << 13), stop.Token).ConfigureAwait(false);
                if (r.MessageType == WebSocketMessageType.Close) return;
                all.Advance(r.Count);
                if (!r.EndOfMessage) continue;
                if (r.MessageType == WebSocketMessageType.Text) { var text = Encoding.UTF8.GetString(all.WrittenSpan); link.From(this, t => link.obs.Heard(text, t)); }
                all.ResetWrittenCount();
            }
        }
        private async Task Write()
        {
            try
            {
                await foreach (var text in outbox.Reader.ReadAllAsync(stop.Token).ConfigureAwait(false)) { if (over) break; await socket.SendAsync(Encoding.UTF8.GetBytes(text), WebSocketMessageType.Text, true, stop.Token).ConfigureAwait(false); }
                await socket.CloseOutputAsync(WebSocketCloseStatus.NormalClosure, null, stop.Token).ConfigureAwait(false);
            }
            catch (Exception e) when (Usual(e)) { }
            stop.Cancel();
        }
        private static bool Usual(Exception e) => e is WebSocketException or OperationCanceledException or IOException or InvalidOperationException or HttpRequestException;
    }
}
