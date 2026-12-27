using System.Diagnostics;
using System.Net;
using System.Net.Security;
using System.Net.Sockets;
using System.Net.WebSockets;
using System.Text;
using Deck.Pc;

namespace Deck.Tests;

/// <summary>태블릿이 붙는 문을 규약대로, 그리고 규약과 다르게 두드린다.</summary>
[TestClass]
public sealed class ServerTests
{
    private sealed class Ear(ISocket socket, Action<ISocket, string> heard, Action gone) : IEar { public void Text(string text) => heard(socket, text); public void Closed() => gone(); }

    /// <summary>시험용 문 하나. 받은 말마다 답하는 일을 정할 수 있다.</summary>
    private sealed class Door : IDisposable
    {
        public readonly string Key = "deck-lab-" + Guid.NewGuid(); public readonly Identity Identity; public readonly Server Server; private readonly Loop loop;
        public int Opened, Gone; public readonly List<string> Heard = []; public Action<ISocket, string> Answer = (s, t) => s.Send(t);
        public Door()
        {
            Identity = new Identity(Key); loop = new Loop("시험", ApartmentState.MTA).Start();
            Server = new Server(Identity, loop.Post, s => { Interlocked.Increment(ref Opened); s.Send("안녕"); return new Ear(s, (x, t) => { lock (Heard) Heard.Add(t); Answer(x, t); }, () => Interlocked.Increment(ref Gone)); }, IPAddress.IsLoopback);
            Assert.HasCount(1, Server.Open([IPAddress.Loopback], [0], out _));
        }
        public void Dispose() { Server.Dispose(); loop.Dispose(); Identity.Dispose(); Identity.Forget(Key); }

        /// <param name="patience">닫힌 문은 Windows가 2초쯤 두드려 본 뒤에야 닫혔다고 한다. 닫혀 있어야 할 때는 이만큼만 기다린다.</param>
        public async Task<SslStream> Tls(IPAddress? at = null, int patience = Vectors.Ample)
        {
            var t = new TcpClient { NoDelay = true }; await t.ConnectAsync(new IPEndPoint(at ?? IPAddress.Loopback, Server.Port), new CancellationTokenSource(patience).Token);
            var s = new SslStream(t.GetStream(), false, (_, c, _, _) => c is not null && Proof.Hash(new System.Security.Cryptography.X509Certificates.X509Certificate2(c).PublicKey.ExportSubjectPublicKeyInfo()) == Identity.Spki);
            await s.AuthenticateAsClientAsync(new SslClientAuthenticationOptions { TargetHost = "deck" });
            return s;
        }
        public const string Good = "GET /v1 HTTP/1.1\r\nHost: deck\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Protocol: deck.1\r\n\r\n";
        public async Task<string> Ask(string request)
        {
            using var s = await Tls(); await s.WriteAsync(Encoding.Latin1.GetBytes(request)); return await Line(s);
        }
        public static async Task<string> Line(SslStream s)
        {
            var b = new byte[4096]; var n = 0;
            try { while (n < b.Length) { var got = await s.ReadAsync(b.AsMemory(n)); if (got == 0) break; n += got; if (b.AsSpan(0, n).IndexOf("\r\n\r\n"u8) >= 0) break; } } catch (IOException) { }
            return Encoding.Latin1.GetString(b, 0, n);
        }
        public async Task<WebSocket> Socket(IPAddress? at = null, int patience = Vectors.Ample)
        {
            var s = await Tls(at, patience); await s.WriteAsync(Encoding.Latin1.GetBytes(Good)); var b = new byte[1]; var head = new StringBuilder();
            while (!head.ToString().EndsWith("\r\n\r\n", StringComparison.Ordinal)) { Assert.AreEqual(1, await s.ReadAsync(b)); head.Append((char)b[0]); }
            StringAssert.StartsWith(head.ToString(), "HTTP/1.1 101 "); StringAssert.Contains(head.ToString(), "Sec-WebSocket-Accept: s3pPLMBiTxaQ9kYGzzhZRbK+xOo=\r\n");
            return WebSocket.CreateFromStream(s, new WebSocketCreationOptions { SubProtocol = "deck.1", KeepAliveInterval = TimeSpan.Zero });
        }
    }
    private static async Task<string?> Next(WebSocket w)
    {
        var b = new byte[70000]; var n = 0;
        try { while (true) { var r = await w.ReceiveAsync(b.AsMemory(n), new CancellationTokenSource(5000).Token); if (r.MessageType == WebSocketMessageType.Close) return null; n += r.Count; if (r.EndOfMessage) return Encoding.UTF8.GetString(b, 0, n); } }
        catch (WebSocketException) { return null; }
    }
    private static Task Say(WebSocket w, string t) => w.SendAsync(Encoding.UTF8.GetBytes(t), WebSocketMessageType.Text, true, default);
    private static async Task Until(Func<bool> ok, string what) { var t = Stopwatch.StartNew(); while (!ok()) { Assert.IsTrue(t.ElapsedMilliseconds < Vectors.Ample, what); await Task.Delay(5); } }

    [TestMethod(DisplayName = "규약과 다른 요청은 받지 않는다")]
    public async Task Refuses()
    {
        using var d = new Door(); string With(string from, string to) => Door.Good.Contains(from) ? Door.Good.Replace(from, to) : throw new InvalidOperationException(from);
        foreach (var (request, code) in new (string, int)[]
        {
            (With("Host: deck\r\n", "Host: deck\r\nOrigin: https://example.com\r\n"), 403), (With("Host: deck\r\n", "Host: deck\r\norigin: null\r\n"), 403), (With("/v1", "/"), 404), (With("/v1", "/v1/"), 404), (With("/v1", "/v1?x=1"), 404),
            (With("deck.1", "deck.2"), 404), (With("Sec-WebSocket-Protocol: deck.1\r\n", ""), 404), (With("GET", "POST"), 400), (With("HTTP/1.1", "HTTP/1.0"), 400), (With("Upgrade: websocket\r\n", ""), 400), (With("Connection: Upgrade\r\n", ""), 400),
            (With("Version: 13", "Version: 8"), 400), (With("dGhlIHNhbXBsZSBub25jZQ==", "dGhlIHNhbXBsZQ=="), 400), (With("dGhlIHNhbXBsZSBub25jZQ==", "!!!!IHNhbXBsZSBub25jZQ=="), 400), (With("Host: deck", "Host : deck"), 400), (With("Host: deck\r\n", "Host: deck\r\n folded: x\r\n"), 400),
            (With("Host: deck\r\n", "Host: deck\r\nHost: deck\r\n"), 400), (Door.Good + "GET", 400), ("\r\n\r\n", 400),
        }) StringAssert.StartsWith(await d.Ask(request), $"HTTP/1.1 {code} ", request);
        Assert.AreEqual("", await d.Ask("GET /v1 HTTP/1.1\r\n" + string.Concat(Enumerable.Repeat("X: " + new string('x', 1000) + "\r\n", 9)))); Assert.AreEqual(0, d.Opened);
        // 여러 프로토콜을 함께 적거나 두 줄로 나눠 적어도 우리 것이 있으면 받는다.
        StringAssert.StartsWith(await d.Ask(With("deck.1", "chat, deck.1")), "HTTP/1.1 101 "); StringAssert.StartsWith(await d.Ask(With("Sec-WebSocket-Protocol: deck.1\r\n", "Sec-WebSocket-Protocol: chat\r\nSec-WebSocket-Protocol: deck.1\r\n")), "HTTP/1.1 101 ");
        await Until(() => d.Gone == 2, "끊긴 줄을 치우지 않았다"); Assert.AreEqual(2, d.Opened);
    }

    [TestMethod(DisplayName = "열어 둘 주소가 바뀌어도 포트와 이어진 줄은 그대로다"), DoNotParallelize]
    public async Task Moves()
    {
        using var d = new Door(); var port = d.Server.Port; var two = IPAddress.Parse("127.0.0.2"); IPAddress one = IPAddress.Loopback, any = IPAddress.Any;
        async Task<bool> In(IPAddress at, bool open)
        {
            try
            {
                using var w = await d.Socket(at, open ? Vectors.Ample : 300);
                Assert.AreEqual("안녕", await Next(w), $"{at}:{d.Server.Port}");
                return true;
            }
            catch (Exception e) when (!open && e is SocketException or OperationCanceledException) { return false; }
        }
        void Now(IPAddress[] want, bool full = false, params int[] ports) { var got = d.Server.Open(want, [d.Server.Port, .. ports], out var busy); CollectionAssert.AreEquivalent(want, got.ToArray()); Assert.AreEqual(full, busy); }
        using var line = await d.Socket(); Assert.AreEqual("안녕", await Next(line)); Assert.IsFalse(await In(two, false));
        // 더하고, 빼고, 모두로 바꾸고, 하나로 돌아와도 같은 포트다. 이미 이어진 줄은 끊기지 않는다.
        foreach (var (want, first, second) in new (IPAddress[], bool, bool)[] { ([one, two], true, true), ([two], false, true), ([any], true, true), ([one], true, false), ([], false, false), ([one, two], true, true), ([one, two], true, true) })
        {
            Now(want); Assert.AreEqual(port, d.Server.Port); Assert.AreEqual((first, second), (await In(one, first), await In(two, second)), string.Join(",", want.Select(a => a.ToString()))); await Say(line, "아직"); Assert.AreEqual("아직", await Next(line));
        }
        // 이 컴퓨터에 없는 주소는 건너뛴다. 모두 없으면 열지 않지만 포트가 모자란 것은 아니다.
        var gone = IPAddress.Parse("192.0.2.1"); CollectionAssert.AreEquivalent(new[] { one }, d.Server.Open([gone, one], [port], out var full).ToArray()); Assert.IsFalse(full); Assert.IsEmpty(d.Server.Open([gone], [port], out full)); Assert.IsFalse(full);
        // 한 주소에서라도 그 포트를 다른 프로그램이 쓰면 모두 다음 포트로 옮긴다.
        using var other = new TcpListener(two, 0); other.Start(); var taken = ((IPEndPoint)other.LocalEndpoint).Port; using var spare = new TcpListener(one, 0); spare.Start(); var next = ((IPEndPoint)spare.LocalEndpoint).Port; spare.Dispose();
        CollectionAssert.AreEquivalent(new[] { one, two }, d.Server.Open([one, two], [taken, next], out full).ToArray()); Assert.IsFalse(full); Assert.AreEqual(next, d.Server.Port); Assert.IsTrue(await In(one, true) && await In(two, true));
        Assert.IsEmpty(d.Server.Open([one, two], [taken], out full)); Assert.IsTrue(full, "쓸 포트가 없다"); await Say(line, "끝까지"); Assert.AreEqual("끝까지", await Next(line));
    }

    [TestMethod(DisplayName = "말은 순서대로 오가고 긴 말과 이진 프레임은 끊는다")]
    public async Task Talks()
    {
        using var d = new Door(); using var w = await d.Socket(); Assert.AreEqual("안녕", await Next(w));
        for (var i = 0; i < 500; i++) await Say(w, $"{i} 글자 🎛"); for (var i = 0; i < 500; i++) Assert.AreEqual($"{i} 글자 🎛", await Next(w));
        // 나뉘어 와도 하나다. 최대 길이까지 받는다.
        var most = new string('가', Limits.MessageBytes / 3) + new string('x', Limits.MessageBytes % 3); Assert.AreEqual(Limits.MessageBytes, Encoding.UTF8.GetByteCount(most));
        await w.SendAsync(Encoding.UTF8.GetBytes("앞"), WebSocketMessageType.Text, false, default); await w.SendAsync(Encoding.UTF8.GetBytes("뒤"), WebSocketMessageType.Text, true, default); Assert.AreEqual("앞뒤", await Next(w));
        await Say(w, most); Assert.AreEqual(most, await Next(w)); await Say(w, most + "z"); Assert.IsNull(await Next(w)); await Until(() => d.Gone == 1, "긴 말에 끊지 않았다");
        using var x = await d.Socket(); await Next(x); await x.SendAsync(new byte[3], WebSocketMessageType.Binary, true, default); Assert.IsNull(await Next(x)); await Until(() => d.Gone == 2, "이진 프레임에 끊지 않았다");
    }

    [TestMethod(DisplayName = "보낸 말이 나간 뒤에 닫는다")]
    public async Task Closes()
    {
        using var d = new Door(); d.Answer = (s, _) => { for (var i = 0; i < 200; i++) s.Send($"{i}"); s.Close(); s.Send("닫은 뒤"); };
        using var w = await d.Socket(); await Next(w); await Say(w, "끝"); for (var i = 0; i < 200; i++) Assert.AreEqual($"{i}", await Next(w));
        Assert.IsNull(await Next(w)); await Until(() => d.Gone == 1, "닫히지 않았다");
    }

    /// <summary>끝낼 때 기다리는 시간은 0.3초다. 나란히 돌면 다른 시험의 쓰레기를 치우는 데 그 시간을 다 쓰므로 혼자 돈다.</summary>
    [TestMethod(DisplayName = "프로그램을 끝내도 마지막 말은 나간다"), DoNotParallelize]
    public async Task SaysBye()
    {
        for (var i = 0; i < 20; i++)
        {
            ISocket? line = null; var d = new Door(); d.Answer = (s, _) => Volatile.Write(ref line, s);
            using var w = await d.Socket(); await Next(w); await Say(w, "여기"); await Until(() => Volatile.Read(ref line) is not null, "말이 닿지 않았다");
            // 닫으라고 한 바로 다음에 끝낸다. 태블릿은 닫자는 말까지 받으면 끊는다.
            var last = Last(w); line!.Send("잘 있어"); line.Close(); d.Dispose(); Assert.AreEqual("잘 있어", await last);
        }
        static async Task<string?> Last(WebSocket w) { var said = await Next(w); if (await Next(w) is null) w.Dispose(); return said; }
        // 닫지 않은 줄이 남아 있어도 오래 기다리지 않는다.
        var open = new Door(); using var x = await open.Socket(); await Next(x); var wait = Stopwatch.StartNew(); open.Dispose(); Console.WriteLine($"열린 채로 끝내기 {wait.ElapsedMilliseconds} ms"); Assert.IsNull(await Next(x)); Assert.IsLessThan(Vectors.Ample, wait.ElapsedMilliseconds);
    }

    [TestMethod(DisplayName = "받지 않는 상대에게 끝없이 쌓지 않는다")]
    public async Task Deaf()
    {
        using var d = new Door(); var big = new string('x', 60000); d.Answer = (s, _) => { for (var i = 0; i < 2000; i++) s.Send(big); };
        using var w = await d.Socket(); await Say(w, "쏟아 줘"); await Until(() => d.Gone == 1, "끊지 않았다");
    }

    [TestMethod(DisplayName = "인사하지 않는 연결이 많아도 새 태블릿은 붙는다")]
    public async Task Crowd()
    {
        using var d = new Door(); var idle = new List<TcpClient>();
        for (var i = 0; i < 80; i++) { var t = new TcpClient(); await t.ConnectAsync(IPAddress.Loopback, d.Server.Port); idle.Add(t); }
        var began = Stopwatch.StartNew(); using var w = await d.Socket(); Assert.AreEqual("안녕", await Next(w)); Console.WriteLine($"빈 연결 80개 뒤에 이어지기까지 {began.ElapsedMilliseconds} ms");
        // 오래된 것부터 끊겼다. 처음 연결들은 이미 닫혀 있다.
        var b = new byte[1]; Assert.AreEqual(0, await idle[0].GetStream().ReadAsync(b, new CancellationTokenSource(1000).Token)); foreach (var t in idle) t.Dispose();
        // 이어진 줄은 뒤에 몰려온 연결 때문에 끊기지 않는다.
        for (var i = 0; i < 40; i++) { using var t = new TcpClient(); await t.ConnectAsync(IPAddress.Loopback, d.Server.Port); }
        await Say(w, "아직 있다"); Assert.AreEqual("아직 있다", await Next(w));
    }

    [TestMethod(DisplayName = "늦게 인사하면 5초에 끊는다")]
    public async Task Late()
    {
        using var d = new Door(); using var s = await d.Tls(); await s.WriteAsync("GET /v1 HTTP/1.1\r\n"u8.ToArray()); var t = Stopwatch.StartNew(); Assert.AreEqual("", await Door.Line(s)); Assert.IsTrue(t.ElapsedMilliseconds is > 3500 and < Vectors.Ample, $"{t.ElapsedMilliseconds}");
    }

    [TestMethod(DisplayName = "보내고 답을 받는 시간"), DoNotParallelize]
    public async Task Fast()
    {
        using var d = new Door(); using var w = await d.Socket(); await Next(w); var all = new List<double>();
        for (var i = 0; i < 1000; i++) { var t = Stopwatch.GetTimestamp(); await Say(w, "x"); await Next(w); all.Add(Stopwatch.GetElapsedTime(t).TotalMilliseconds); }
        all.Sort(); Console.WriteLine($"왕복 p50 {all[500]:0.000} · p95 {all[950]:0.000} · 최대 {all[^1]:0.000} ms"); Assert.IsTrue(all[950] < 5, $"{all[950]}");
    }
}
