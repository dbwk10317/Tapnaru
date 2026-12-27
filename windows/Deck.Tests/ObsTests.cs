using System.Text.Json;
using System.Text.Json.Nodes;
using static Deck.Tests.Vectors;

namespace Deck.Tests;

[TestClass]
public sealed class ObsTests
{
    /// <summary>기계가 한 말을 기록과 같은 모양으로 적는다.</summary>
    private sealed class Echo : Obs.IOut
    {
        public readonly JsonArray Out = [];
        public Obs Machine = null!;
        public long At;
        public void Say(string what, params (string Name, JsonNode? Value)[] more) { var o = new JsonObject { ["do"] = what }; foreach (var (name, value) in more) if (value is not null) o[name] = value; Out.Add(o); }
        public void Read() => Say("read");
        public void Dial(int port) => Say("dial", ("port", port));
        public void Send(string text) => Say("send", ("text", JsonNode.Parse(text)));
        public void Hang() => Say("hang");
        public void Look() => Say("look");
        public void Live(FromHost.Live live) { var o = JsonNode.Parse(HostWire.Write(live))!.AsObject(); Assert.AreEqual("live", o.Text("t")); o.Remove("t"); Say("live", ("live", o)); }
        public void Jobs() => Say("jobs", ("jobs", new JsonArray([.. Machine.Jobs(At).Select(j => { var o = JsonSerializer.SerializeToNode(j, Web)!.AsObject(); foreach (var k in o.Where(p => p.Value is null).Select(p => p.Key).ToList()) o.Remove(k); return (JsonNode)o; })])));
        public void Card() { var c = Machine.Card; Say("card", ("state", c.State), ("steps", c.Steps), ("version", c.Version)); }
    }

    [TestMethod(DisplayName = "OBS와 나누는 말의 기록을 되풀이하면 똑같이 말한다")]
    public void Replay()
    {
        var file = Read("obs"); var texts = file["texts"]!.AsObject().ToDictionary(p => p.Key, p => (string)p.Value!); var steps = 0;
        string Whole(JsonObject o) => texts[o.Text("text")] is var t && (string?)o["id"] is { } id ? t.Replace("\"requestId\":\"#\"", $"\"requestId\":\"{id}\"") : t;
        foreach (var run in file["runs"].Objects())
        {
            var echo = new Echo(); var obs = new Obs(echo); echo.Machine = obs; var i = 0;
            foreach (var s in run["steps"].Objects())
            {
                var where = $"{run.Text("name")} {i++}번째 {s.Text("do")} {(s.Long("at"))}"; var at = echo.At = s.Long("at"); echo.Out.Clear(); var nth = (int?)s["nth"];
                switch (s.Text("do"))
                {
                    case "config": obs.Config(s["server"] is JsonObject c ? new ObsServer(c.Flag("enabled"), c.Int("port"), (string?)c["password"]) : null, at); break;
                    case "opened": obs.Opened(at); break;
                    case "closed": obs.Closed((int?)s["code"], at); break;
                    case "heard": obs.Heard(Whole(s), at); break;
                    case "app": obs.App(s.Flag("installed"), (string?)s["version"], (string?)s["run"], s.Flag("asking"), at); break;
                    case "enable": obs.Enable(s.Flag("on"), at); break;
                    case "want": obs.Want(s.Flag("on"), at); break;
                    case "press": obs.Do(s.Text("name"), new Args((string?)s["ref"], On: (bool?)s["on"]), at, d => echo.Say("done", ("nth", nth), ("state", d.State), ("code", d.Code))); break;
                    case "shot": obs.Shoot(s.Text("ref"), at, jpg => echo.Say("shot", ("nth", nth), ("size", jpg?.Length))); break;
                    case "tick": obs.Tick(at); break;
                    case var other: throw new InvalidOperationException(other);
                }
                var want = s["out"]?.DeepClone().AsArray() ?? [];
                foreach (var o in want.Objects()) { if (o.ContainsKey("text")) { o["text"] = JsonNode.Parse(Whole(o)); o.Remove("id"); } if (o.ContainsKey("live")) o["live"] = JsonNode.Parse(texts[o.Text("live")]); }
                Same(want, echo.Out, where); Assert.AreEqual((long?)s["wake"], obs.WakeAt, where + " wake"); steps++;
            }
        }
        Console.WriteLine($"OBS 걸음 {steps}"); Assert.IsGreaterThan(4000, steps);
    }

    [TestMethod(DisplayName = "OBS의 설정 파일을 읽고 비밀번호는 글로 나오지 않는다")]
    public void Server()
    {
        Assert.AreEqual(new ObsServer(true, 4455, "비밀"), ObsServer.Read("""{"alerts_enabled":false,"auth_required":true,"first_load":false,"server_enabled":true,"server_password":"비밀","server_port":4455}"""));
        Assert.AreEqual(new ObsServer(true, 4460, null), ObsServer.Read("""{"auth_required":false,"server_enabled":true,"server_password":"x","server_port":4460}"""));
        Assert.AreEqual(new ObsServer(false, 4455, ""), ObsServer.Read("{}")); Assert.AreEqual(new ObsServer(false, 4455, ""), ObsServer.Read("""{"server_enabled":"yes","server_port":-1,"server_password":7}"""));
        foreach (var bad in new[] { "", "[]", "{", "{\"server_port\":01}", "null" }) Assert.IsNull(ObsServer.Read(bad), bad);
        Assert.DoesNotContain("비밀", new ObsServer(true, 1, "비밀").ToString()); Assert.DoesNotContain("비밀", $"{new ObsServer(true, 1, "비밀")}");
    }
}
