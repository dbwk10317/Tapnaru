using System.Text.Json;
using System.Text.Json.Nodes;
using static Deck.Tests.Vectors;

namespace Deck.Tests;

/// <summary>기록 속의 운영체제. 상태는 JSON 하나이고 set으로만 바뀐다. android/host의 HostTrace.kt와 한 줄씩 같다.</summary>
internal sealed class Stage(HostCard card, JsonObject state) : IMachine
{
    public long At;
    public JsonObject State = state;
    public readonly JsonArray Out = [];
    public Ask? Asking;
    /// <summary>실행하기 직전에 부른다. 무엇을 믿고 실행하는지 시험이 들여다본다.</summary>
    public Action<Verdict.Run, ToHost.Action>? Spied;
    public readonly Queue<Action<Done>> Waiting = [];
    private int count;

    public HostCard Card => card;
    public long Now() => At;
    public long Wall() => 1_750_000_000_000 + At;
    public string Lang() => State.Text("lang");
    public string Network() => State.Text("network");
    public string Random() => $"r{++count}-xxxxxxxxxxxx";
    public IReadOnlyList<string> Addresses() => State["addresses"].Names();
    public IReadOnlyList<string> Features() => State["features"].Names();
    public IReadOnlyList<UsbNode> Devices() => State["devices"].Deserialize<List<UsbNode>>(Web)!;
    public string Screen() => State.Text("screen");
    public Front? Front() => State["front"] is not JsonObject f ? null : new Front(f.Text("window"), f.Text("ref"), f.Text("name"), (string?)f["pack"], (string?)f["link"] ?? "none", (string?)f["mode"]) { Root = (string?)f["root"] ?? f.Text("window") };
    public Input Input(bool exact) { if (exact) Out.Add(new JsonObject { ["exact"] = true }); return State["input"].Deserialize<Input>(Web)!; }
    public IReadOnlyList<string> Held() => State["held"].Names();
    public Heard Audio() { var a = State["audio"]!; return new Heard(a["report"].Deserialize<AudioReport>(Web)!, (string?)a["node"], a["nodes"].Names().ToHashSet()); }
    public IReadOnlyList<Seen> Apps() => [.. State["apps"].Objects().Select(a => new Seen(a.Text("ref"), a.Text("name"), (string?)a["pack"], (bool?)a["running"] == true, (bool?)a["icon"] == true, (string?)a["link"]))];
    public string? Icon(string app) => Apps().Any(a => a.Ref == app && a.Icon) ? "aWNvbg==" : null;
    /// <summary>찍고 있는 장면. picture 걸음이 순서대로 마친다.</summary>
    public readonly Queue<Action<string?>> Shooting = [];
    public void Shot(string pack, string item, Action<string?> done) { Out.Add(new JsonObject { ["shot"] = new JsonObject { ["pack"] = pack, ["ref"] = item } }); Shooting.Enqueue(done); }
    public Metrics? Metrics() => State["metrics"].Deserialize<Metrics>(Web);
    public void Execute(Verdict.Run how, ToHost.Action a, Action<Done> done)
    {
        Spied?.Invoke(how, a);
        var run = new JsonObject { ["via"] = how.Way.ToString().ToLowerInvariant() };
        if (how.Chord is { } c) run["chord"] = c.Text;
        run["action"] = a.Name;
        if (a.Args is { } args) run["args"] = JsonSerializer.SerializeToNode(args, Json.Wire.Args);
        Out.Add(new JsonObject { ["run"] = run });
        var fault = (string?)State["fault"];
        if (fault is null && how.Way == Way.Link && State.Flag("slow")) Waiting.Enqueue(done);
        else done(fault is not null ? new Done("failed", fault) : new Done(how.Way == Way.Keys ? "sent" : "done"));
    }
    public void Ask(Ask? what)
    {
        Asking = what;
        Out.Add(new JsonObject { ["ask"] = what switch
        {
            Ask.Confirm x => new JsonObject { ["kind"] = "confirm", ["tablet"] = x.Tablet, ["key"] = x.Key },
            Ask.Record x => new JsonObject { ["kind"] = "record", ["app"] = x.App, ["label"] = x.Label },
            Ask.Compare x => new JsonObject { ["kind"] = "compare", ["tablet"] = x.Tablet, ["code"] = x.Code },
            _ => null,
        } });
    }
}

/// <summary>기록 하나를 되풀이한다. 한 걸음은 입력 하나와 그 출력이다.</summary>
internal sealed class Stand
{
    public readonly Stage Stage;
    public readonly Host Host;
    public readonly HostScreen Screen;
    public readonly JsonObject Whole;
    public readonly Dictionary<int, Host.Session> Sessions = [];
    public HostSaved Saved;
    private readonly Dictionary<string, JsonNode> logged = [];

    private sealed class Line(Stage stage, int id) : ISocket
    {
        public void Send(string text) => stage.Out.Add(new JsonObject { ["to"] = id, ["m"] = JsonNode.Parse(text) });
        public void Close() => stage.Out.Add(new JsonObject { ["close"] = id });
    }

    public Stand(JsonObject head, HostSaved? saved = null)
    {
        Stage = new Stage(head["card"].Deserialize<HostCard>(Web)!, head["state"]!.DeepClone().AsObject()) { At = head.Long("at") };
        Saved = saved ?? head["saved"].Deserialize(Json.Wire.HostSaved)!;
        Host = new Host(Stage, head.Text("spki"), Saved, s => { Saved = s; Stage.Out.Add(new JsonObject { ["save"] = JsonSerializer.SerializeToNode(s, Json.Wire.HostSaved) }); }, legacyDevices: true);
        Screen = new HostScreen(Host, Stage); Whole = Screen.Whole(); Screen.Patch();
    }

    /// <summary>기록 구획은 길다. 새로 생기거나 고친 줄만 적는다.</summary>
    public JsonObject? Ui()
    {
        if (Screen.Patch() is not { } p) return null;
        if (p["log"] is JsonArray rows)
        {
            var fresh = new JsonArray();
            foreach (var row in rows.Objects().ToList()) { if (logged.TryGetValue(row.Text("id"), out var was) && JsonNode.DeepEquals(was, row)) continue; logged[row.Text("id")] = row.DeepClone(); fresh.Add(row.DeepClone()); }
            p["log"] = fresh;
        }
        return p;
    }

    public void Step(long at, JsonObject s)
    {
        Stage.At = at; Stage.Out.Clear();
        switch (s.Text("do"))
        {
            case "set": foreach (var (k, v) in s["state"]!.AsObject()) Stage.State[k] = v?.DeepClone(); break;
            case "changed": Host.Changed(s["replugged"].Names().ToHashSet()); break;
            case "apps": Host.AppsChanged(); break;
            case "observed": Host.Observed(s["jobs"].Deserialize<List<Job>>(Web)!, s["nodes"].Deserialize<List<Node>>(Web)!); break;
            case "live": Host.Live(LiveOf(s["m"]!)); break;
            // 너무 큰 그림은 크기만 적는다.
            case "picture": if (Stage.Shooting.TryDequeue(out var give)) give((int?)s["size"] is { } size ? new string('x', size) : (string?)s["jpg"]); break;
            case "usage": Host.Usage(s["agents"].Deserialize<List<Agent>>(Web)!); break;
            case "connect": Sessions[s.Int("id")] = Host.Connect(new Line(Stage, s.Int("id"))); break;
            case "text": Sessions[s.Int("id")].Text(s.Text("text")); break;
            case "closed": Sessions[s.Int("id")].Closed(); break;
            case "intent": Assert.IsTrue(Screen.Intent(s["m"].Deserialize<JsonElement>()), s["m"]!.ToJsonString()); break;
            case "tapped": Host.Tapped((string?)s["place"]); break;
            case "activity": Host.Activity(); break;
            case "captured": Host.Captured(s.Text("chord")); break;
            case "done": Stage.Waiting.Dequeue()(new Done(s.Text("state"), (string?)s["code"])); break;
            case "keys": Host.LearnKeys(s["changed"]!.AsObject().ToDictionary(p => p.Key, p => (string?)p.Value)); break;
            case "tick": Host.Tick(); break;
            case "shutdown": Host.Shutdown(s.Text("code")); break;
            case var other: throw new InvalidOperationException(other);
        }
    }
}
