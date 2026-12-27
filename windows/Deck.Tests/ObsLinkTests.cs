using System.Diagnostics;
using System.Net;
using System.Net.Sockets;
using System.Net.WebSockets;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;
using Deck.Pc;
using Windows.Win32;
using Windows.Win32.Foundation;
using Windows.Win32.UI.WindowsAndMessaging;

namespace Deck.Tests;

/// <summary>OBS와 이어진 줄에서 파일과 소켓과 프로세스를 다루는 부분. 판단은 ObsTests가 기록으로 본다.</summary>
[TestClass]
public sealed partial class ObsLinkTests
{
    private const string Password = "시험-비밀번호 \"따옴표\"";

    /// <summary>OBS 흉내. 물으면 정해 둔 대로 답하고 시킨 것을 적어 둔다.</summary>
    private sealed partial class Fake : IDisposable
    {
        private const string Challenge = "+IxH4CnCiqpX1rM9scsNynZzbOe4KhDeYcTNS3PDaeY=", Salt = "lM1GncleQOaCu9lT1yeUZhFYnqhsLLP1G5lAGo3ixaI=";
        private readonly TcpListener door = new(IPAddress.Loopback, 0);
        private readonly SemaphoreSlim turn = new(1);
        public readonly List<string> Asked = []; public readonly List<string> Head = [];
        public string Secret = Password; public volatile bool Recording, Mute, Stuck; public volatile int Comes, Byes; public volatile WebSocket? Line;
        public int Port => ((IPEndPoint)door.LocalEndpoint).Port;
        public Fake() { door.Start(); _ = Task.Run(async () => { try { while (true) { var c = await door.AcceptTcpClientAsync(); _ = Task.Run(() => Talk(c)); } } catch (Exception e) when (e is SocketException or ObjectDisposedException or InvalidOperationException) { } }); }
        public void Dispose() { door.Stop(); Line?.Abort(); }

        [GeneratedRegex("(?im)^Sec-WebSocket-Key: *(.+?)\r$")] private static partial Regex Key();
        private async Task Talk(TcpClient c)
        {
            using var _ = c; var s = c.GetStream(); var head = new StringBuilder(); var one = new byte[1];
            while (head.Length < 4 || head.ToString(head.Length - 4, 4) != "\r\n\r\n") { if (await s.ReadAsync(one) == 0) return; head.Append((char)one[0]); }
            lock (Head) Head.Add(head.ToString());
            await s.WriteAsync(Encoding.ASCII.GetBytes($"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: {Convert.ToBase64String(SHA1.HashData(Encoding.ASCII.GetBytes(Key().Match(head.ToString()).Groups[1].Value + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11")))}\r\nSec-WebSocket-Protocol: obswebsocket.json\r\n\r\n"));
            using var w = WebSocket.CreateFromStream(s, true, "obswebsocket.json", Timeout.InfiniteTimeSpan); Line = w; Comes++;
            try
            {
                await Say(w, new JsonObject { ["op"] = 0, ["d"] = new JsonObject { ["obsWebSocketVersion"] = "5.7.6", ["obsStudioVersion"] = "33.0.3", ["rpcVersion"] = 1, ["authentication"] = new JsonObject { ["challenge"] = Challenge, ["salt"] = Salt } } });
                var b = new byte[1 << 20];
                while (true)
                {
                    var n = 0; ValueWebSocketReceiveResult r;
                    do { r = await w.ReceiveAsync(b.AsMemory(n), default); n += r.Count; } while (!r.EndOfMessage && r.MessageType != WebSocketMessageType.Close);
                    if (r.MessageType == WebSocketMessageType.Close) { Byes = (int)(w.CloseStatus ?? 0); return; }
                    var m = JsonNode.Parse(b.AsSpan(0, n))!; var d = m["d"]!;
                    if ((int)m["op"]! == 1)
                    {
                        static string Hash(string x) => Convert.ToBase64String(SHA256.HashData(Encoding.UTF8.GetBytes(x)));
                        if ((string?)d["authentication"] != Hash(Hash(Secret + Salt) + Challenge)) { await w.CloseOutputAsync((WebSocketCloseStatus)4009, "Authentication failed.", default); continue; }
                        await Say(w, new JsonObject { ["op"] = 2, ["d"] = new JsonObject { ["negotiatedRpcVersion"] = 1 } }); continue;
                    }
                    if (Mute) continue;
                    var results = new JsonArray([.. d["requests"]!.AsArray().Select(q => (JsonNode)Do((string)q!["requestType"]!, q["requestData"]))]);
                    await Say(w, new JsonObject { ["op"] = 9, ["d"] = new JsonObject { ["requestId"] = (string)d["requestId"]!, ["results"] = results } });
                }
            }
            catch (Exception e) when (e is WebSocketException or IOException or InvalidOperationException or OperationCanceledException) { }
        }
        public async Task Say(WebSocket w, JsonNode m) { await turn.WaitAsync(); try { await w.SendAsync(Encoding.UTF8.GetBytes(m.ToJsonString()), WebSocketMessageType.Text, true, default); } finally { turn.Release(); } }
        private JsonObject Do(string type, JsonNode? data)
        {
            lock (Asked) if (!type.StartsWith("Get", StringComparison.Ordinal)) Asked.Add(type);
            JsonObject? give = type switch
            {
                "GetSceneList" => new() { ["currentProgramSceneUuid"] = "scene-1", ["currentPreviewSceneUuid"] = null, ["scenes"] = new JsonArray(new JsonObject { ["sceneUuid"] = "scene-2", ["sceneName"] = "쉬는 시간" }, new JsonObject { ["sceneUuid"] = "scene-1", ["sceneName"] = "화면" }) },
                "GetStudioModeEnabled" => new() { ["studioModeEnabled"] = false }, "GetRecordStatus" => new() { ["outputActive"] = Recording, ["outputPaused"] = false, ["outputDuration"] = 0 }, "GetStreamStatus" => new() { ["outputActive"] = false, ["outputDuration"] = 0 },
                "GetSpecialInputs" => new() { ["desktop1"] = "소리", ["desktop2"] = null, ["mic1"] = null }, "GetInputMute" => new() { ["inputMuted"] = false }, "GetSceneItemList" => new() { ["sceneItems"] = new JsonArray() }, "GetProfileParameter" => new() { ["parameterValue"] = null },
                "GetSourceScreenshot" => new() { ["imageData"] = "data:image/jpg;base64," + new string('A', 9000) }, "StartRecord" or "StopRecord" => [], _ => null,
            };
            if (!Stuck && type is ("StartRecord" or "StopRecord")) Recording = type == "StartRecord";
            var r = new JsonObject { ["requestType"] = type, ["requestStatus"] = new JsonObject { ["result"] = give is not null, ["code"] = give is not null ? 100 : 604 } };
            if (give is not null) r["responseData"] = give; return r;
        }
    }

    /// <summary>연동과 그 연동이 보는 파일과 프로세스</summary>
    private sealed class Room : IDisposable
    {
        public readonly string Folder = Directory.CreateTempSubdirectory("deck-obs-").FullName; public readonly ObsLink Link; public readonly Setup Setup; public readonly Vault Vault;
        public volatile string? Run = "1/1"; public string? Path_; public int Cards, Lives, Looks; public string Seen = ""; public Func<(string?, string, bool)?>? Find; public volatile bool Known = true, Asking; public int Checks;
        private readonly Loop loop = new Loop("시험", ApartmentState.MTA, ThreadPriority.Highest).Start();
        public string App => Path.Combine(Folder, "app"); public string Roaming => Path.Combine(Folder, "roaming");
        public Room(bool on = true, int every = 5000)
        {
            Vault = new Vault(Path.Combine(Folder, "ours")); Setup = new Setup(Vault, "시험"); if (on) Setup.Change(s => s with { Linked = ["obs"] });
            Link = new ObsLink(() => [], Setup) { Roaming = Roaming, Every = every, Find = () => { Interlocked.Increment(ref Looks); return Find is { } f ? f() : Run is { } r ? (Path_, r, Asking) : null; }, Known = (door, ours) => { Assert.IsTrue(door > 0 && ours > 0 && door != ours); Interlocked.Increment(ref Checks); return Known; } };
        }
        public void Begin() => On(() => { Link.Begin(new Ears(loop.Post, () => { }, () => { }, () => { }, () => { Cards++; Seen += Link.Card; }, () => { Lives++; Seen += HostWire.Write(Link.Now); })); Link.Watch(true, null); return 0; });
        public void Write(int port, bool enabled = true, string password = Password, string? at = null) { var f = Path.Combine(at ?? Roaming, "obs-studio", "plugin_config", "obs-websocket", "config.json"); Directory.CreateDirectory(Path.GetDirectoryName(f)!); File.WriteAllText(f, new JsonObject { ["server_enabled"] = enabled, ["server_port"] = port, ["auth_required"] = true, ["server_password"] = password }.ToJsonString()); }
        public T On<T>(Func<T> work) { T r = default!; Exception? bad = null; using var done = new ManualResetEventSlim(); loop.Post(() => { try { r = work(); } catch (Exception e) { bad = e; } finally { done.Set(); } }); Assert.IsTrue(done.Wait(5000), "판단하는 스레드가 멈췄다"); return bad is null ? r : throw new InvalidOperationException("판단하는 스레드의 오류", bad); }
        public string State => On(() => Link.Now.Link);
        /// <summary>제때 답하는지는 기계의 시험이 가짜 시계로 본다. 여기서는 다른 시험이 함께 돌아 늦을 수 있다.</summary>
        public Done Press(string name, bool? on) { Done? r = null; var times = 0; using var done = new ManualResetEventSlim(); On(() => { Link.Press(name, new Args(On: on), d => { r = d; times++; done.Set(); }); return 0; }); Assert.IsTrue(done.Wait(Vectors.Ample), "답이 없다"); Assert.AreEqual(1, times); return r!; }
        public string? Shoot(string scene) { string? r = null; using var done = new ManualResetEventSlim(); On(() => { Link.Shoot(scene, x => { r = x; done.Set(); }); return 0; }); Assert.IsTrue(done.Wait(Vectors.Ample), "답이 없다"); return r; }
        public void Dispose() { On(() => { Link.Dispose(); return 0; }); loop.Dispose(); Vault.Dispose(); Directory.Delete(Folder, true); }
    }
    private static bool Until(Func<bool> ok, int ms = Vectors.Ample) { var t = Stopwatch.StartNew(); while (!ok()) { if (t.ElapsedMilliseconds > ms) return false; Thread.Sleep(2); } return true; }

    [TestMethod(DisplayName = "켜기 전에는 OBS에 붙지 않고, 켜면 비밀번호를 읽어 붙고, 끄면 인사하고 끊는다")]
    public void Consent()
    {
        using var fake = new Fake(); using var room = new Room(on: false); room.Write(fake.Port); room.Begin();
        Assert.IsTrue(Until(() => room.Link.Card.State == "off")); Thread.Sleep(300); Assert.AreEqual(0, fake.Comes, "켜지 않았는데 붙었다"); Assert.AreEqual("enable", room.Link.Card.Action); Assert.IsNotNull(room.Link.Card.Steps); Assert.IsFalse(room.Link.Up); Assert.AreEqual("none", room.State);
        Assert.AreEqual(new Done("cancelled", "link_lost"), room.Press("record", true)); Assert.IsNull(room.Shoot("scene-1"));

        var t = Stopwatch.StartNew(); room.Link.Do("enable"); Assert.IsTrue(Until(() => room.Link.Up), room.Link.Card.ToString()); Console.WriteLine($"켜고 이어지기까지 {t.ElapsedMilliseconds} ms");
        Assert.Contains("obs", room.Setup.Now.Linked); Assert.AreEqual(new LinkCard("obs", "OBS Studio", "connected", null, "33.0.3", null, "disable"), room.Link.Card);
        var live = room.On(() => room.Link.Now); Assert.AreEqual("on", live.Link); CollectionAssert.AreEqual(new[] { "화면", "쉬는 시간" }, live.List.Select(c => c.Name).ToArray()); Assert.AreEqual("scene-1", live.Now); Assert.IsFalse(live.Items["record"].On);
        Assert.AreEqual(new Done("done"), room.Press("record", true)); Assert.IsTrue(fake.Recording); Assert.IsTrue(room.On(() => room.Link.Now).Items["record"].On, "결과보다 달라진 모습이 먼저 온다"); Assert.HasCount(1, room.On(() => room.Link.Jobs));
        Assert.AreEqual(9000, room.Shoot("scene-1")?.Length); Assert.AreEqual(("none", null), room.On(() => room.Link.Of(1)));
        lock (fake.Head) { Assert.HasCount(1, fake.Head); Assert.IsFalse(fake.Head[0].Contains("Origin", StringComparison.OrdinalIgnoreCase)); Assert.Contains("obswebsocket.json", fake.Head[0]); }

        room.Link.Do("disable"); Assert.IsTrue(Until(() => fake.Byes != 0)); Assert.AreEqual(1000, fake.Byes); Assert.IsTrue(Until(() => room.State == "none")); Assert.AreEqual("off", room.Link.Card.State); Assert.IsEmpty(room.Setup.Now.Linked); Assert.IsEmpty(room.On(() => room.Link.Jobs)); Assert.IsTrue(fake.Recording, "연동을 끈다고 녹화를 멈추지 않는다");
        // 비밀번호는 어디에도 남지 않는다.
        room.Vault.Dispose(); foreach (var f in Directory.GetFiles(Path.Combine(room.Folder, "ours"), "*", SearchOption.AllDirectories)) Assert.IsFalse(File.ReadAllText(f).Contains("시험-비밀번호"), f);
        Assert.IsFalse(room.Seen.Contains("시험-비밀번호")); Assert.IsFalse(room.Seen.Contains(fake.Port.ToString()));
    }

    [TestMethod(DisplayName = "비밀번호가 다르거나 서버가 꺼져 있으면 그렇다고 하고, 설정을 고치면 이어진다")]
    public void Settings()
    {
        using var fake = new Fake(); using var room = new Room(); room.Write(fake.Port, password: "옛 비밀번호"); room.Begin();
        Assert.IsTrue(Until(() => room.Link.Card is { State: "failed", Steps: not null, Action: "disable" }), room.Link.Card.ToString()); Assert.AreEqual(1, fake.Comes); var wrong = room.Link.Card.Steps; Assert.AreEqual("lost", room.State);
        room.Write(fake.Port, enabled: false); Assert.IsTrue(Until(() => room.Link.Card is { State: "installed", Steps: { } s } && s != wrong)); Assert.AreEqual(1, fake.Comes, "틀린 비밀번호를 다시 보냈다");
        room.Write(fake.Port); Assert.IsTrue(Until(() => room.Link.Up), room.Link.Card.ToString()); Assert.AreEqual(2, fake.Comes);
        // 꺼져 있으면 붙지 않는다. 다시 켜면 곧바로 붙는다.
        room.Run = null; fake.Line!.Abort(); Assert.IsTrue(Until(() => room.State == "lost" && room.On(() => room.Link.Now).Code == "app_closed")); var before = fake.Comes; Thread.Sleep(3300); Assert.AreEqual(before, fake.Comes);
        room.Run = "2/2"; room.Link.Look(); Assert.IsTrue(Until(() => room.Link.Up)); Assert.AreEqual(before + 1, fake.Comes);
    }

    [TestMethod(DisplayName = "들고 다니는 OBS는 자기 폴더의 설정을 읽는다")]
    public void Portable()
    {
        using var ours = new Fake(); using var other = new Fake(); using var room = new Room(); room.Path_ = Path.Combine(room.App, "bin", "64bit", "obs64.exe"); Directory.CreateDirectory(Path.GetDirectoryName(room.Path_)!);
        // 표시가 있으면 사용자의 폴더에 있는 것은 보지 않는다.
        File.WriteAllText(Path.Combine(room.App, "portable_mode.txt"), ""); room.Write(other.Port); room.Write(ours.Port, at: Path.Combine(room.App, "config")); room.Begin();
        Assert.IsTrue(Until(() => room.Link.Up)); Assert.AreEqual((1, 0), (ours.Comes, other.Comes));
        // 표시가 없으면 사용자의 폴더가 먼저고, 거기 없으면 자기 폴더다.
        File.Delete(Path.Combine(room.App, "portable_mode.txt")); room.Run = "2/2"; ours.Line!.Abort(); room.Link.Look(); Assert.IsTrue(Until(() => other.Comes == 1 && room.Link.Up)); Assert.AreEqual(1, ours.Comes);
        Directory.Delete(room.Roaming, true); room.Run = "3/3"; other.Line!.Abort(); room.Link.Look(); Assert.IsTrue(Until(() => ours.Comes == 2 && room.Link.Up)); Assert.AreEqual(1, other.Comes);
    }

    [TestMethod(DisplayName = "OBS가 아닌 것이 무슨 말을 해도 견디고, 놓은 줄의 말은 듣지 않는다")]
    public void Odd()
    {
        using var fake = new Fake(); using var room = new Room(); room.Write(fake.Port); room.Begin(); Assert.IsTrue(Until(() => room.Link.Up)); var line = fake.Line!;
        void Raw(byte[] b, WebSocketMessageType type = WebSocketMessageType.Text, bool end = true) => line.SendAsync(b, type, end, default).Wait();
        foreach (var bad in new[] { "", "x", "[]", "{}", "{\"op\":7}", "{\"op\":\"9\",\"d\":{}}", "{\"op\":9,\"d\":{\"requestId\":\"999\",\"results\":7}}", "{\"op\":5,\"d\":{\"eventType\":7}}", "{\"op\":0,\"d\":{}}", "\ud800", new string('[', 5000) }) Raw(Encoding.UTF8.GetBytes(bad));
        Raw([1, 2, 3], WebSocketMessageType.Binary); Raw("{\"op\":5,"u8.ToArray(), end: false); Raw("\"d\":{\"eventType\":\"SceneNameChanged\"}}"u8.ToArray());
        Thread.Sleep(200); Assert.IsTrue(room.Link.Up); Assert.AreEqual(1, fake.Comes); Assert.AreEqual(new Done("done"), room.Press("record", true));
        // 끝없이 긴 말은 끝까지 듣지 않고 줄을 바꾼다.
        var much = Encoding.UTF8.GetBytes(new string('x', 1 << 20)); try { for (var i = 0; i < 40 && line.State == WebSocketState.Open; i++) Raw(much, end: false); } catch (AggregateException) { }
        Assert.IsTrue(Until(() => fake.Comes == 2 && room.Link.Up)); Assert.AreEqual(new Done("done"), room.Press("record", false));
        // 글자가 아닌 것도 마찬가지다.
        line = fake.Line!; Raw([0xFF, 0xFE]); Assert.IsTrue(Until(() => fake.Comes == 3 && room.Link.Up));
        // 답하지 않는 OBS. 보냈다고만 답하고, 놓으라고 하면 곧 놓는다.
        fake.Mute = true; Assert.AreEqual("sent", room.Press("record", true).State); room.Link.Do("disable"); Assert.IsTrue(Until(() => fake.Byes == 1000 || fake.Line!.State != WebSocketState.Open)); Assert.AreEqual("none", room.State);
    }

    [TestMethod(DisplayName = "문을 두드려도 답이 없거나 다른 프로그램이 있으면 이어졌다고 하지 않는다")]
    public void Stranger()
    {
        using var door = new TcpListener(IPAddress.Loopback, 0); door.Start(); var port = ((IPEndPoint)door.LocalEndpoint).Port; var said = 0;
        _ = Task.Run(async () => { try { while (true) { using var c = await door.AcceptTcpClientAsync(); await c.GetStream().WriteAsync(Interlocked.Increment(ref said) % 2 == 1 ? "HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n"u8.ToArray() : [0, 1, 2, 255]); } } catch (Exception e) when (e is SocketException or ObjectDisposedException or InvalidOperationException or IOException) { } });
        using var room = new Room(); room.Write(port); room.Begin(); Assert.IsTrue(Until(() => Volatile.Read(ref said) >= 2)); Assert.IsFalse(room.Link.Up); Assert.AreEqual("installed", room.Link.Card.State); Assert.AreEqual("lost", room.State); door.Stop();
        // 아무도 없는 문
        using var alone = new Room(); alone.Write(port); alone.Begin(); Thread.Sleep(500); Assert.AreEqual("lost", alone.State); Assert.AreEqual("installed", alone.Link.Card.State);
        // 읽을 수 없는 설정
        using var none = new Room(); none.Begin(); Thread.Sleep(100); Assert.AreEqual("lost", none.State); none.Write(1); File.WriteAllText(Directory.GetFiles(none.Roaming, "*", SearchOption.AllDirectories)[0], new string('9', 1 << 17)); Thread.Sleep(3200); Assert.AreEqual("lost", none.State);
    }

    [TestMethod(DisplayName = "시작하지 못하고 묻는 창이 뜨면 그렇다고 하고, 창이 없으면 되지 않았다고 한다")]
    public void Asks()
    {
        using var fake = new Fake(); using var room = new Room(); room.Write(fake.Port); room.Begin(); Assert.IsTrue(Until(() => room.Link.Up)); fake.Stuck = true;
        room.Asking = true; Assert.AreEqual(new Done("failed", "app_asking"), room.Press("record", true)); Assert.IsFalse(room.On(() => room.Link.Now).Items["record"].On); Assert.IsNull(room.On(() => room.Link.Now).Items["record"].Code);
        room.Asking = false; Assert.AreEqual(new Done("failed", "not_applied"), room.Press("record", true));
        // 창을 닫고 다시 누르면 된다. 떠 있는 창만으로 막지는 않는다.
        fake.Stuck = false; room.Asking = true; Assert.AreEqual(new Done("done"), room.Press("record", true)); Assert.AreEqual(1, fake.Comes);
    }

    [TestMethod(DisplayName = "문에 다른 사람의 프로그램이 있으면 말을 걸지 않는다")]
    public void Owner()
    {
        using var fake = new Fake(); using var room = new Room { Known = false }; room.Write(fake.Port); room.Begin(); Assert.IsTrue(Until(() => Volatile.Read(ref room.Checks) >= 2));
        lock (fake.Head) Assert.IsEmpty(fake.Head, "누구인지 보기 전에 말을 걸었다"); Assert.IsFalse(room.Link.Up); Assert.AreEqual("lost", room.State); Assert.AreEqual("installed", room.Link.Card.State);
        room.Known = true; Assert.IsTrue(Until(() => room.Link.Up), room.Link.Card.ToString());
        // 맞은편을 정말로 알아보는가. 이 시험은 OBS가 아니다. 받아 주기 전에도 안다.
        var door = new TcpListener(IPAddress.Loopback, 0); door.Start(); var port = ((IPEndPoint)door.LocalEndpoint).Port; using var c = new TcpClient(); c.Connect(IPAddress.Loopback, port); var ours = ((IPEndPoint)c.Client.LocalEndPoint!).Port;
        Assert.IsFalse(ObsLink.Theirs(port, ours)); using (door.AcceptTcpClient()) Assert.IsFalse(ObsLink.Theirs(port, ours)); Assert.IsTrue(ObsLink.Theirs(port, port == 1 ? 2 : 1), "누구인지 모르면 막지 않는다"); door.Stop();
    }

    [TestMethod(DisplayName = "꺼진 OBS는 볼 사람이 있는 동안 스스로 다시 살핀다")]
    public void Returns()
    {
        // 앱 목록은 두 번 살피는 사이에 꺼졌다 켜진 것을 모른다. 아무도 알려 주지 않아도 곧 이어진다.
        using var fake = new Fake(); using var room = new Room(every: 150) { Run = null }; room.Write(fake.Port); room.Begin();
        bool Again() { var n = Volatile.Read(ref room.Looks); return Until(() => Volatile.Read(ref room.Looks) > n + 1); }  // 함께 도는 시험에 밀려 늦을 수는 있다.
        int More() { Thread.Sleep(250); var n = Volatile.Read(ref room.Looks); Thread.Sleep(700); return Volatile.Read(ref room.Looks) - n; }
        Assert.IsTrue(Until(() => room.On(() => room.Link.Now).Code == "app_closed")); Assert.IsTrue(Again(), "꺼진 OBS를 다시 살피지 않는다");
        room.Run = "1/1"; Assert.IsTrue(Until(() => room.Link.Up), room.Link.Card.ToString()); Assert.AreEqual(0, More(), "이어져 있는데 살폈다");
        // 진짜 OBS는 끝난다고 하고 줄을 닫은 뒤에도 몇 초 동안 켜져 있다. 그사이에 본 것이 마지막이 아니다.
        fake.Say(fake.Line!, new JsonObject { ["op"] = 5, ["d"] = new JsonObject { ["eventType"] = "ExitStarted", ["eventIntent"] = 1 } }).Wait(); Thread.Sleep(50); fake.Line!.Abort();
        Assert.IsTrue(Until(() => room.On(() => room.Link.Now).Code == "app_closed")); Assert.IsTrue(Again()); Assert.AreEqual(1, fake.Comes, "끝나는 OBS에 다시 붙었다");
        room.Run = "2/2"; Assert.IsTrue(Until(() => room.Link.Up), room.Link.Card.ToString()); Assert.AreEqual(2, fake.Comes);
        // 볼 사람이 없거나 연동을 끄면 그만둔다. 돌아오면 다시 살핀다.
        using var idle = new Room(every: 150) { Run = null }; idle.Begin(); Assert.IsTrue(Until(() => idle.Looks > 2));
        bool Still() { var n = Volatile.Read(ref idle.Looks); return Until(() => Volatile.Read(ref idle.Looks) > n + 1); }
        int Idle() { Thread.Sleep(250); var n = Volatile.Read(ref idle.Looks); Thread.Sleep(700); return Volatile.Read(ref idle.Looks) - n; }
        void Watch(bool on) => idle.On(() => { idle.Link.Watch(on, null); return 0; });
        Watch(false); Assert.AreEqual(0, Idle(), "볼 사람이 없는데 살폈다"); Watch(true); Assert.IsTrue(Still());
        idle.Link.Do("disable"); Assert.AreEqual(0, Idle(), "꺼진 연동이 살폈다"); idle.Link.Do("enable"); Assert.IsTrue(Still());
        // 여러 번 일러도 한 줄로만 기다린다.
        for (var i = 0; i < 20; i++) { Watch(false); Watch(true); } Assert.IsLessThan(7, Idle(), "겹쳐서 살폈다");
    }

    [TestMethod(DisplayName = "살피는 일이 겹쳐도 마지막에 본 것이 남는다")]
    public void Order()
    {
        var gate = new ManualResetEventSlim(true); var n = 0; using var room = new Room { Find = null }; room.Find = () => { var mine = room.Run; if (Interlocked.Increment(ref n) % 3 == 0) Thread.Sleep(3); return mine is null ? null : (null, mine, false); };
        room.Begin(); var dice = new Random(7);
        for (var round = 0; round < 30; round++)
        {
            Parallel.For(0, 8, _ => { room.Run = dice.Next(2) == 0 ? null : "1/1"; room.Link.Look(); }); var last = round % 2 == 0 ? null : "1/1"; room.Run = last; room.Link.Look();
            Assert.IsTrue(Until(() => room.On(() => room.Link.Now).Code == (last is null ? "app_closed" : "observing"), 3000), $"{round} {room.On(() => room.Link.Now).Code}"); Thread.Sleep(12); Assert.AreEqual(last is null ? "app_closed" : "observing", room.On(() => room.Link.Now).Code);
        }
        Assert.IsLessThan(30 * 9 + 2, room.Looks, "밀린 것은 한 번에 한다"); gate.Dispose();
    }
}

/// <summary>켜져 있는 진짜 OBS에 붙어 본다. 장면이 셋 이상 있어야 하고, 짧은 녹화를 한 번 한다. 켠 것은 끝에 모두 되돌린다.</summary>
[TestClass, TestCategory("obs"), DoNotParallelize]
public sealed class ObsRealTests
{
    private static bool Until(Func<bool> ok, int ms = 5000) { var t = Stopwatch.StartNew(); while (!ok()) { if (t.ElapsedMilliseconds > ms) return false; Thread.Sleep(1); } return true; }
    private static string Times(IEnumerable<double> all) { var a = all.Order().ToList(); return $"p50 {a[a.Count / 2]:0.0} · p95 {a[(int)(a.Count * .95)]:0.0} · 최대 {a[^1]:0.0} ms ({a.Count})"; }

    [TestMethod(DisplayName = "OBS의 장면과 녹화를 부린다"), Timeout(120_000)]
    public void Whole()
    {
        if (System.Diagnostics.Process.GetProcessesByName("obs64") is not [{ } obs, ..]) { Assert.Inconclusive("OBS가 꺼져 있다"); return; }
        var folder = Directory.CreateTempSubdirectory("deck-obs-").FullName; using var vault = new Vault(folder); var setup = new Setup(vault, "시험"); using var loop = new Loop("시험", ApartmentState.MTA, ThreadPriority.Highest).Start();
        T On<T>(Func<T> work) { T r = default!; using var done = new ManualResetEventSlim(); loop.Post(() => { r = work(); done.Set(); }); Assert.IsTrue(done.Wait(5000)); return r; }
        using var link = new ObsLink(() => [], setup); FromHost.Live? seen = null; long seenAt = 0; var lives = 0;
        On(() => { link.Begin(new Ears(loop.Post, () => { }, () => { }, () => { }, () => { }, () => { seen = link.Now; seenAt = Stopwatch.GetTimestamp(); lives++; })); link.Watch(true, null); return 0; });
        FromHost.Live Now() => On(() => link.Now); FromHost.Live.Item Item(string name) => Now().Items[name];
        (Done Done, double Ms, long From) Press(string name, string? scene, bool? on) { Done? r = null; long from = 0, to = 0; using var done = new ManualResetEventSlim(); On(() => { from = Stopwatch.GetTimestamp(); link.Press(name, new Args(scene, On: on), d => { to = Stopwatch.GetTimestamp(); r = d; done.Set(); }); return 0; }); Assert.IsTrue(done.Wait(3000), "태블릿이 기다리는 시간 안에 답이 없다: " + name); return (r!, Stopwatch.GetElapsedTime(from, to).TotalMilliseconds, from); }
        void Do(string name, string? scene, bool? on, string state = "done", string? code = null) { var r = Press(name, scene, on); Assert.AreEqual(new Done(state, code), r.Done, $"{name} {scene} {on}"); }

        Assert.IsTrue(Until(() => link.Card.State == "off")); var t = Stopwatch.StartNew(); link.Do("enable"); Assert.IsTrue(Until(() => link.Up), link.Card.ToString()); Console.WriteLine($"켜고 이어지기까지 {t.ElapsedMilliseconds} ms · {link.Card}");
        var first = Now(); Console.WriteLine(string.Join(", ", first.List.Select(c => c.Name))); Assert.IsGreaterThan(2, first.List.Count); Assert.IsNotNull(first.Now); foreach (var (name, item) in first.Items) Console.Write($"{name}={item.On}/{item.Code} "); Console.WriteLine();

        // 장면. OBS는 바꾸기 시작하자마자 답하고, 새 장면은 다시 읽어서 안다.
        List<double> answers = [], shows = [];
        for (var i = 0; i < 24; i++)
        {
            var to = first.List[(i + 1) % 3].Ref; var r = Press("scene", to, true); Assert.AreEqual(new Done("done"), r.Done); answers.Add(r.Ms);
            Assert.IsTrue(Until(() => Now().Now == to)); shows.Add(Stopwatch.GetElapsedTime(r.From, On(() => seenAt)).TotalMilliseconds); Thread.Sleep(360);
        }
        Console.WriteLine($"장면을 누르고 결과까지 {Times(answers)}\n장면을 누르고 새 모습까지 {Times(shows)}");
        // 바뀌는 동안에 이어서 눌러도 마지막에 누른 장면이 나간다.
        for (var i = 0; i < 7; i++) Do("scene", first.List[i % 3].Ref, true); Assert.IsTrue(Until(() => Now().Now == first.List[0].Ref)); Thread.Sleep(500); Assert.AreEqual(first.List[0].Ref, Now().Now);

        // 스튜디오 모드
        Do("studio", null, true); Assert.IsTrue(Item("studio").On); Assert.IsNotNull(Now().Next); Do("scene", first.List[2].Ref, false); Assert.IsTrue(Until(() => Now().Next == first.List[2].Ref)); Assert.AreEqual(first.List[0].Ref, Now().Now);
        Do("transition", null, null); Assert.IsTrue(Until(() => Now().Now == first.List[2].Ref)); Do("scene", first.List[1].Ref, true); Assert.IsTrue(Until(() => Now().Now == first.List[1].Ref)); Do("studio", null, false); Assert.IsFalse(Item("studio").On); Assert.IsNull(Now().Next);

        // 소리. 켜져 있던 것만 끄고 되돌린다.
        if (Item("muteSound").Code is null) { var was = Item("muteSound").On; Do("muteSound", null, !was); Assert.AreEqual(!was, Item("muteSound").On); Do("muteSound", null, was); Assert.AreEqual(was, Item("muteSound").On); }

        // 녹화
        Assert.AreEqual("not_recording", Item("pause").Code); var start = Press("record", null, true); Assert.AreEqual(new Done("done"), start.Done); Console.WriteLine($"녹화를 누르고 시작까지 {start.Ms:0.0} ms"); Assert.IsTrue(Item("record").On);
        Assert.IsTrue(On(() => link.Jobs) is [{ Kind: "record", State: "running" }]); Thread.Sleep(1200);
        // OBS는 멈춤과 이어서가 한 프레임 안에 겹치면 녹화를 다시 흘리지도 끝내지도 못한다(33.0.3에서 되풀이해 확인). 손가락은 그렇게 빠르지 않다. 여기서도 손가락만큼 쉰다.
        if (Item("pause").Code is null) { Do("pause", null, true); Assert.AreEqual("paused", On(() => link.Jobs)[0].State); Thread.Sleep(120); Do("pause", null, false); Assert.AreEqual("running", On(() => link.Jobs)[0].State); Thread.Sleep(120); }
        var stop = Press("record", null, false); Assert.AreEqual(new Done("done"), stop.Done); Console.WriteLine($"녹화를 끝내기까지 {stop.Ms:0.0} ms"); Assert.IsTrue(Until(() => Item("record") is { On: false, Code: null } && On(() => link.Jobs).Count == 0));
        // 켜지지 않은 것
        Assert.AreEqual("replay_off", Item("replaySave").Code); Do("replaySave", null, null, "failed", "replay_off"); Do("chapter", null, null, "failed", "not_recording");

        // 그림
        string? jpg = null; using (var done = new ManualResetEventSlim()) { t.Restart(); On(() => { link.Shoot(first.List[0].Ref, x => { jpg = x; done.Set(); }); return 0; }); Assert.IsTrue(done.Wait(3000)); } Console.WriteLine($"그림 {jpg?.Length.ToString() ?? "없음(한 가지 색)"} · {t.Elapsed.TotalMilliseconds:0.0} ms");
        Do("scene", first.Now, true); Assert.IsTrue(Until(() => Now().Now == first.Now));

        // 쉬는 동안에는 5초마다 한 번만 묻는다. 달라진 것이 없으면 알리지 않는다.
        Thread.Sleep(600); var quiet = On(() => lives); using (var me = System.Diagnostics.Process.GetCurrentProcess()) { var before = me.TotalProcessorTime; Thread.Sleep(5500); me.Refresh(); Console.WriteLine($"쉬는 동안 CPU 한 개의 {(me.TotalProcessorTime - before).TotalMilliseconds / 55:0.00}%"); } Assert.AreEqual(quiet, On(() => lives));
        link.Do("disable"); Assert.IsTrue(Until(() => !link.Up && Now().Link == "none")); Assert.IsFalse(obs.HasExited); vault.Dispose(); Directory.Delete(folder, true);
    }

    /// <summary>연동과 따로 OBS에 직접 묻는 줄. 정말로 무엇이 나가고 있는지 본다.</summary>
    private sealed class Direct : IDisposable
    {
        private readonly ClientWebSocket socket = new(); private int n;
        public Direct()
        {
            var file = Path.Combine(Path.GetDirectoryName(System.Diagnostics.Process.GetProcessesByName("obs64")[0].MainModule!.FileName)!, @"..\..\config\obs-studio\plugin_config\obs-websocket\config.json"); var own = ObsServer.Read(File.ReadAllText(file))!;
            socket.Options.AddSubProtocol("obswebsocket.json"); socket.ConnectAsync(new Uri($"ws://127.0.0.1:{own.Port}"), default).Wait(); var a = Hear()["d"]!["authentication"]!;
            static string Hash(string x) => Convert.ToBase64String(SHA256.HashData(Encoding.UTF8.GetBytes(x)));
            Say(new JsonObject { ["op"] = 1, ["d"] = new JsonObject { ["rpcVersion"] = 1, ["eventSubscriptions"] = 0, ["authentication"] = Hash(Hash(own.Password + (string?)a["salt"]) + (string?)a["challenge"]) } }); Hear();
        }
        private void Say(JsonNode m) => socket.SendAsync(Encoding.UTF8.GetBytes(m.ToJsonString()), WebSocketMessageType.Text, true, default).Wait();
        private JsonNode Hear() { using var all = new MemoryStream(); var b = new byte[1 << 16]; WebSocketReceiveResult r; do { r = socket.ReceiveAsync(new ArraySegment<byte>(b), default).Result; all.Write(b, 0, r.Count); } while (!r.EndOfMessage); return JsonNode.Parse(all.ToArray())!; }
        public JsonNode? Ask(string kind, JsonObject? data = null, params int[] also)
        {
            Say(new JsonObject { ["op"] = 6, ["d"] = new JsonObject { ["requestType"] = kind, ["requestId"] = $"{++n}", ["requestData"] = data } }); var d = Hear()["d"]!; var code = (int)d["requestStatus"]!["code"]!;
            Assert.IsTrue(code == 100 || also.Contains(code), $"{kind} {d["requestStatus"]}"); return d["responseData"];
        }
        public void Dispose() => socket.Dispose();
    }
    private sealed class Rig : IDisposable
    {
        private readonly string folder = Directory.CreateTempSubdirectory("deck-obs-").FullName; private readonly Vault vault; private readonly Loop loop = new Loop("시험", ApartmentState.MTA, ThreadPriority.Highest).Start(); public readonly ObsLink Link;
        public Rig() { vault = new Vault(folder); Link = new ObsLink(() => [], new Setup(vault, "시험")); On(() => { Link.Begin(new Ears(loop.Post, () => { }, () => { }, () => { }, () => { }, () => { })); Link.Watch(true, null); return 0; }); Link.Do("enable"); Assert.IsTrue(Until(() => Link.Up), Link.Card.ToString()); }
        public T On<T>(Func<T> work) { T r = default!; using var done = new ManualResetEventSlim(); loop.Post(() => { r = work(); done.Set(); }); Assert.IsTrue(done.Wait(5000)); return r; }
        public FromHost.Live Now => On(() => Link.Now);
        public Task<Done> Press(string name, string? scene, bool? on) { var t = new TaskCompletionSource<Done>(TaskCreationOptions.RunContinuationsAsynchronously); On(() => { Link.Press(name, new Args(scene, On: on), t.SetResult); return 0; }); return t.Task; }
        public Done Do(string name, string? scene, bool? on) { var t = Press(name, scene, on); Assert.IsTrue(t.Wait(3000), "태블릿이 기다리는 시간 안에 답이 없다"); return t.Result; }
        public void Dispose() { Link.Do("disable"); Until(() => !Link.Up); On(() => { Link.Dispose(); return 0; }); loop.Dispose(); vault.Dispose(); Directory.Delete(folder, true); }
    }

    [TestMethod(DisplayName = "느리게 바뀌는 동안 마구 눌러도 화면에 보이는 장면이 정말로 나가고 있다"), Timeout(120_000)]
    public void Overlap()
    {
        if (System.Diagnostics.Process.GetProcessesByName("obs64") is not [_, ..]) { Assert.Inconclusive("OBS가 꺼져 있다"); return; }
        using var direct = new Direct(); using var rig = new Rig(); var scenes = rig.Now.List.Take(4).ToList(); Assert.HasCount(4, scenes);
        var kinds = direct.Ask("GetSceneTransitionList")!["transitions"]!.AsArray(); string Kind(string kind) => (string)kinds.First(t => (string?)t!["transitionKind"] == kind)!["transitionName"]!; var before = direct.Ask("GetCurrentSceneTransition")!;
        static string Named(int i) => $"덱 시험 {Environment.ProcessId} {i}";   // 지운 것도 OBS가 다 놓을 때까지는 이름이 남는다.
        for (var i = 0; i < 4; i++) direct.Ask("CreateInput", new JsonObject { ["sceneUuid"] = scenes[i].Ref, ["inputName"] = Named(i), ["inputKind"] = "color_source_v3", ["inputSettings"] = new JsonObject { ["color"] = 0xFF000000u | 0x50u << (8 * (i % 3)) }, ["sceneItemEnabled"] = true }, 601);
        int[] Really() => [.. Enumerable.Range(0, 4).Where(i => (bool)direct.Ask("GetSourceActive", new JsonObject { ["sourceName"] = Named(i) })!["videoActive"]!)];
        try
        {
            Assert.AreEqual(new Done("done"), rig.Do("studio", null, true));
            var seed = Environment.TickCount; var dice = new Random(seed); var all = new Dictionary<string, int>(); var slowest = 0.0; var rounds = 0; var sure = 0;
            // 0은 자르기다. 바뀌는 시간이 없어도 OBS의 창이 미리 보기를 바꾸는 것은 그 뒤의 일이다.
            foreach (var ms in new[] { 0, 60, 300, 700, 1300 })
            {
                direct.Ask("SetCurrentSceneTransition", new JsonObject { ["transitionName"] = Kind(ms == 0 ? "cut_transition" : "fade_transition") }); if (ms > 0) direct.Ask("SetCurrentSceneTransitionDuration", new JsonObject { ["transitionDuration"] = ms });
                for (var round = 0; round < (ms == 0 ? 12 : 4); round++, rounds++)
                {
                    var waits = new List<Task<Done>>(); var did = new List<(int What, string To)>(); string? wish = null; var t = Stopwatch.StartNew();
                    for (var k = 0; k < 7; k++)
                    {
                        var to = scenes[dice.Next(4)].Ref; var what = dice.Next(5);
                        waits.Add(what switch { < 3 => rig.Press("scene", to, true), 3 => rig.Press("scene", to, false), _ => rig.Press("transition", null, null) }); did.Add((what, to)); wish = what == 3 ? to : null; Thread.Sleep(dice.Next(2) == 0 ? dice.Next(40) : dice.Next(ms));
                    }
                    var last = t.Elapsed.TotalMilliseconds; Assert.IsTrue(Task.WaitAll([.. waits], 4000), "답이 없는 누름이 있다"); slowest = Math.Max(slowest, t.Elapsed.TotalMilliseconds - last);
                    foreach (var w in waits) { var name = $"{w.Result.State} {w.Result.Code}"; all[name] = all.GetValueOrDefault(name) + 1; Assert.IsTrue(w.Result is { State: "done" } or { State: "cancelled", Code: "working" }, name); }
                    // 다 끝난 뒤: 우리가 보이는 것, OBS가 말하는 것, 정말로 나가는 것이 모두 같다.
                    var settled = Until(() => rig.Now.Items["transition"].Code is null && Really() is [var one] && scenes[one].Ref == rig.Now.Now, ms + 2500); var now = rig.Now; var told = direct.Ask("GetSceneList")!;
                    Assert.IsTrue(settled, $"씨앗 {seed}, {ms} ms {round}번째: 보이는 것 {scenes.FindIndex(s => s.Ref == now.Now)}, 나가는 것 [{string.Join(",", Really())}], OBS의 말 {scenes.FindIndex(s => s.Ref == (string?)told["currentProgramSceneUuid"])}");
                    Assert.AreEqual((string?)told["currentProgramSceneUuid"], now.Now); Assert.IsTrue(Until(() => rig.Now.Next == (string?)direct.Ask("GetSceneList")!["currentPreviewSceneUuid"]));
                    // 마지막으로 내보낸 것이 나가 있다. 고르고 곧바로 누른 전환은 고른 것을 내보낸다.
                    var end = Enumerable.Range(0, 7).LastOrDefault(k => did[k].What != 3 && waits[k].Result.State == "done", -1);
                    if (end >= 0 && (did[end].What < 3 ? did[end].To : end > 0 && did[end - 1].What == 3 && waits[end - 1].Result.State == "done" ? did[end - 1].To : null) is { } air) { Assert.AreEqual(scenes.FindIndex(s => s.Ref == air), Really()[0], $"씨앗 {seed}, {ms} ms {round}번째: {string.Join(" ", did.Select((d, k) => $"{d.What}:{scenes.FindIndex(s => s.Ref == d.To)}:{waits[k].Result.State}"))}"); sure++; }
                    if (wish is not null && waits[^1].Result.State == "done") Assert.IsTrue(Until(() => rig.Now.Next == wish, ms + 1000), $"씨앗 {seed}: 바뀌는 동안 올려 둔 장면이 남지 않았다");
                }
            }
            Console.WriteLine($"씨앗 {seed} · 겹쳐 누르기 {rounds}판(나갈 장면을 아는 것 {sure}판) · {string.Join(", ", all.Select(x => $"{x.Key} {x.Value}"))} · 마지막 누름 뒤 답까지 최대 {slowest:0} ms");
        }
        finally
        {
            Thread.Sleep(1500); rig.Do("studio", null, false); rig.Do("scene", scenes[0].Ref, true); Thread.Sleep(1500);
            for (var i = 0; i < 4; i++) direct.Ask("RemoveInput", new JsonObject { ["inputName"] = Named(i) }, 600);
            direct.Ask("SetCurrentSceneTransition", new JsonObject { ["transitionName"] = (string?)before["transitionName"] }); if ((int?)before["transitionDuration"] is { } was) direct.Ask("SetCurrentSceneTransitionDuration", new JsonObject { ["transitionDuration"] = was });
        }
    }

    [TestMethod(DisplayName = "시작하지 못하고 묻는 창이 뜨면 그렇다고 하고, 닫으면 다시 된다"), Timeout(60_000)]
    public unsafe void Asks()
    {
        if (System.Diagnostics.Process.GetProcessesByName("obs64") is not [{ } obs, ..]) { Assert.Inconclusive("OBS가 꺼져 있다"); return; }
        List<HWND> Windows(bool asks) { var all = new List<HWND>(); PInvoke.EnumWindows((h, unused) => { uint p; _ = PInvoke.GetWindowThreadProcessId(h, &p); if (p == obs.Id && Foreground.ClassOf(h).Contains("QWindowIcon") && PInvoke.GetWindow(h, GET_WINDOW_CMD.GW_OWNER).IsNull != asks && (!asks || PInvoke.IsWindowVisible(h))) all.Add(h); return true; }, default); return all; }
        if (Windows(false) is not [var main]) { Assert.Inconclusive("OBS의 창이 다른 바탕 화면에 있다"); return; }
        using var direct = new Direct(); using var rig = new Rig();
        // 주소가 비어 있으면 OBS는 시작한다고 알린 뒤 곧바로 창을 띄우고, 멈췄다고는 알리지 않는다.
        direct.Ask("SetStreamServiceSettings", new JsonObject { ["streamServiceType"] = "rtmp_custom", ["streamServiceSettings"] = new JsonObject { ["server"] = "", ["key"] = "시험", ["use_auth"] = false } });
        foreach (var how in new[] { SHOW_WINDOW_CMD.SW_RESTORE, SHOW_WINDOW_CMD.SW_MINIMIZE, SHOW_WINDOW_CMD.SW_HIDE })
        {
            PInvoke.ShowWindow(main, how); Thread.Sleep(500); var t = Stopwatch.StartNew(); Assert.AreEqual(new Done("failed", "app_asking"), rig.Do("stream", null, true)); Console.WriteLine($"{how}: {t.ElapsedMilliseconds} ms");
            Assert.IsFalse(rig.Now.Items["stream"].On); Assert.IsNull(rig.Now.Items["stream"].Code, "다시 누를 수 있어야 한다"); Assert.HasCount(1, Windows(true));
            foreach (var h in Windows(true)) PInvoke.PostMessage(h, 0x10, default, default); Assert.IsTrue(Until(() => Windows(true).Count == 0 && PInvoke.IsWindowEnabled(main)));
        }
        PInvoke.ShowWindow(main, SHOW_WINDOW_CMD.SW_RESTORE); Assert.AreEqual(new Done("done"), rig.Do("record", null, true)); Thread.Sleep(300); Assert.AreEqual(new Done("done"), rig.Do("record", null, false));
    }
}
