using System.Collections.Concurrent;
using System.Diagnostics;
using System.Net;
using System.Net.Sockets;
using System.Net.Security;
using System.Security.Authentication;
using System.Text;
using Deck.Pc;

namespace Deck.Tests;

/// <summary>지켜보는 폴더와 주소. 이 컴퓨터 안의 서버와 흉내 낸 폴더만 쓴다.</summary>
[TestClass]
public sealed class OutpostTests
{
    private static bool Until(Func<bool> ok, int ms = Vectors.Ample) { var t = Stopwatch.StartNew(); while (!ok()) { if (t.ElapsedMilliseconds > ms) return false; Thread.Sleep(5); } return true; }
    private static Pc.Settings.Watched W(string id, string kind, string where) => new(id, "이름 " + id, kind, where);
    private static Node Of(Outposts o, string id) => o.List().Single(n => n.Id == id);

    /// <summary>한 가지로만 답하는 웹 서버. 답이 null이면 아무 말도 하지 않는다.</summary>
    private sealed class Web : IDisposable
    {
        private readonly TcpListener door = new(IPAddress.Loopback, 0); public int Calls; public string Asked = ""; private readonly List<TcpClient> all = [];
        public string At => $"http://127.0.0.1:{((IPEndPoint)door.LocalEndpoint).Port}/상태";
        public Web(string? answer) { door.Start(); _ = Task.Run(async () => { try { while (true) { var c = await door.AcceptTcpClientAsync(); all.Add(c); Interlocked.Increment(ref Calls); var b = new byte[4096]; var n = await c.GetStream().ReadAsync(b); Asked = Encoding.UTF8.GetString(b, 0, n); if (answer is not null) { await c.GetStream().WriteAsync(Encoding.UTF8.GetBytes(answer)); c.Dispose(); } } } catch (Exception e) when (e is SocketException or ObjectDisposedException or IOException) { } }); }
        public void Dispose() { door.Dispose(); foreach (var c in all.ToList()) c.Dispose(); }
    }

    private sealed class TestIdentity : IDisposable
    {
        private readonly string name = "deck-lab-" + Guid.NewGuid();
        internal Identity Identity { get; }
        public TestIdentity() { Identity = new Identity(name); }
        public void Dispose() { Identity.Dispose(); Identity.Forget(name); }
    }

    [TestMethod(DisplayName = "상태 확인은 시스템에서 신뢰하지 않는 HTTPS 인증서를 거부한다")]
    public async Task VerifyHttps()
    {
        using var server = new TestIdentity();
        using var listener = new TcpListener(IPAddress.Loopback, 0);
        listener.Start();
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(10));
        using var watch = new Outposts(() => { });
        watch.Set([W("tls", "web", $"https://127.0.0.1:{((IPEndPoint)listener.LocalEndpoint).Port}/")]);
        watch.Look();
        using var client = await listener.AcceptTcpClientAsync(timeout.Token);
        await using var stream = new SslStream(client.GetStream());
        try
        {
            await stream.AuthenticateAsServerAsync(new SslServerAuthenticationOptions { ServerCertificateContext = SslStreamCertificateContext.Create(server.Identity.Certificate, null, offline: true) }, timeout.Token);
            var read = await stream.ReadAsync(new byte[16], timeout.Token);
            Assert.AreEqual(0, read, "신뢰를 확인하기 전에 HTTP 요청을 보냈다");
        }
        catch (Exception e) when (e is AuthenticationException or IOException) { }
        Assert.IsTrue(Until(() => Of(watch, "tls").State == "down"));
        Assert.AreEqual(Pc.App.Say("secureConnection"), Of(watch, "tls").Detail);
    }

    [TestMethod(DisplayName = "폴더와 주소의 상태를 읽고 언제 살핀 것인지 말한다")]
    public void States()
    {
        using var good = new Web("HTTP/1.1 204 No Content\r\nConnection: close\r\n\r\n"); using var bad = new Web("HTTP/1.1 503 Busy\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"); using var away = new Web("HTTP/1.1 302 Found\r\nLocation: http://192.0.2.1/\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"); using var noise = new Web("무슨 말인지 모를 답\r\n\r\n");
        var shut = new TcpListener(IPAddress.Loopback, 0); shut.Start(); var nobody = $"http://127.0.0.1:{((IPEndPoint)shut.LocalEndpoint).Port}/"; shut.Stop();
        var told = 0; using var o = new Outposts(() => Interlocked.Increment(ref told));
        o.Set([W("here", "folder", Path.GetTempPath()), W("gone", "folder", Path.Combine(Path.GetTempPath(), Guid.NewGuid().ToString())), W("odd", "folder", "::|"), W("good", "web", good.At), W("bad", "web", bad.At), W("away", "web", away.At), W("noise", "web", noise.At), W("nobody", "web", nobody), W("ftp", "web", "ftp://127.0.0.1/")]);
        Assert.IsTrue(o.List().All(n => n is { State: "unknown", AgeMs: null })); Assert.AreEqual(1, told); o.Look();
        Assert.IsTrue(Until(() => o.List().All(n => n.State != "unknown")), string.Join(' ', o.List().Where(n => n.State == "unknown").Select(n => n.Id))); Assert.IsTrue(Until(() => told == 10), $"{told}");
        CollectionAssert.AreEqual(new[] { "ok", "down", "down", "ok", "down", "ok", "down", "down", "down" }, o.List().Select(n => n.State).ToArray());
        Assert.IsTrue(Of(o, "here").Storage is >= 0 and <= 100); Assert.AreEqual("HTTP 오류 503", Of(o, "bad").Detail!.Ko); Assert.AreEqual("이름 here", Of(o, "here").Name);
        StringAssert.StartsWith(good.Asked, "GET /%EC%83%81%ED%83%9C HTTP/1.1\r\n"); Assert.IsFalse(good.Asked.Contains(Environment.UserName, StringComparison.OrdinalIgnoreCase)); Assert.IsFalse(good.Asked.Contains("Deck", StringComparison.OrdinalIgnoreCase), "무엇이 묻는지 밝히지 않는다");
        // 나이는 부를 때마다 새로 센다. 때가 되지 않았으면 다시 묻지 않는다.
        var age = Of(o, "good").AgeMs!.Value; Thread.Sleep(120); Assert.IsTrue(Of(o, "good").AgeMs - age is >= 100 and < 400); o.Look(); Thread.Sleep(50); Assert.AreEqual(1, good.Calls);
        // 이름만 바꾸거나 다른 것을 지워도 살핀 것은 남고, 주소가 달라지면 처음부터 다시 본다.
        o.Set([W("good", "web", good.At) with { Name = "새 이름" }, W("here", "web", good.At)]); Assert.AreEqual(("새 이름", "ok"), (Of(o, "good").Name, Of(o, "good").State)); Assert.IsNotNull(Of(o, "good").AgeMs); Assert.AreEqual("unknown", Of(o, "here").State); Assert.AreEqual(2, o.List().Count);
        o.Look(); Assert.IsTrue(Until(() => Of(o, "here").State == "ok")); Assert.AreEqual(2, good.Calls);
    }

    [TestMethod(DisplayName = "멈춘 공유 폴더가 여럿이어도 다른 일이 밀리지 않고 같은 곳에 겹쳐 묻지 않는다")]
    public void Stuck()
    {
        using var free = new ManualResetEventSlim(); var asks = new ConcurrentDictionary<string, int>(); var told = 0;
        using var o = new Outposts(() => Interlocked.Increment(ref told)) { Folder = f => { asks.AddOrUpdate(f, 1, (_, n) => n + 1); if (f == "빠름") return (true, 97); free.Wait(); return (true, 10); } };
        o.Set([.. Enumerable.Range(0, 32).Select(i => W("s" + i, "folder", "멈춤 " + i)), W("q", "folder", "빠름")]); o.Look();
        Assert.IsTrue(Until(() => Of(o, "q").State == "warn")); Assert.AreEqual("저장 공간이 부족합니다", Of(o, "q").Detail!.Ko); Assert.IsTrue(Until(() => asks.Count == 33));
        // 8초가 지나면 늦다고 말하고, 돌아오면 바로잡는다.
        Assert.IsTrue(Until(() => o.List().Count(n => n.State == "down") == 32, Vectors.Ample)); Assert.IsTrue(o.List().Where(n => n.State == "down").All(n => n.Detail!.Ko == "응답이 느립니다")); o.Look(); Thread.Sleep(50); Assert.IsTrue(asks.Values.All(n => n == 1));
        free.Set(); Assert.IsTrue(Until(() => o.List().All(n => n.State == "warn"))); Assert.AreEqual("응답이 느립니다", Of(o, "s0").Detail!.Ko); Assert.AreEqual(10, Of(o, "s0").Storage);
    }

    [TestMethod(DisplayName = "멈춘 공유 폴더가 32개여도 함께 쓰는 작업 스레드는 곧바로 일한다"), DoNotParallelize]
    public void Loose()
    {
        using var free = new ManualResetEventSlim(); var stuck = 0; using var o = new Outposts(() => { }) { Folder = _ => { Interlocked.Increment(ref stuck); free.Wait(); return (true, 10); } };
        o.Set([.. Enumerable.Range(0, 32).Select(i => W("s" + i, "folder", "멈춤 " + i))]); o.Look(); Assert.IsTrue(Until(() => stuck == 32));
        var turns = Enumerable.Range(0, 21).Select(_ => { var t = Stopwatch.StartNew(); Assert.IsTrue(Task.WhenAll(Enumerable.Range(0, 16).Select(_ => Task.Run(() => { }))).Wait(Vectors.Ample)); return t.ElapsedMilliseconds; }).Order().ToList();
        free.Set(); Assert.IsTrue(turns[10] < 100, string.Join(' ', turns));
    }

    [TestMethod(DisplayName = "답을 기다리는 동안 끝내도 넘어지지 않는다")]
    public void Ends()
    {
        using var mute = new Web(null); var told = 0; var o = new Outposts(() => Interlocked.Increment(ref told)); o.Set([W("m", "web", mute.At)]); o.Look(); Assert.IsTrue(Until(() => mute.Calls == 1)); o.Dispose(); Thread.Sleep(150); Assert.AreEqual(1, told, "끝낸 뒤에는 알리지 않는다");
    }
}
