using System.Collections.Concurrent;
using System.Runtime.CompilerServices;
using System.Security.Cryptography;
using System.Text.Json;
using System.Text.Json.Nodes;
using static Deck.Tests.Vectors;

namespace Deck.Tests;

[TestClass]
public sealed class TraceTests
{
    private static readonly Lazy<JsonObject> Traces = new(() => Read("host"));
    /// <summary>노드는 부모를 하나만 가진다. 나란히 도는 시험이 서로의 것을 건드리지 않게 복사해 준다.</summary>
    private static List<JsonObject> Runs() { lock (Traces) return [.. Traces.Value["runs"].Objects().Select(r => r.DeepClone().AsObject())]; }
    private static Dictionary<string, JsonNode> Maps() { lock (Traces) return Traces.Value["maps"]!.AsObject().ToDictionary(p => p.Key, p => p.Value!.DeepClone()); }

    private static void Each<T>(IEnumerable<T> all, Func<T, string> name, Action<T> one)
    {
        var failures = new ConcurrentBag<string>(); var n = 0;
        Parallel.ForEach(all, x => { Interlocked.Increment(ref n); try { one(x); } catch (Exception e) { failures.Add($"{name(x)}: {(e is AssertFailedException ? e.Message : e.ToString())}"); } });
        Assert.IsTrue(failures.IsEmpty, $"{n}건 가운데 {failures.Count}건 실패\n{string.Join('\n', failures.Order().Take(8))}");
    }

    [TestMethod(DisplayName = "기준 구현의 기록을 되풀이하면 한 글자까지 같다")]
    public void Replay()
    {
        var maps = Maps(); var steps = 0; var outputs = 0;
        Each(Runs(), r => r.Text("name"), run =>
        {
            var stand = new Stand(run); Same(run["ui"], stand.Whole, "처음 화면");
            var i = 0;
            foreach (var s in run["steps"].Objects())
            {
                var where = $"{i++}번째 {s.Text("do")} {(s.Text("do") is "text" ? s.Text("text")[..Math.Min(100, s.Text("text").Length)] : "")}";
                stand.Step(s.Long("at"), s);
                // 같은 단축키 표는 한 번만 적고 이름으로 가리켰다.
                var want = s["out"]?.DeepClone().AsArray() ?? [];
                foreach (var m in want.Objects().Select(o => o["m"]).OfType<JsonObject>()) if (m.Text("t") == "map") { JsonNode items; lock (maps) items = maps[m.Text("items")].DeepClone(); m["items"] = items; }
                Same(want, stand.Stage.Out, where + " 출력");
                Same(s["ui"], stand.Ui(), where + " 화면");
                Assert.AreEqual((long?)s["wake"], stand.Host.WakeAt, where + " wake");
                Assert.AreEqual((bool?)s["typing"] == true, stand.Host.Typing, where + " typing");
                Assert.AreEqual((bool?)s["watching"] == true, stand.Host.Watching, where + " watching");
                Assert.AreEqual((bool?)s["measuring"] == true, stand.Host.Measuring, where + " measuring");
                Interlocked.Increment(ref steps); Interlocked.Add(ref outputs, want.Count);
            }
        });
        Console.WriteLine($"걸음 {steps} · 출력 {outputs}");
        Assert.IsGreaterThan(9000, steps);
    }

    [TestMethod(DisplayName = "오간 말은 모두 그대로 읽고 그대로 쓴다")]
    public void Messages()
    {
        var file = Read("messages");
        // 컴퓨터가 보내는 말은 쓰기만 한다. 되읽을 때는 빠진 칸을 null로 본다.
        var lenient = new JsonSerializerOptions(JsonSerializerDefaults.Web) { RespectNullableAnnotations = true };
        var kinds = typeof(FromHost).GetNestedTypes().ToDictionary(t => (string)t.GetProperty("T")!.GetValue(RuntimeHelpers.GetUninitializedObject(t))!);
        foreach (var m in file["host"].Objects()) Same(m, JsonNode.Parse(HostWire.Write((FromHost)m.Deserialize(kinds[m.Text("t")], lenient)!)), m.ToJsonString());
        Assert.IsEmpty(kinds.Keys.Except(file["host"].Objects().Select(m => m.Text("t"))));
        var read = new HashSet<Type>();
        foreach (var m in file["tablet"].Objects())
        {
            Assert.IsTrue(HostWire.Read(m.ToJsonString(), Limits.MessageBytes, out var got), m.ToJsonString()); Assert.IsNotNull(got, m.ToJsonString());
            read.Add(got.GetType());
            var again = JsonSerializer.SerializeToNode(got, got.GetType(), new JsonSerializerOptions(JsonSerializerDefaults.Web) { DefaultIgnoreCondition = System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull })!.AsObject();
            again["t"] = m.Text("t"); Same(m, again, m.ToJsonString());
        }
        Assert.IsEmpty(typeof(ToHost).GetNestedTypes().Except(read).Select(t => t.Name));
    }

    [TestMethod(DisplayName = "형식이 다르면 끊고 모르는 종류는 무시한다")]
    public void Malformed()
    {
        foreach (var bad in new[] { "", "{", "[1]", "null", "1", "\"beat\"", "{}", """{"x":1}""", """{"t":{}}""", """{"t":"probe"}""", """{"t":"probe","id":null}""", """{"t":"lease.request","epoch":"가","basis":"auto"}""", """{"t":"lease.request","epoch":99999999999,"basis":"auto"}""",
            """{"t":"lease.request","epoch":1.5,"basis":"auto"}""", """{"t":"shortcut.propose","items":[null]}""", """{"t":"shortcut.propose","items":null}""", """{"t":"action","id":1}""", """{"t":"\ud800"}""", new string('[', 5000), """{"t":"beat"}""" + new string(' ', 65536), """{"t":"beat"} x""" })
            Assert.IsFalse(HostWire.Read(bad, Limits.MessageBytes, out _), bad[..Math.Min(60, bad.Length)]);
        foreach (var other in new[] { """{"t":"later","x":{"y":[1,2]}}""", """{"t":1}""", """{"t":null}""" }) { Assert.IsTrue(HostWire.Read(other, 100, out var m), other); Assert.IsNull(m); }
        Assert.IsTrue(HostWire.Read("""{"t":"beat","new":[1]}""", 100, out var beat)); Assert.AreEqual(new ToHost.Beat(), beat);
        // 크기는 글자 수가 아니라 바이트로 잰다.
        static string Wide(int n) => "{\"t\":\"probe\",\"id\":\"" + new string('가', n) + "\"}";
        Assert.IsTrue(HostWire.Read(Wide(21000), Limits.MessageBytes, out _)); Assert.IsFalse(HostWire.Read(Wide(22000), Limits.MessageBytes, out _));
        Assert.AreEqual("이름", HostWire.Tidy(" \u0007이\u202E름\n ", 24)); Assert.AreEqual("aaa", HostWire.Tidy("aaa😀", 4));
    }

    [TestMethod(DisplayName = "저장한 설정은 빠지거나 모르는 칸이 있어도 읽는다")]
    public void Settings()
    {
        var empty = HostSaved.Read("{}")!;
        Assert.IsEmpty(empty.Tablets); Assert.IsEmpty(empty.Apps); Assert.IsEmpty(empty.Names); Assert.IsEmpty(empty.User); Assert.IsEmpty(empty.Proposals); Assert.IsNull(empty.Boundary);
        var later = HostSaved.Read("""{"tablets":[{"id":"a","name":"A","key":"k","role":"control","new":1}],"apps":{"windows:x":"active"},"user":{"user.a":{"chord":"F5","label":"가"}},"boundary":{"cal":"c","basis":"keyboard","keyboards":[],"speakers":[]},"more":{"a":[]}}""")!;
        Assert.AreEqual(new PairedTablet("a", "A", "k", "control"), later.Tablets.Single()); Assert.AreEqual("active", later.Apps["windows:x"]); Assert.AreEqual(new UserKey("F5", "가"), later.User["user.a"]); Assert.IsNull(later.Boundary!.Hub);
        foreach (var bad in new[] { "", "null", "[]", "{", """{"tablets":null}""", """{"tablets":[null]}""", """{"tablets":[{"id":"a"}]}""", """{"apps":{"a":null}}""", """{"user":{"a":null}}""", """{"boundary":{"cal":"c","basis":"hub","keyboards":[null],"speakers":[]}}""", """{"boundary":{}}""" }) Assert.IsNull(HostSaved.Read(bad), bad);
        // 기준 구현이 저장한 것을 읽어 다시 쓰면 순서까지 그대로다.
        var n = 0;
        foreach (var save in Runs().SelectMany(r => r["steps"].Objects()).SelectMany(s => s["out"].Objects()).Select(o => o["save"]).OfType<JsonObject>())
        {
            var text = HostSaved.Read(save.ToJsonString())!.Write(); Same(save, JsonNode.Parse(text), "저장"); n++;
            foreach (var part in new[] { "apps", "names", "user", "proposals" }) CollectionAssert.AreEqual(save[part]!.AsObject().Select(p => p.Key).ToList(), JsonNode.Parse(text)![part]!.AsObject().Select(p => p.Key).ToList(), part);
        }
        Assert.IsGreaterThan(500, n);
    }

    // ── 엉망인 상대 ──

    /// <summary>글자 하나를 바꾸는 것이 아니라 값의 뜻을 바꾼다. 형식 검사만 지나고 뒤에서 터지는 값을 찾는다.</summary>
    private sealed class Bender(Random r)
    {
        private static readonly string[] Words = [.. ("auto single manual hub keyboard none present absent unknown on_path off_path ready locked asleep keys link host on off lost active excluded blocked available control observe " +
            "waiting saved denied failed sent done cancelled lease_expired hub_left released replaced unpaired pending here speaker headphones blender.move blender.render common.save host.volume user.abc user. open:x * " +
            "Ctrl+Z Alt+F4 Shift Ctrl+ OBJECT EDIT_MESH object mesh object/0/1 windows:blender windows:notes repeat hold tap double ko deck.1 0 -1 full t cal rev items").Split(' '), "|", "/", ".", "\0", "a b"];
        private string Word() => Words[r.Next(Words.Length)];
        public string Text(string text) { var e = JsonNode.Parse(text); for (var n = r.Next(1, 4); n > 0; n--) e = Bend(e); return e?.ToJsonString() ?? "null"; }
        private JsonNode? Bend(JsonNode? e)
        {
            switch (e)
            {
                case JsonObject { Count: > 0 } o when r.Next(12) != 0:
                {
                    var c = o.DeepClone().AsObject(); var k = c.ElementAt(r.Next(c.Count)).Key; var v = c[k];
                    switch (r.Next(12)) { case 0: c.Remove(k); break; case 1: c.Remove(k); c[Word()] = v; break; default: c[k] = Bend(v?.DeepClone()); break; }
                    return c;
                }
                case JsonArray { Count: > 0 } a when r.Next(8) != 0:
                {
                    var c = a.DeepClone().AsArray(); var i = r.Next(c.Count);
                    switch (r.Next(5)) { case 0: c.RemoveAt(i); break; case 1: c.Add(c[i]?.DeepClone()); break; default: c[i] = Bend(c[i]?.DeepClone()); break; }
                    return c;
                }
                case JsonValue v when r.Next(5) != 0:
                    if (v.GetValueKind() == JsonValueKind.String) { var s = (string)v!; return r.Next(6) switch { 0 => "", 1 => new string('가', r.Next(1, 3000)), 2 => new string([.. s.Reverse()]), 3 => s + "\u202E\n", _ => Word() }; }
                    if (v.GetValueKind() is JsonValueKind.True or JsonValueKind.False) return !(bool)v;
                    return r.Next(8) switch { 0 => 0, 1 => -1, 2 => int.MaxValue, 3 => int.MinValue, 4 => long.MaxValue, 5 => long.MinValue, _ => (long)double.Parse(v.ToJsonString()) + r.Next(-3, 4) };
            }
            return r.Next(8) switch { 0 => null, 1 => 0, 2 => "", 3 => true, 4 => new JsonObject(), 5 => new JsonArray(), 6 => 1e300, _ => "x" };
        }
    }

    /// <summary>실행하는 순간마다 자격과 조합을 따로 확인한다.</summary>
    private static void Guard(Stand stand)
    {
        stand.Stage.Spied = (how, a) =>
        {
            var tablet = stand.Host.Controller; Assert.IsNotNull(tablet, "제어 태블릿 없이 실행했다: " + a);
            var lease = stand.Host.LeaseOf(tablet.Id); Assert.IsNotNull(lease?.Holding, "자격 없이 실행했다: " + a);
            var hub = stand.Host.Usb.Usb.Hub; Assert.IsFalse(lease.Holding == "auto" && stand.Host.Usb.Boundary?.Basis == "hub" && hub != "present", "허브가 없는데 실행했다: " + a);
            Assert.AreEqual("ready", stand.Stage.State.Text("screen")); Assert.IsFalse(stand.Host.Paused);
            if (how.Chord is { } c) Assert.IsFalse(Chord.Parse(c.Text, Os.Of(stand.Stage.Card.Os))!.Blocked, "막아야 할 조합 " + c.Text);
        };
    }

    /// <summary>규약대로 등록하고 자격을 이어 가며 명령을 보내는 태블릿. 말하기 직전에 가끔 값을 비튼다.</summary>
    private sealed class Rival(Stand stand, JsonObject run, Random r, ECDsa key)
    {
        private readonly Bender bender = new(r);
        private readonly string card = run["card"]!.Text("id"), spki = run.Text("spki"), os = run["card"]!.Text("os"), pub = Proof.Encode(key.ExportSubjectPublicKeyInfo());
        private int line = 5000, epoch, last, step; private string? token, nonce; private bool open, up, held; private (int Epoch, string Nonce)? asked, grant; private string run_ = "";
        private JsonObject? focus, audio; private readonly Dictionary<int, JsonObject> maps = [];
        public int Bent, Ran;

        /// <summary>방금 나온 출력에서 내게 온 것을 읽는다.</summary>
        public void Hear()
        {
            foreach (var o in stand.Stage.Out.Objects())
            {
                if (o.ContainsKey("run")) Ran++;
                if ((int?)o["close"] == line) open = up = held = false;
                if ((int?)o["to"] != line) continue;
                var m = o["m"]!.AsObject();
                switch (m.Text("t"))
                {
                    case "challenge": nonce = m.Text("nonce"); break;
                    case "paired": token = null; break;
                    case "welcome": up = true; epoch = Math.Max(epoch, m.Int("epoch")); maps.Clear(); break;
                    case "context": if (m["focus"] is JsonObject f) focus = f; if (m["audio"] is JsonObject a) audio = a; break;
                    case "map": maps[m.Int("rev")] = m["items"]!.AsObject(); break;
                    case "lease.challenge": asked = (m.Int("epoch"), m.Text("nonce")); held = true; break;
                    case "lease.confirm": held = true; break;
                    case "lease.refused" or "lease.ended": held = false; asked = grant = null; break;
                }
            }
        }
        private void Say(JsonObject m, int odds = 5)
        {
            var text = m.ToJsonString();
            if (r.Next(odds) == 0) { text = bender.Text(text); Bent++; }
            stand.Step(stand.Stage.At, new JsonObject { ["do"] = "text", ["id"] = line, ["text"] = text }); Hear();
        }
        private string Pick(params string[] of) => of[r.Next(of.Length)];
        private JsonArray V => [1, 0];

        public void Turn()
        {
            if (!open)
            {
                if (stand.Host.Saved.Tablets.All(t => t.Id != "rival" || t.Role != "control") && token is null)
                {
                    foreach (var t in stand.Host.Saved.Tablets.ToList()) stand.Host.Remove(t.Id);
                    var link = stand.Host.OpenPairing(); token = link[(link.IndexOf("&t=", StringComparison.Ordinal) + 3)..];
                }
                line++; open = true; up = held = false; asked = grant = null; last = 0;
                stand.Step(stand.Stage.At, new JsonObject { ["do"] = "connect", ["id"] = line }); Hear();
                if (token is { } t2) { if (!stand.Host.PairingOpen) { token = null; return; } Say(new() { ["t"] = "pair", ["v"] = V, ["tablet"] = "rival", ["name"] = "맞수", ["app"] = "1.0.0", ["key"] = pub, ["token"] = t2, ["proof"] = Sign(key, "deck.1 pair", card, "rival", nonce!, spki, t2) }, 25); }
                else Say(new() { ["t"] = "hello", ["v"] = V, ["tablet"] = "rival", ["name"] = "맞수", ["app"] = "1.0.0", ["proof"] = Sign(key, "deck.1 hello", card, "rival", nonce!, spki) }, 25);
                return;
            }
            if (!up) { stand.Step(stand.Stage.At, new JsonObject { ["do"] = "closed", ["id"] = line }); open = false; return; }
            if (asked is { } a) { grant = a; asked = null; Say(new() { ["t"] = "lease.answer", ["epoch"] = a.Epoch, ["nonce"] = a.Nonce }); return; }
            if (!held) { Say(new() { ["t"] = "lease.request", ["epoch"] = ++epoch, ["basis"] = Pick("auto", "single", "single", "manual") }); return; }
            switch (r.Next(20))
            {
                case 0: Say(new() { ["t"] = "resync" }); break;
                case 1: Say(new() { ["t"] = "probe", ["id"] = "p" }); break;
                case 2: Say(new() { ["t"] = "app.set", ["ref"] = Pick($"{os}:blender", $"{os}:notes"), ["state"] = Pick("active", "active", "excluded", "blocked", "available") }); break;
                case 3: Say(new() { ["t"] = "record", ["req"] = 3, ["ref"] = null, ["label"] = "새 키" }); break;
                case 4: Say(new() { ["t"] = "want", ["metrics"] = r.Next(2) == 0, ["activity"] = true }); break;
                case 5: Say(new() { ["t"] = "cal.begin", ["run"] = run_ = $"run-{++step}" }); break;
                case 6: Say(new() { ["t"] = "cal.mark", ["run"] = run_, ["leg"] = r.Next(4) }); break;
                case 7: Say(new() { ["t"] = "cal.end", ["run"] = run_, ["accept"] = r.Next(3) > 0, ["basis"] = Pick("hub", "keyboard") }); break;
                case 8: Say(new() { ["t"] = "shortcut.propose", ["items"] = new JsonArray(new JsonObject { ["action"] = "user.imported", ["ref"] = null, ["chord"] = "Shift+F5", ["label"] = "가" }) }); break;
                case 9: Say(new() { ["t"] = "beat" }); break;
                case 10: Say(new() { ["t"] = "icon.get", ["ref"] = $"{os}:blender" }); break;
                default:
                    var rev = focus?.Int("map") ?? 0; var items = maps.GetValueOrDefault(rev); var o = audio?["output"];
                    var name = r.Next(3) > 0 && items is { Count: > 0 } ? items.ElementAt(r.Next(items.Count)).Key : Pick("host.volume", "host.mute", "host.output.open", "host.open", "user.imported");
                    Say(new()
                    {
                        ["t"] = "action", ["id"] = ++last, ["epoch"] = grant?.Epoch ?? 0, ["nonce"] = grant?.Nonce ?? "none", ["action"] = name, ["focus"] = focus?.Long("epoch"), ["mode"] = focus?.Long("modeEpoch"), ["map"] = rev,
                        ["args"] = name switch { "host.volume" => new JsonObject { ["ref"] = o?["ref"]?.DeepClone(), ["gen"] = o?["gen"]?.DeepClone(), ["value"] = 30 }, "host.mute" => new JsonObject { ["ref"] = o?["ref"]?.DeepClone(), ["gen"] = o?["gen"]?.DeepClone(), ["on"] = true }, "host.open" => new JsonObject { ["ref"] = $"{os}:blender" }, _ => null },
                    });
                    break;
            }
        }
    }

    [TestMethod(DisplayName = "엉망인 태블릿의 말에 멈추지 않고 자격 없이 실행하지 않는다")]
    public void Hostile()
    {
        var bent = 0; var ran = 0;
        Each(Runs().SelectMany(r => Enumerable.Range(1, 6).Select(seed => (Run: r, Seed: seed))), x => $"{x.Run.Text("name")} 씨앗 {x.Seed}", x =>
        {
            JsonObject run; lock (x.Run) run = x.Run.DeepClone().AsObject();
            var r = new Random(x.Seed * 7919 + run.Text("name").GetHashCode(StringComparison.Ordinal) % 1000); var stand = new Stand(run); Guard(stand);
            using var key = ECDsa.Create(ECCurve.NamedCurves.nistP256); var rival = new Rival(stand, run, r, key);
            // 운영체제와 사용자의 일은 기록 그대로, 태블릿의 말만 새로 지어낸다.
            foreach (var s in run["steps"].Objects())
            {
                var what = s.Text("do");
                if (what == "shutdown" || what == "done" && stand.Stage.Waiting.Count == 0) continue;
                if (what is "connect" or "text" or "closed") { stand.Stage.At = s.Long("at"); stand.Stage.Out.Clear(); stand.Host.Tick(); rival.Hear(); rival.Turn(); if (r.Next(2) == 0) rival.Turn(); }
                else { stand.Step(s.Long("at"), s); rival.Hear(); }
                stand.Ui(); Assert.IsTrue(stand.Host.WakeAt is null or > 0);
            }
            Heal(stand, run); Interlocked.Add(ref bent, rival.Bent); Interlocked.Add(ref ran, rival.Ran);
        });
        Console.WriteLine($"비튼 말 {bent} · 실행 {ran}");
        Assert.IsGreaterThan(5000, bent); Assert.IsGreaterThan(1000, ran);
    }

    private static void Heal(Stand stand, JsonObject run)
    {
        using var key = ECDsa.Create(ECCurve.NamedCurves.nistP256); var pub = Proof.Encode(key.ExportSubjectPublicKeyInfo());
        var host = stand.Host; var stage = stand.Stage; var id = run["card"]!.Text("id"); var spki = run.Text("spki"); var last = 1000;
        host.Shutdown("shutdown");
        foreach (var (k, v) in new Dictionary<string, JsonNode?> { ["screen"] = "ready", ["held"] = new JsonArray(), ["fault"] = null, ["slow"] = false, ["input"] = new JsonObject { ["text"] = false, ["ime"] = false, ["lock"] = null } }) stage.State[k] = v;
        host.Pause(false); host.Changed();
        foreach (var t in host.Saved.Tablets.ToList()) host.Remove(t.Id);
        List<JsonObject> Say(int n, string text) { stage.Out.Clear(); stand.Sessions[n].Text(text); return [.. stage.Out.Objects().Where(o => (int?)o["to"] == n).Select(o => o["m"]!.AsObject())]; }
        (int, string) Open() { stage.Out.Clear(); stand.Step(stage.At + 1, new JsonObject { ["do"] = "connect", ["id"] = ++last }); return (last, stage.Out[^1]!["m"]!.Text("nonce")); }
        var link = host.OpenPairing(); var token = link[(link.IndexOf("&t=", StringComparison.Ordinal) + 3)..];
        var (n, nonce) = Open();
        var paired = Say(n, new JsonObject { ["t"] = "pair", ["v"] = new JsonArray(1, 0), ["tablet"] = "tablet-new", ["name"] = "새 태블릿", ["app"] = "1.0.0", ["key"] = pub, ["token"] = token, ["proof"] = Sign(key, "deck.1 pair", id, "tablet-new", nonce, spki, token) }.ToJsonString());
        Assert.AreEqual("paired", paired.Single().Text("t"));
        (n, nonce) = Open();
        var hello = Say(n, new JsonObject { ["t"] = "hello", ["v"] = new JsonArray(1, 0), ["tablet"] = "tablet-new", ["name"] = "새 태블릿", ["app"] = "1.0.0", ["proof"] = Sign(key, "deck.1 hello", id, "tablet-new", nonce, spki) }.ToJsonString());
        Assert.AreEqual("welcome", hello[0].Text("t")); Assert.AreEqual("control", hello[0].Text("role"));
        Assert.IsFalse(host.WatchSessions, "등록만으로 다른 PC의 소리 세션을 읽었다");
        var asked = Say(n, """{"t":"lease.request","epoch":7,"basis":"single"}""").Single(m => m.Text("t").StartsWith("lease", StringComparison.Ordinal));
        if (asked.Text("t") == "lease.refused") { Assert.AreEqual("hub_left", asked.Text("code"), asked.ToJsonString()); return; }
        Say(n, new JsonObject { ["t"] = "lease.answer", ["epoch"] = 7, ["nonce"] = asked.Text("nonce") }.ToJsonString());
        var focus = hello.Last(m => m.Text("t") == "context")["focus"]!;
        var result = Say(n, new JsonObject { ["t"] = "action", ["id"] = 1, ["epoch"] = 7, ["nonce"] = asked.Text("nonce"), ["action"] = "host.output.open" }.ToJsonString());
        Assert.AreEqual("done", result.Last(m => m.Text("t") == "result").Text("state"), focus.ToJsonString());
        Assert.IsTrue(host.WatchSessions);
        Say(n, """{"t":"lease.release","epoch":7}""");
        Assert.IsFalse(host.WatchSessions, "제어가 끝난 PC의 소리 세션을 계속 읽는다");
    }

    [TestMethod(DisplayName = "손으로 고친 설정으로도 켜지고 등록할 수 있다")]
    public void Edited()
    {
        var saves = Runs().Select(r => (Run: r, Save: r["steps"].Objects().SelectMany(s => s["out"].Objects()).Select(o => o["save"]).OfType<JsonObject>().Last())).ToList();
        var booted = 0;
        Each(saves.SelectMany(s => Enumerable.Range(1, 40).Select(seed => (s.Run, s.Save, Seed: seed))), x => $"{x.Run.Text("name")} 씨앗 {x.Seed}", x =>
        {
            JsonObject run; string text; lock (x.Run) { run = new JsonObject(x.Run.Where(p => p.Key != "steps").Select(p => KeyValuePair.Create(p.Key, p.Value?.DeepClone()))); text = x.Save.ToJsonString(); }
            var bender = new Bender(new Random(x.Seed * 104729)); HostSaved? saved = null;
            while (saved is null) saved = HostSaved.Read(bender.Text(text));
            var stand = new Stand(run, saved); Guard(stand);
            foreach (var ms in new[] { 10, 800, 5000 }) stand.Step(stand.Stage.At + ms, new JsonObject { ["do"] = "tick" });
            stand.Host.Changed(); Heal(stand, run); Interlocked.Increment(ref booted);
        });
        Console.WriteLine($"고친 설정으로 켠 횟수 {booted}");
    }
}
