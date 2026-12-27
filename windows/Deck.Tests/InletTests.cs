using System.Diagnostics;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Text.Json.Nodes;
using Deck.Pc;

namespace Deck.Tests;

/// <summary>앱 안의 모듈이 붙는 통로. 이 컴퓨터의 다른 프로그램이 아무 말이나 걸어 와도 견디는지 본다.</summary>
[TestClass]
public sealed class InletTests
{
    private sealed class Ear : IInlaidEar
    {
        public IInlaid Line = null!; public JsonObject Hello = null!; public readonly List<string> Heard = []; public int Closes;
        public void Hear(JsonObject m) { lock (Heard) Heard.Add(m.ToJsonString()); if ((string?)m["t"] == "메아리") Line.Send(new JsonObject { ["t"] = "답", ["n"] = m["n"]?.DeepClone() }); }
        public void Closed() => Interlocked.Increment(ref Closes);
    }
    private sealed class Room : IDisposable
    {
        public readonly string Folder = Directory.CreateTempSubdirectory("deck-").FullName; public readonly Loop Loop = new Loop("시험", ApartmentState.MTA).Start(); public readonly Inlet Inlet; public readonly List<Ear> Ears = []; public bool Refuse;
        public string File => Path.Combine(Folder, "link.json");
        public (int Port, string Key) Card { get { var o = JsonNode.Parse(System.IO.File.ReadAllText(File))!; return ((int)o["port"]!, (string)o["key"]!); } }
        public Room() => Inlet = new Inlet(File, Loop.Post, (line, hello) => { if (Refuse) return null; var e = new Ear { Line = line, Hello = hello }; lock (Ears) Ears.Add(e); return e; });
        public int Count { get { lock (Ears) return Ears.Count; } }
        public void Dispose() { Inlet.Dispose(); Loop.Dispose(); Directory.Delete(Folder, true); }
    }
    private sealed class Caller : IDisposable
    {
        private readonly TcpClient tcp = new(); private readonly StreamReader reader; public readonly NetworkStream Stream;
        public Caller(int port) { tcp.Connect(IPAddress.Loopback, port); tcp.NoDelay = true; Stream = tcp.GetStream(); Stream.ReadTimeout = 8000; reader = new StreamReader(Stream, new UTF8Encoding(false)); }
        public JsonObject? Next() { try { return reader.ReadLine() is { } l ? JsonNode.Parse(l)!.AsObject() : null; } catch (IOException) { return null; } }
        public void Say(string line) { try { Stream.Write(Encoding.UTF8.GetBytes(line + "\n")); } catch (IOException) { } }
        /// <summary>제대로 된 인사. 열쇠가 다르면 거절당한다.</summary>
        public bool Greet(string key, string? proof = null)
        {
            var theirs = (string)Next()!["n"]!; const string Mine = "abcdefghijklmnop";
            Say(new JsonObject { ["t"] = "hello", ["v"] = 1, ["n"] = Mine, ["pid"] = 77, ["proof"] = proof ?? Inlet.Prove(key, "addon", theirs, Mine) }.ToJsonString());
            return Next() is { } ready && (string?)ready["t"] == "ready" && (string?)ready["proof"] == Inlet.Prove(key, "host", Mine, theirs);
        }
        /// <summary>상대가 줄을 끊을 때까지 걸린 시간</summary>
        public long Ends() { var t = Stopwatch.StartNew(); while (Next() is not null) { } return t.ElapsedMilliseconds; }
        public void Dispose() { reader.Dispose(); tcp.Dispose(); }
        public void Reset() { tcp.LingerState = new LingerOption(true, 0); tcp.Dispose(); }
    }
    private static bool Until(Func<bool> ok, int ms = Vectors.Ample) { var t = Stopwatch.StartNew(); while (!ok()) { if (t.ElapsedMilliseconds > ms) return false; Thread.Sleep(2); } return true; }

    [TestMethod(DisplayName = "열쇠를 아는 모듈만 이어지고 끝나면 한 번 알린다")]
    public void Proper()
    {
        using var room = new Room(); var (port, key) = room.Card; Assert.AreEqual(43, key.Length);
        using (var a = new Caller(port))
        {
            Assert.IsTrue(a.Greet(key)); a.Say("{\"t\":\"메아리\",\"n\":1}\n{\"t\":\"메아리\",\"n\":2}"); Assert.AreEqual("{\"t\":\"답\",\"n\":1}", a.Next()!.ToJsonString(new() { Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping })); Assert.AreEqual(2, (int)a.Next()!["n"]!);
            Assert.AreEqual(77, (int)room.Ears[0].Hello["pid"]!); Assert.AreEqual(0, room.Ears[0].Closes);
            // 한 글자씩 나눠 와도 된다.
            foreach (var b in Encoding.UTF8.GetBytes("{\"t\":\"메아리\",\"n\":3}\n")) { a.Stream.WriteByte(b); a.Stream.Flush(); }
            Assert.AreEqual(3, (int)a.Next()!["n"]!);
        }
        Assert.IsTrue(Until(() => room.Ears[0].Closes == 1));
        // 갑자기 사라져도 한 번만 알린다.
        var c = new Caller(port); Assert.IsTrue(c.Greet(key)); c.Reset(); Assert.IsTrue(Until(() => room.Count == 2 && room.Ears[1].Closes == 1));
        // 이쪽에서 끊는다.
        using var d = new Caller(port); Assert.IsTrue(d.Greet(key) && Until(() => room.Count == 3)); room.Ears[2].Line.Close(); d.Ends(); Assert.IsTrue(Until(() => room.Ears[2].Closes == 1));
        // 받지 않기로 한 모듈
        room.Refuse = true; using var e = new Caller(port); Assert.IsTrue(e.Greet(key)); e.Ends(); Assert.AreEqual(3, room.Count); Thread.Sleep(50); Assert.IsTrue(room.Ears.All(x => x.Closes == 1));
    }

    [TestMethod(DisplayName = "열쇠를 모르거나 엉뚱한 말을 하면 앱에 알리지 않고 끊는다")]
    public void Improper()
    {
        using var room = new Room(); var (port, key) = room.Card;
        using (var a = new Caller(port)) Assert.IsFalse(a.Greet(new string('x', 43)));
        using (var a = new Caller(port)) { a.Next(); a.Say("GET / HTTP/1.1"); a.Ends(); }
        using (var a = new Caller(port)) { a.Next(); a.Say("[]"); a.Ends(); }
        using (var a = new Caller(port)) { a.Next(); a.Say("{\"t\":\"hello\",\"n\":7,\"proof\":{}}"); a.Ends(); }
        using (var a = new Caller(port)) { a.Next(); a.Say("{\"t\":\"hello\",\"n\":\"" + new string('n', 70_000) + "\"}"); a.Ends(); }
        // 앞서 들은 증거를 다시 쓸 수 없다. 우리가 보낸 증거를 되돌려 줄 수도 없다.
        using (var a = new Caller(port)) { var theirs = (string)a.Next()!["n"]!; var old = Inlet.Prove(key, "addon", theirs, "abcdefghijklmnop"); using var b = new Caller(port); Assert.IsFalse(b.Greet(key, old)); }
        using (var a = new Caller(port)) { var theirs = (string)a.Next()!["n"]!; a.Say(new JsonObject { ["t"] = "hello", ["n"] = theirs, ["proof"] = Inlet.Prove(key, "host", theirs, theirs) }.ToJsonString()); Assert.IsNull(a.Next()); }
        Assert.AreEqual(0, room.Count);
        // 통과한 뒤에 엉뚱한 말을 해도 끊는다.
        foreach (var bad in new[] { "[1,2]", "{", "null", "\"글\"", "{\"x\":\"" + new string('x', 70_000) + "\"}" })
        {
            var n = room.Count; using var a = new Caller(port); Assert.IsTrue(a.Greet(key) && Until(() => room.Count == n + 1)); a.Say(bad); a.Ends(); Assert.IsTrue(Until(() => room.Ears[n].Closes == 1), bad[..Math.Min(20, bad.Length)]); Assert.IsEmpty(room.Ears[n].Heard);
        }
        // 이름이 두 번 나오는 객체. 읽다가 넘어지지 않는다.
        using (var a = new Caller(port)) { Assert.IsTrue(a.Greet(key)); a.Say("{\"t\":\"a\",\"t\":\"b\"}"); a.Say("{\"t\":\"메아리\",\"n\":9}"); a.Ends(); }
        using var last = new Caller(port); Assert.IsTrue(last.Greet(key), "앞에서 무슨 일이 있었든 제대로 된 모듈은 이어진다");
    }

    [TestMethod(DisplayName = "말없이 서 있는 줄은 3초 뒤에 내보내고, 여럿이 막아서도 다시 열린다")]
    public void Silent()
    {
        using var room = new Room(); var (port, key) = room.Card;
        // 문 앞에는 여덟, 그 뒤에 여덟까지만 선다. 나머지는 운영체제가 되돌려 보내므로 줄을 다 세우는 데 걸린 시간과 첫 줄이 서 있던 시간을 따로 잰다.
        using var first = new Caller(port); var stood = Task.Run(() => { first.Next(); return first.Ends(); });
        var mute = Enumerable.Range(0, 23).Select(_ => { try { return new Caller(port); } catch (SocketException) { return null; } }).OfType<Caller>().ToList();
        Assert.IsTrue(stood.Result is > 2500 and < Vectors.Ample, $"{stood.Result}"); Assert.AreEqual(0, room.Count);
        foreach (var m in mute) m.Dispose();
        Caller? good = null; Assert.IsTrue(Until(() => { try { good?.Dispose(); good = new Caller(port); return good.Greet(key); } catch (Exception e) when (e is SocketException or IOException or NullReferenceException) { return false; } }, 12_000)); good!.Dispose();
    }

    [TestMethod(DisplayName = "열쇠 파일은 끝낼 때 지우고, 뒤에 켜진 프로그램의 것은 남긴다")]
    public void KeyFile()
    {
        var folder = Directory.CreateTempSubdirectory("deck-").FullName; var file = Path.Combine(folder, "link.json");
        try
        {
            var a = new Inlet(file, w => w(), (_, _) => null); var first = File.ReadAllText(file); var b = new Inlet(file, w => w(), (_, _) => null); var second = File.ReadAllText(file); Assert.AreNotEqual(first, second);
            a.Dispose(); Assert.AreEqual(second, File.ReadAllText(file)); b.Dispose(); Assert.IsFalse(File.Exists(file)); b.Dispose();
            File.WriteAllText(file, "예전 것"); using (new Inlet(file, w => w(), (_, _) => null)) Assert.AreNotEqual("예전 것", File.ReadAllText(file));
        }
        finally { Directory.Delete(folder, true); }
    }
}
