using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;
using static Deck.Tests.Vectors;

namespace Deck.Tests;

[TestClass]
public sealed partial class VectorTests
{
    [TestMethod(DisplayName = "단축키 표기")]
    public void Chords()
    {
        foreach (var c in Read("chords")["cases"].Objects())
        {
            var os = Os.Of(c.Text("os")); var at = $"{os.Id} {c.Text("text")}";
            var chord = Chord.Parse(c.Text("text"), os);
            Assert.AreEqual(c.Flag("ok"), chord is not null, at);
            Assert.AreEqual(c.Flag("blocked"), chord?.Blocked ?? true, at);
            if (chord is null || chord.Blocked) continue;
            Assert.AreEqual(c.Flag("typing"), chord.Typing, at);
            Assert.AreEqual(c.Flag("ime"), chord.Composing, at);
            CollectionAssert.AreEqual(c["legend"].Names(), chord.Legend.ToList(), at);
            Assert.AreEqual(c.Text("text"), chord.Text, at);
        }
    }

    [TestMethod(DisplayName = "모든 조합의 판정이 표와 같다")]
    public void ChordTable()
    {
        var table = Read("chords")["table"]!; var keys = table["keys"].Names();
        foreach (var r in table["rows"].Objects())
        {
            var os = Os.Of(r.Text("os")); var mods = r.Text("mods")!;
            var got = string.Concat(keys.Select(k => Chord.Parse(mods.Length == 0 ? k : $"{mods}+{k}", os) is not { } c ? "-" : c.Blocked ? "x" : c.Composing ? "i" : c.Typing ? "t" : "c"));
            Assert.AreEqual(r.Text("is"), got, $"{os.Id} {mods}");
        }
    }

    [TestMethod(DisplayName = "바깥에서 온 글은 세 언어가 똑같이 받거나 버린다")]
    public void Texts()
    {
        foreach (var c in Read("json")["cases"].Objects())
        {
            var n = c["nest"] is { } nest ? (int)nest - 1 : 0; var text = c.Text("text") ?? $"{{\"t\":\"beat\",\"x\":{new string('[', n)}{(c.Flag("empty") ? "" : "1")}{new string(']', n)}}}";
            Assert.AreEqual(c.Flag("ok"), HostWire.Read(text, Limits.MessageBytes, out var m) && m is ToHost.Beat, c.Text("name"));
        }
        Assert.IsNull(Usage.Read(new byte[] { (byte)'{', (byte)'"', 0xFF, (byte)'"', (byte)':', (byte)'1', (byte)'}' }, 0)); Assert.IsNull(Usage.Read("""{"result":{"rateLimits":{"claude":{"status":"\ud800"}}}}"""u8.ToArray(), 0));
    }

    [GeneratedRegex(@"(\w+): (\d+),")] private static partial Regex Number();
    [TestMethod(DisplayName = "한계 값은 규약과 같다")]
    public void LimitsMatch()
    {
        var source = File.ReadAllText(Path.Combine(Folder, "protocol.ts"));
        var block = source[(source.IndexOf("export const LIMITS = {", StringComparison.Ordinal) + 23)..]; block = block[..block.IndexOf("} as const", StringComparison.Ordinal)];
        var want = Number().Matches(block).ToDictionary(m => m.Groups[1].Value, m => long.Parse(m.Groups[2].Value));
        var here = typeof(Limits).GetFields().ToDictionary(f => f.Name, f => Convert.ToInt64(f.GetRawConstantValue()));
        // 태블릿만 쓰는 값
        foreach (var only in new[] { "marginMs", "resultMs" }) want.Remove(only);
        here.Remove("Result");
        string Name(string n) => n is "messageBytes" or "helloBytes" or "actionsPerSecond" ? char.ToUpperInvariant(n[0]) + n[1..] : char.ToUpperInvariant(n[0]) + (n.EndsWith("Ms", StringComparison.Ordinal) ? n[1..^2] : n[1..]);
        CollectionAssert.AreEquivalent(want.Select(p => $"{Name(p.Key)}={p.Value}").ToList(), here.Select(p => $"{p.Key}={p.Value}").ToList());
        var live = source[source.IndexOf("export const LIVE_LIMITS = {", StringComparison.Ordinal)..]; live = live[..live.IndexOf("} as const", StringComparison.Ordinal)].Replace("_", "").TrimEnd() + ",";
        CollectionAssert.AreEquivalent(Number().Matches(live).Select(m => $"{Name(m.Groups[1].Value)}={m.Groups[2].Value}").ToList(), typeof(LiveLimits).GetFields().Select(f => $"{f.Name}={f.GetRawConstantValue()}").ToList());
    }

    [TestMethod(DisplayName = "창과 함께 지키는 한계도 규약과 같다")]
    public void HostLimitsMatch()
    {
        var source = File.ReadAllText(Path.Combine(Folder, "host-ui.ts")); var block = source[source.IndexOf("export const HOST_LIMITS = {", StringComparison.Ordinal)..]; block = block[..block.IndexOf("} as const", StringComparison.Ordinal)];
        CollectionAssert.AreEquivalent(Number().Matches(block).Select(m => $"{m.Groups[1].Value}={m.Groups[2].Value}").ToList(), typeof(HostLimits).GetFields().Select(f => $"{f.Name.ToLowerInvariant()}={f.GetRawConstantValue()}").ToList());
    }

    [TestMethod(DisplayName = "에이전트의 사용량")]
    public void Agents()
    {
        var file = Read("agents"); var now = file.Long("now"); var plain = new JsonSerializerOptions(JsonSerializerDefaults.Web) { DefaultIgnoreCondition = System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull };
        foreach (var c in file["cases"].Objects())
        {
            var got = JsonSerializer.SerializeToNode(Usage.Read(System.Text.Encoding.UTF8.GetBytes((string?)c["text"] ?? c["in"]!.ToJsonString()), now), plain);
            Same(c["want"], got, c.Text("name")); Assert.IsFalse($"{got}".Contains("example", StringComparison.Ordinal) || $"{got}".Contains("Some One", StringComparison.Ordinal), c.Text("name"));
        }
        // 글자가 깨져 있어도 넘어지지 않는다.
        foreach (var bad in new byte[][] { [], [0xEF, 0xBB, 0xBF], [(byte)'"', 0xFF, (byte)'"'], "{\"result\":{\"rateLimits\":{\"claude\":{\"status\":\"\\ud800\"},\"\\udfff\":1}}}"u8.ToArray() }) _ = Usage.Read(bad, now);
        Assert.IsNull(Usage.Read(System.Text.Encoding.UTF8.GetBytes(new string('[', 100_000)), now));
        var a = new Agent("claude", 5, [new(300, null, 40, 1000), new(10_080, "M", 7, null)]);
        Assert.AreEqual("Limit { Minutes = 300, Model = , Used = 40, LeftMs = 1 } Limit { Minutes = 10080, Model = M, Used = 7, LeftMs =  }", string.Join(' ', a.After(999).Limits)); Assert.AreEqual(1004, a.After(999).AgeMs);
        Assert.AreEqual(new Agent.Limit(300, null, 0, null), a.After(1000).Limits[0]); Assert.IsNull((a with { AgeMs = null }).After(9).AgeMs);
    }

    [TestMethod(DisplayName = "등록과 인사의 값")]
    public void Pairing()
    {
        var v = Read("pairing"); var spki = v.Text("spki"); var keyHash = v.Text("keyHash"); var key = v.Text("tabletKeyDer");
        Assert.AreEqual(spki, Proof.Hash(Proof.Decode(v.Text("hostSpkiDer"))));
        Assert.AreEqual(keyHash, Proof.Hash(Proof.Decode(key)));
        foreach (var c in v["compare"].Objects())
        {
            Assert.AreEqual(c.Text("commit"), Proof.Commit(spki, keyHash, c.Text("hostNonce")));
            Assert.AreEqual(c.Text("code"), Proof.Code(spki, keyHash, c.Text("tabletNonce"), c.Text("hostNonce")));
        }
        foreach (var s in new[] { "hello", "pair", "pairOpen" }.Select(n => v[n]!))
        {
            var lines = s["lines"].Names().ToArray();
            Assert.IsTrue(Proof.Verify(key, s.Text("proof"), lines), s.ToJsonString());
            for (var i = 0; i < lines.Length; i++) { var other = lines.ToArray(); other[i] += "x"; Assert.IsFalse(Proof.Verify(key, s.Text("proof"), other)); }
            Assert.IsFalse(Proof.Verify(key, "AAAA", lines)); Assert.IsFalse(Proof.Verify(key, "가", lines)); Assert.IsFalse(Proof.Verify("AAAA", s.Text("proof"), lines)); Assert.IsFalse(Proof.Verify(key + "A", s.Text("proof"), lines));
        }
    }

    [TestMethod(DisplayName = "제어 자격")]
    public void Lease()
    {
        var file = Read("lease");
        foreach (var scenario in file["scenarios"].Objects())
        {
            var env = file["defaults"]!.DeepClone().AsObject();
            var sent = new JsonArray(); var n = 0;
            var lease = new HostLease(() => $"n{++n}", () => "J", m => sent.Add(m switch
            {
                FromHost.LeaseChallenge x => new JsonArray("challenge", x.Epoch, x.Nonce),
                FromHost.LeaseRefused x => new JsonArray("refused", x.Epoch, x.Code),
                FromHost.LeaseEnded x => new JsonArray("ended", x.Epoch, x.Code),
                FromHost.LeaseConfirm x => new JsonArray("confirm", x.Epoch, x.Key),
                _ => throw new InvalidOperationException(m.ToString()),
            }));
            void Update() => lease.Update(new HostEnv(env.Flag("paused"), env.Text("screen"), (string?)env["cal"], env.Text("basis"), env.Text("hub"), env.Text("keyboard"), env.Long("gen")));
            Update();
            foreach (var step in scenario["steps"].Objects())
            {
                var at = step.Long("at"); var where = $"{scenario.Text("name")} @{at}";
                sent.Clear();
                if (step["env"] is JsonObject next) { foreach (var (k, v) in next) env[k] = v?.DeepClone(); Update(); }
                if (step["request"] is { } request) lease.Request((int)request[0]!, (string)request[1]!, at);
                if (step["answer"] is { } answer) lease.Answer((int)answer[0]!, (string)answer[1]!, at);
                if (step["release"] is { } release) lease.Release((int)release);
                if (step["confirm"] is { } confirm) lease.Confirm((bool)confirm, at);
                if (step["tick"] is not null) lease.Tick(at);
                if (step["check"] is { } check) Assert.AreEqual(step.Text("is"), lease.Check((int)check[0]!, (string)check[1]!, at) ?? "ok", where);
                Same(step["out"] ?? new JsonArray(), sent, where);
            }
        }
    }

    [TestMethod(DisplayName = "실행 직전의 검사")]
    public void Gate()
    {
        var file = Read("gate");
        foreach (var c in file["cases"].Objects())
        {
            var o = file["base"]!.DeepClone().AsObject();
            if (c["set"] is JsonObject set) foreach (var (path, v) in set) { var p = path.Split('.'); JsonNode to = o; foreach (var k in p[..^1]) to = to[k]!; to[p[^1]] = v?.DeepClone(); }
            var map = new Keymap(Os.Of(o.Text("os")));
            map.Set(o["changed"]!.AsObject().ToDictionary(x => x.Key, x => (string?)x.Value));
            foreach (var (id, k) in o["user"]!.AsObject()) map.User[id] = new UserKey(k!.Text("chord"), id, (string?)k!["ref"]);
            if (o["focus"]!["app"] is JsonObject app) app["name"] = "앱";
            AudioReport Audio()
            {
                if (o["output"] is JsonObject x) { x["name"] = "스피커"; x["kind"] = "speaker"; x["shared"] = true; x["volume"] = 50; x["muted"] = false; }
                if (o["mic"] is JsonObject y) { y["name"] = "마이크"; y["live"] = true; }
                return new AudioReport(o["output"].Deserialize<AudioReport.Endpoint>(Web), "none", [], false, o["mic"].Deserialize<AudioReport.Microphone>(Web));
            }
            var a = c["action"]!.DeepClone().AsObject(); a["t"] = "action"; a["id"] = 1; a["epoch"] = 1; a["nonce"] = "n1";
            Assert.IsTrue(HostWire.Read(a.ToJsonString(), 65536, out var action));
            var now = new Now(o["focus"].Deserialize<Focus>(Web)!, o["input"].Deserialize<Input>(Web)!, o["input"]!["held"].Names(), o["apps"]!.AsObject().ToDictionary(x => x.Key, x => (string)x.Value!), Audio(), o.Int("recent"), o["lives"]!.AsObject().ToDictionary(x => x.Key, x => LiveOf(x.Value!, x.Key)));
            var got = new Gate(map).Judge((ToHost.Action)action!, o.Text("lease") is "ok" ? null : o.Text("lease"), now);
            var name = c.Text("name");
            if (c.Text("is") == "ok") { Assert.IsInstanceOfType<Verdict.Run>(got, name); var run = (Verdict.Run)got; Assert.AreEqual((c.Text("via"), (string?)c["chord"]), (run.Way.ToString().ToLowerInvariant(), run.Chord?.Text), name); }
            else Assert.AreEqual(new Verdict.No(c.Text("is"), (string?)c["key"]), got, name);
        }
    }

    [TestMethod(DisplayName = "공유 장치와 교정")]
    public void UsbDevices()
    {
        var file = Read("usb");
        var nodes = file["nodes"]!.AsObject().ToDictionary(p => p.Key, p => p.Value.Deserialize<UsbNode>(Web)!);
        var groups = file["groups"]!.AsObject().ToDictionary(p => p.Key, p => p.Value.Names());
        List<UsbNode> Tree(JsonNode? names) => [.. names.Names().SelectMany(n => groups.TryGetValue(n, out var g) ? g : [n]).Select(n => nodes[n])];
        Boundary Saved(JsonNode o)
        {
            var only = o["only"].Names();
            Boundary.Device Device(string n) => new(nodes[n].Id, nodes[n].Product, only.Contains(n));
            return new Boundary(o.Text("cal"), o.Text("basis"), [.. o["keyboards"].Names().Select(Device)], [.. o["speakers"].Names().Select(Device)], (string?)o["hub"] is { } hub ? Device(hub) : null);
        }
        List<string> Ids(JsonNode? names) => [.. names.Names().Select(n => nodes[n].Id)];
        foreach (var c in file["cases"].Objects())
        {
            FromHost.CalReport? reported = null; Boundary? stored = null;
            var watch = new UsbWatch((string?)c["saved"] is { } b ? Saved(file["boundaries"]![b]!) : null, r => reported = r, x => stored = x);
            var run = ""; var n = 0;
            foreach (var s in c["steps"].Objects())
            {
                var at = s.Long("at"); var where = $"{c.Text("name")} · {++n}번째({at}ms)";
                reported = null; stored = null;
                var target = (string?)s["run"] ?? run; var before = watch.Usb; var told = false;
                if (s["seen"] is { } seen) told = watch.Seen(Tree(seen), at, Ids(s["again"]).ToHashSet());
                else if (s["begin"] is { } begin) watch.Begin(run = (string)begin!, at);
                else if (s["mark"] is { } mark) watch.Mark(target, (int)mark, at);
                else if (s.ContainsKey("end")) told = watch.End(target, s["end"] is not null, (string?)s["end"] ?? "hub");
                else watch.Tick(at);
                Assert.AreEqual(before != watch.Usb, told, where + " 돌려준 값");
                if (s["changed"] is { } changed) Assert.AreEqual((bool)changed, told, where);
                if (s["usb"] is JsonObject usb) { var got = JsonSerializer.SerializeToNode(watch.Usb, Web)!.AsObject(); foreach (var (k, v) in usb) Same(v, got[k], $"{where} usb.{k}"); }
                if (s.ContainsKey("speaker")) Assert.AreEqual((bool?)s["speaker"], watch.Speaker, where);
                if (s.ContainsKey("wake")) Assert.AreEqual((long?)s["wake"], watch.WakeAt, where + " wake");
                if (s.ContainsKey("report"))
                {
                    if (s["report"] is not JsonObject want) { Assert.IsNull(reported, where + " 보내지 않아야 한다"); }
                    else
                    {
                        Assert.IsNotNull(reported, where + " 보고가 없다"); var r = reported;
                        static JsonArray List(CalCount x) => [x.Hub, x.Keyboard, x.Mouse, x.Speaker, x.Other];
                        JsonNode? Moves()
                        {
                            if (r.Hub is null) return null;
                            var a = new JsonArray(); foreach (var (kind, on) in new[] { ("hub", r.Hub), ("keyboard", r.Keyboard), ("speaker", r.Speaker), ("tablet", r.Tablet) }) if (on == true) a.Add(kind);
                            return a;
                        }
                        foreach (var (k, v) in want) Same(v, k switch { "leg" => r.Leg, "settled" => r.Settled, "gained" => List(r.Gained), "lost" => List(r.Lost), "moves" => Moves(), _ => throw new InvalidOperationException(k) }, $"{where} {k}");
                    }
                }
                if (s.ContainsKey("boundary"))
                {
                    if (s["boundary"] is not JsonObject want) { Assert.IsNull(stored, where + " boundary"); continue; }
                    Assert.IsNotNull(stored, where + " 저장하지 않았다"); var got = stored;
                    foreach (var (k, v) in want) switch (k)
                    {
                        case "cal": Assert.AreEqual((string?)v, got.Cal, where); break;
                        case "basis": Assert.AreEqual((string?)v, got.Basis, where); break;
                        case "hub": Assert.AreEqual((string?)v is { } h ? nodes[h].Id : null, got.Hub?.Id, where); break;
                        case "keyboards": CollectionAssert.AreEqual(Ids(v), got.Keyboards.Select(d => d.Id).ToList(), where); break;
                        case "speakers": CollectionAssert.AreEqual(Ids(v), got.Speakers.Select(d => d.Id).ToList(), where); break;
                        case "only": CollectionAssert.AreEquivalent(Ids(v), new[] { got.Hub }.Concat(got.Keyboards).Concat(got.Speakers).Where(d => d?.Only == true).Select(d => d!.Id).ToList(), where); break;
                        default: throw new InvalidOperationException(k);
                    }
                }
            }
        }
    }
}
