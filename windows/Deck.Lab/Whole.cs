using System.Net;
using System.Text.Json;
using System.Text.Json.Nodes;
using Deck.Pc;
using Windows.Win32;

namespace Deck.Lab;

/// <summary>
/// 흉내가 아닌 프로그램 전체. 이 컴퓨터 안에서만 붙을 수 있고 설정과 키는 시험용을 쓴다.
/// 표준 입력의 한 줄이 부탁 하나다. 창 안의 상태를 읽거나 그림으로 남길 수 있다.
/// </summary>
internal static class Whole
{
    public static int Run(string folder, string key, bool sim)
    {
        using var done = new ManualResetEventSlim(); Center? center = null; Body? body = null; Exception? bad = null;
        var pc = new SimPc("host-desk", "windows", "작업실 PC");
        Pane.Broke = Loop.Broke = e => Console.Error.WriteLine(e);
        TaskScheduler.UnobservedTaskException += (_, e) => Console.Error.WriteLine(e.Exception);
        using var ui = new Loop("화면", ApartmentState.STA) { Failed = e => { bad ??= e; Console.Error.WriteLine(e); } }.Start();
        ui.Post(() =>
        {
            SynchronizationContext.SetSynchronizationContext(new Turn(ui));
            body = new Body(folder, key, IPAddress.Loopback, sim ? pc : null); body.Changed += () => pc.At = [.. body.Net.Addresses]; center = new Center(ui, body, folder, done.Set);
            Say(new JsonObject { ["spki"] = body.Identity.Spki });
        });
        new Thread(() => { while (Console.ReadLine() is { } line) { var o = JsonNode.Parse(line)!.AsObject(); ui.Post(() => _ = Do(o)); } done.Set(); }) { IsBackground = true }.Start();
        done.Wait();
        using var closed = new ManualResetEventSlim(); ui.Post(() => { try { center?.Dispose(); } finally { closed.Set(); } }); closed.Wait(8000);
        return bad is null ? 0 : 1;

        static void Say(JsonNode? r) => Console.WriteLine(new JsonObject { ["r"] = r }.ToJsonString());
        async Task Do(JsonObject o)
        {
            try
            {
                var (main, overlay) = center!.Windows; var view = (string?)o["in"] == "overlay" ? overlay : main;
                switch ((string?)o["do"])
                {
                    case "open": center.Open((string?)o["view"]); Say(null); break;
                    case "windows": Say(new JsonObject { ["main"] = main?.Live, ["overlay"] = overlay?.Live }); break;
                    case "js": Say(view?.Web is { } w ? JsonNode.Parse(await w.ExecuteScriptAsync((string)o["code"]!)) : "창이 없다"); break;
                    case "shot":
                        using (var f = File.Create((string)o["file"]!)) await view!.Web!.CapturePreviewAsync(Microsoft.Web.WebView2.Core.CoreWebView2CapturePreviewImageFormat.Png, f);
                        Say(null); break;
                    case "protocol": Say(JsonNode.Parse(await view!.Web!.CallDevToolsProtocolMethodAsync((string)o["name"]!, (o["with"] ?? new JsonObject()).ToJsonString()))); break;
                    case "pair": { string? link = null; body!.Runner.Post(h => { link = h.OpenPairing(); ui.Post(() => Say(link)); }); break; }
                    case "accept": body!.Runner.Post(h => { h.Match(true); ui.Post(() => Say(null)); }); break;
                    case "port": Say(body!.Net.State); break;
                    case "hub": body!.Runner.OnThread(() => { pc.Hub = (bool)o["on"]!; body.Runner.Changed(); }); Say(null); break;
                    case "app": body!.Runner.OnThread(() => { pc.Ahead = new SimPc.Window((string)o["ref"]!, (string)o["name"]!, (string?)o["pack"]); body.Runner.Changed(); body.Runner.AppsChanged(); }); Say(null); break;
                    case "press": body!.Runner.Post(h => h.Captured((string)o["chord"]!)); Say(null); break;
                    case "tap": body!.Runner.Post(h => h.Tapped((string?)o["place"])); Say(null); break;
                    case "save": Say(await Task.Run(() => Hidden.Save((string)o["file"]!))); break;
                    case "shut": PInvoke.PostMessage(view!.Handle, PInvoke.WM_CLOSE, 0, 0); Say(null); break;
                    case "crash": _ = view!.Web!.CallDevToolsProtocolMethodAsync("Page.crash", "{}"); Say(null); break;
                    case "poison": body!.Runner.OnThread(() => { pc.Poison = true; body.Runner.Changed(); }); Say(null); break;
                    case "quit": done.Set(); break;
                    default: Say("모르는 부탁"); break;
                }
            }
            catch (Exception e) { Say(e.GetType().Name + ": " + e.Message); }
        }
    }
}
