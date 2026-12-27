using System.Buffers;
using System.Net;
using System.Net.Security;
using System.Net.Sockets;
using System.Net.WebSockets;
using System.Security.Authentication;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Channels;

namespace Deck.Pc;

/// <summary>이어진 줄에서 온 것을 듣는 쪽. 판단하는 스레드에서만 부른다.</summary>
internal interface IEar { void Text(string text); void Closed(); }

/// <summary>
/// 태블릿이 붙는 문. 규약은 contract/protocol.ts의 머리글이다. 여기서는 형식만 보고, 누구인지는 <see cref="Host"/>가 묻는다.
/// 요청은 한 가지뿐이라 웹 서버를 쓰지 않는다. 그 한 가지와 조금이라도 다르면 답하고 끊는다.
/// </summary>
internal sealed class Server : IDisposable
{
    private const int Greeting = 5000, Doorstep = 16, Head = 8192, Backlog = 512, Farewell = 300;
    private const string Protocol = "deck.1", Magic = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11";

    private readonly Action<Action> post;
    private readonly Func<ISocket, IEar> connect;
    private readonly Func<IPAddress, bool> ours;
    private readonly SslServerAuthenticationOptions tls;
    private volatile IReadOnlyList<TcpListener> doors = [];
    private readonly CancellationTokenSource stop = new();
    /// <summary>아직 이어지지 않은 연결. 넘치면 오래된 것부터 끊는다.</summary>
    private readonly LinkedList<CancellationTokenSource> waiting = [];
    /// <summary>이어진 줄. 닫히면 끝난다.</summary>
    private readonly HashSet<Task> lines = [];
    public int Port { get; private set; }

    /// <param name="post">판단하는 스레드에 일을 맡긴다.</param>
    /// <param name="connect">판단하는 스레드에서 부른다.</param>
    /// <param name="ours">이 주소로 들어온 연결을 받는가. VPN이나 가상 어댑터로 들어온 것은 받지 않는다.</param>
    public Server(Identity identity, Action<Action> post, Func<ISocket, IEar> connect, Func<IPAddress, bool> ours)
    {
        this.post = post; this.connect = connect; this.ours = ours;
        tls = new SslServerAuthenticationOptions
        {
            ServerCertificateContext = SslStreamCertificateContext.Create(identity.Certificate, null, offline: true), EnabledSslProtocols = SslProtocols.Tls12 | SslProtocols.Tls13,
            EncryptionPolicy = EncryptionPolicy.RequireEncryption, AllowRenegotiation = false, CertificateRevocationCheckMode = System.Security.Cryptography.X509Certificates.X509RevocationMode.NoCheck,
        };
    }

    /// <summary>
    /// 이 주소들에서만 같은 포트로 문을 열어 두고, 연 주소를 돌려준다. 이미 열려 있는 것은 건드리지 않고 나머지만 열고 닫는다. 한 주소에서라도 다른 프로그램이 그 포트를 쓰고 있으면
    /// 모두 다음 포트로 옮긴다. 그사이 없어진 주소는 건너뛴다. 이미 이어진 연결은 그대로 둔다.
    /// </summary>
    /// <param name="ports">앞의 것부터 써 본다. 지금 쓰는 포트가 앞에 와야 옮기지 않는다.</param>
    /// <param name="busy">모든 포트를 다른 프로그램이 쓰고 있다.</param>
    public IReadOnlyList<IPAddress> Open(IReadOnlyList<IPAddress> at, IEnumerable<int> ports, out bool busy)
    {
        busy = false; Keep(d => at.Contains(AtOf(d).Address)); if (at.Count == 0) return [];
        foreach (var port in ports)
        {
            busy = false; if (port != Port) Shut();
            foreach (var address in at.Except(doors.Select(d => AtOf(d).Address)).ToList())
            {
                var door = new TcpListener(address, doors.Count > 0 ? Port : port); door.Server.ExclusiveAddressUse = true;
                try { door.Start(64); }
                catch (SocketException e) { door.Dispose(); if (e.SocketErrorCode is SocketError.AddressAlreadyInUse or SocketError.AccessDenied) { busy = true; break; } continue; }
                Port = AtOf(door).Port; doors = [.. doors, door]; _ = Accept(door);
            }
            if (!busy) return [.. doors.Select(d => AtOf(d).Address)];
            Shut();
        }
        return [];
    }
    private static IPEndPoint AtOf(TcpListener door) => (IPEndPoint)door.LocalEndpoint;
    private void Keep(Func<TcpListener, bool> stays) { var old = doors; doors = [.. old.Where(stays)]; foreach (var d in old.Except(doors)) d.Dispose(); }
    /// <summary>문을 닫는다. 이미 이어진 연결은 그대로 둔다.</summary>
    public void Shut() => Keep(_ => false);
    /// <summary>끝낸다. 닫기로 한 줄은 상대가 마지막 말을 받고 끊을 때까지 잠깐 기다린다. 읽던 중에 이쪽에서 먼저 끊으면 이미 보낸 말까지 사라질 수 있다.</summary>
    public void Dispose()
    {
        Shut(); Task[] last; lock (lines) last = [.. lines];
        Task.WaitAll(last, Farewell); stop.Cancel();
    }

    private async Task Accept(TcpListener door)
    {
        while (true)
        {
            Socket socket;
            try { socket = await door.AcceptSocketAsync(stop.Token).ConfigureAwait(false); }
            catch (Exception e) when (e is ObjectDisposedException or OperationCanceledException or InvalidOperationException) { return; }
            catch (SocketException) { if (!doors.Contains(door)) return; await Task.Delay(50).ConfigureAwait(false); continue; }
            if (socket.LocalEndPoint is not IPEndPoint at || !ours(at.Address)) { socket.Dispose(); continue; }
            _ = Task.Run(() => Serve(socket));
        }
    }

    private async Task Serve(Socket socket)
    {
        using var limit = CancellationTokenSource.CreateLinkedTokenSource(stop.Token); limit.CancelAfter(Greeting);
        var place = Wait(limit);
        SslStream? s = null; Line? line = null;
        try
        {
            socket.NoDelay = true;
            s = new SslStream(new NetworkStream(socket, true));
            await s.AuthenticateAsServerAsync(tls, limit.Token).ConfigureAwait(false);
            if (await Upgrade(s, limit.Token).ConfigureAwait(false)) line = new Line(s, WebSocket.CreateFromStream(s, new WebSocketCreationOptions { IsServer = true, SubProtocol = Protocol, KeepAliveInterval = TimeSpan.Zero }));
        }
        // 형식이 틀렸거나 늦거나 끊겼다. 누구인지도 모르는 상대이므로 적어 둘 것이 없다.
        catch (Exception e) when (e is IOException or AuthenticationException or OperationCanceledException or SocketException or ObjectDisposedException or InvalidOperationException or CryptographicException) { }
        finally { Leave(place); }
        if (line is null) { if (s is not null) await s.DisposeAsync().ConfigureAwait(false); else socket.Dispose(); return; }
        // 첫 말이 나가기 전에 적어 둔다. 이어지자마자 끝낼 때도 기다릴 줄에 든다.
        var over = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously); lock (lines) lines.Add(over.Task);
        try { await line.Run(post, connect, stop.Token).ConfigureAwait(false); } finally { lock (lines) lines.Remove(over.Task); over.SetResult(); }
    }
    private LinkedListNode<CancellationTokenSource> Wait(CancellationTokenSource limit)
    {
        CancellationTokenSource? oldest = null; LinkedListNode<CancellationTokenSource> place;
        lock (waiting) { if (waiting.Count >= Doorstep) { oldest = waiting.First!.Value; waiting.RemoveFirst(); } place = waiting.AddLast(limit); }
        try { oldest?.Cancel(); } catch (ObjectDisposedException) { }
        return place;
    }
    private void Leave(LinkedListNode<CancellationTokenSource> place) { lock (waiting) if (place.List == waiting) waiting.Remove(place); }

    // ── 인사말 ──

    /// <summary>웹소켓으로 바꾸자는 요청 하나를 읽고 답한다. false면 거절했다.</summary>
    private static async Task<bool> Upgrade(SslStream s, CancellationToken stop)
    {
        var b = new byte[Head]; var n = 0;
        while (true)
        {
            var got = await s.ReadAsync(b.AsMemory(n), stop).ConfigureAwait(false);
            if (got == 0) return false;
            n += got;
            var end = b.AsSpan(0, n).IndexOf("\r\n\r\n"u8);
            if (end >= 0)
            {
                // 답을 받기 전에는 아무것도 보내지 않는 것이 규칙이다. 먼저 보낸 것이 있으면 상대가 이 규약을 쓰지 않는다.
                var (code, key) = end + 4 == n ? Judge(Encoding.Latin1.GetString(b, 0, end)) : (400, "");
                await s.WriteAsync(Encoding.ASCII.GetBytes(code == 101
                    ? $"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: {Convert.ToBase64String(SHA1.HashData(Encoding.ASCII.GetBytes(key + Magic)))}\r\nSec-WebSocket-Protocol: {Protocol}\r\n\r\n"
                    : $"HTTP/1.1 {code} -\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"), stop).ConfigureAwait(false);
                return code == 101;
            }
            if (n == b.Length) return false;
        }
    }
    /// <summary>101이면 받아들인다. key는 답에 쓸 값</summary>
    internal static (int Code, string Key) Judge(string head)
    {
        var lines = head.Split("\r\n"); var first = lines[0].Split(' ');
        if (first.Length != 3 || first[0] != "GET" || first[2] != "HTTP/1.1") return (400, "");
        var h = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        foreach (var l in lines.AsSpan(1))
        {
            var at = l.IndexOf(':');
            if (at <= 0 || l[..at].Any(c => c <= ' ')) return (400, "");
            var name = l[..at]; var value = l[(at + 1)..].Trim();
            if (h.TryGetValue(name, out var before)) { if (!name.Equals("Sec-WebSocket-Protocol", StringComparison.OrdinalIgnoreCase)) return (400, ""); h[name] = before + "," + value; } else h[name] = value;
        }
        bool Has(string name, string value) => h.TryGetValue(name, out var v) && v.Split(',').Any(x => x.Trim().Equals(value, StringComparison.OrdinalIgnoreCase));
        if (h.ContainsKey("Origin")) return (403, "");                                 // 웹 브라우저
        if (first[1] != "/v1") return (404, "");
        if (!Has("Upgrade", "websocket") || !Has("Connection", "upgrade") || !Has("Sec-WebSocket-Version", "13") || !h.TryGetValue("Sec-WebSocket-Key", out var key)) return (400, "");
        Span<byte> raw = stackalloc byte[32];
        if (key.Length != 24 || !Convert.TryFromBase64String(key, raw, out var size) || size != 16) return (400, "");
        return Has("Sec-WebSocket-Protocol", Protocol) ? (101, key) : (404, "");
    }

    // ── 이어진 줄 ──

    private sealed class Line(SslStream stream, WebSocket ws) : ISocket
    {
        /// <summary>처리하지 못한 메시지가 이만큼 쌓이면 더 읽지 않는다.</summary>
        private readonly SemaphoreSlim room = new(64);
        private readonly Channel<string> outbox = Channel.CreateUnbounded<string>(new UnboundedChannelOptions { SingleReader = true });
        private readonly CancellationTokenSource cut = new();
        private int pending;

        // 판단하는 스레드에서 부른다. 곧바로 돌아온다.
        public void Send(string text)
        {
            // 받지 않는 상대에게 쌓아 두지 않는다.
            if (Interlocked.Increment(ref pending) > Backlog) { cut.Cancel(); return; }
            outbox.Writer.TryWrite(text);
        }
        /// <summary>보낸 말이 나간 뒤에 닫는다.</summary>
        public void Close() => outbox.Writer.TryComplete();

        public async Task Run(Action<Action> post, Func<ISocket, IEar> connect, CancellationToken stop)
        {
            IEar? session = null;
            using var both = CancellationTokenSource.CreateLinkedTokenSource(stop, cut.Token);
            post(() => session = connect(this));
            var write = Write(both.Token);
            var read = Read(text => post(() => { room.Release(); session?.Text(text); }), both.Token);
            // 한쪽이 끝나면 다른 쪽도 끝낸다. 닫자고 한 뒤에는 상대가 받을 시간을 잠깐 준다.
            if (await Task.WhenAny(read, write).ConfigureAwait(false) == write) await Task.WhenAny(read, Task.Delay(500, CancellationToken.None)).ConfigureAwait(false);
            await both.CancelAsync().ConfigureAwait(false); ws.Abort();
            await Task.WhenAll(read, write).ConfigureAwait(false);
            post(() => session?.Closed());
            ws.Dispose(); await stream.DisposeAsync().ConfigureAwait(false);
        }

        private async Task Read(Action<string> heard, CancellationToken stop)
        {
            var b = ArrayPool<byte>.Shared.Rent(Limits.MessageBytes + 1);
            try
            {
                while (true)
                {
                    var n = 0;
                    while (true)
                    {
                        var r = await ws.ReceiveAsync(b.AsMemory(n, Limits.MessageBytes + 1 - n), stop).ConfigureAwait(false);
                        n += r.Count;
                        // 이진 프레임과 너무 긴 말은 규약에 없다.
                        if (r.MessageType != WebSocketMessageType.Text || n > Limits.MessageBytes) return;
                        if (r.EndOfMessage) break;
                    }
                    await room.WaitAsync(stop).ConfigureAwait(false);
                    heard(Encoding.UTF8.GetString(b, 0, n));
                }
            }
            catch (Exception e) when (Broken(e)) { }
            finally { ArrayPool<byte>.Shared.Return(b); }
        }
        private async Task Write(CancellationToken stop)
        {
            var b = new ArrayBufferWriter<byte>(4096);
            try
            {
                await foreach (var text in outbox.Reader.ReadAllAsync(stop).ConfigureAwait(false))
                {
                    b.ResetWrittenCount(); Encoding.UTF8.GetBytes(text, b);
                    await ws.SendAsync(b.WrittenMemory, WebSocketMessageType.Text, true, stop).ConfigureAwait(false);
                    Interlocked.Decrement(ref pending);
                }
                await ws.CloseOutputAsync(WebSocketCloseStatus.NormalClosure, null, stop).ConfigureAwait(false);
            }
            catch (Exception e) when (Broken(e)) { }
        }
        private static bool Broken(Exception e) => e is WebSocketException or OperationCanceledException or IOException or ObjectDisposedException or SocketException or InvalidOperationException;
    }
}
