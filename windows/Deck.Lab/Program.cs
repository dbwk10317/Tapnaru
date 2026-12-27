using System.Net;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using Deck;
using Deck.Lab;
using Deck.Pc;

// Deck.Lab <id> <os> <이름> <자료 폴더> <키 이름> [포트] [obs]   obs면 이 컴퓨터에 켜져 있는 진짜 OBS에 붙는다.
// 표준 입력의 한 줄이 부탁 하나(JSON)이고 표준 출력의 한 줄이 답이다. 입력이 닫히면 끝난다.
Console.OutputEncoding = Console.InputEncoding = new UTF8Encoding(false);
if (args is ["forget", var gone]) { Identity.Forget(gone); return 0; }
// 한 줄에 하나씩 QR로 바꾼다. 다른 프로그램으로 읽어 맞는지 본다.
if (args is ["qr"]) { while (Console.ReadLine() is { } text) { var (size, cells) = Qr.Encode(text); Console.WriteLine($"{size} {cells}"); } return 0; }

// 이 컴퓨터의 방화벽을 읽기만 한다. Deck.Lab firewall [실행 파일]
if (args is ["firewall", ..])
{
    var clock = System.Diagnostics.Stopwatch.StartNew(); using var net = new Net(() => { }); var kinds = Firewall.Kinds(net.Lanes); var open = Firewall.Open(args is [_, var exe] ? exe : Environment.ProcessPath!, Deck.Pc.App.Ports, net.Lanes, kinds);
    Console.WriteLine($"{(open is null ? "알 수 없음" : string.Join(" ", open.Select(o => o ? "들어올 수 있음" : "막힘")))} · {clock.ElapsedMilliseconds} ms · 규칙 {Firewall.Read()?.Rules.Count} · 길 {net.Lanes.Count} · 네트워크 종류 {string.Join(" ", kinds.Select(k => k?.ToString() ?? "모름"))}");
    return 0;
}
// 대화상자와 메뉴를 사용자에게 보이지 않는 바탕 화면에서 열고 스스로 눌러 본다. Deck.Lab hidden <그림을 남길 폴더>
if (args is ["hidden", var shots]) return Hidden.Run(["dialogs", shots]);
// 나머지를 보이지 않는 바탕 화면에서 돌린다. 창이 떠도 사용자의 화면과 입력을 건드리지 않는다. Deck.Lab away desk ...
if (args is ["away", .. var rest]) return Hidden.Run(rest, uint.MaxValue);
if (args is ["dialogs", var pictures]) return Hidden.Dialogs(pictures);
// 같은 네트워크에 이름과 포트를 알린다. 문은 열지 않는다. 한 줄에 새 이름 하나, 빈 줄이면 거둔다. Deck.Lab beacon <id> <이름> <포트>
if (args is ["beacon", var id, var called, var number])
{
    using var beacon = new Beacon(); beacon.Set((id, called, int.Parse(number))); Console.WriteLine("알림");
    while (Console.ReadLine() is { } next) { beacon.Set(next.Length == 0 ? null : (id, next, int.Parse(number))); Console.WriteLine(next.Length == 0 ? "거둠" : "알림"); }
    return 0;
}
// 모니터의 버튼을 누를 때 공유 장치가 떠나고 오는 것을 읽기만 한다. Deck.Lab hub [분]
// 진짜 키 입력을 받아 적는 창
if (args is ["target", var title, var x, var y]) return Target.Run(title, int.Parse(x), int.Parse(y));
// 창까지 있는 프로그램 전체를 이 컴퓨터 안에서만 열어 본다. Deck.Lab desk <자료 폴더> <키 이름> [sim]   sim이면 흉내 낸 컴퓨터를 쓴다.
if (args is ["desk", var place, var key, ..]) return Whole.Run(place, key, args is [.., "sim"]);

using var identity = new Identity(args[4]);
using var vault = new Vault(args[3]);
var pc = new SimPc(args[0], args[1], args[2]);
if (args is [.., "obs"]) { var setup = new Setup(vault, args[2]); setup.Change(s => s with { Linked = ["obs"] }); pc.Obs = new ObsLink(() => [], setup); }
var fell = 0; var lines = 0;
using var runner = new Runner(pc, identity.Spki, vault) { Fell = (_, _) => fell++ };
using var server = new Server(identity, runner.OnThread, s => { lines++; return runner.Connect(s); }, IPAddress.IsLoopback);
if (server.Open([IPAddress.Loopback], [args.Length > 5 ? int.Parse(args[5]) : 0], out _).Count == 0) { Console.WriteLine("{\"error\":\"port\"}"); return 1; }
runner.OnThread(() => pc.At = [$"127.0.0.1:{server.Port}"]);

JsonNode? On(Func<JsonNode?> work)
{
    JsonNode? r = null; Exception? bad = null; using var done = new ManualResetEventSlim();
    runner.OnThread(() => { try { r = work(); } catch (Exception e) { bad = e; } finally { done.Set(); } });
    if (!done.Wait(5000)) return "멈춤";
    return bad is null ? r : bad.Message;
}
Console.WriteLine(new JsonObject { ["port"] = server.Port, ["spki"] = identity.Spki }.ToJsonString());
while (Console.ReadLine() is { } line)
{
    var o = JsonNode.Parse(line)!.AsObject(); string? invite = null;
    var answer = (string?)o["do"] switch
    {
        "hub" => On(() => { pc.Hub = (bool)o["on"]!; runner.Changed(); return null; }),
        "open" => On(() => { pc.Ahead = new SimPc.Window((string)o["ref"]!, (string)o["name"]!, (string?)o["pack"]); runner.Changed(); runner.AppsChanged(); return null; }),
        "volume" => On(() => { pc.Volume = (int)o["value"]!; runner.Changed(); return null; }),
        "poison" => On(() => { pc.Poison = true; runner.Changed(); return null; }),
        "executed" => On(() => new JsonArray([.. pc.Executed.Select(x => (JsonNode)x)])),
        "obs" => On(() => pc.Obs is { } l ? new JsonObject { ["card"] = l.Card.ToString(), ["now"] = JsonNode.Parse(HostWire.Write(l.Now)) } : null),
        "count" => On(() => new JsonObject { ["lines"] = lines, ["fell"] = fell }),
        "pair" => On(() => { using var done = new ManualResetEventSlim(); runner.Post(h => { invite = h.OpenPairing(); }); return null; }) ?? On(() => invite),
        var other => "모르는 부탁: " + other,
    };
    Console.WriteLine(new JsonObject { ["r"] = answer?.DeepClone() }.ToJsonString());
}
return 0;
