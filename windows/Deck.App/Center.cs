using System.Text.Json;
using System.Text.Json.Nodes;
using Microsoft.Web.WebView2.Core;
using Windows.Win32;
using Windows.Win32.UI.WindowsAndMessaging;

namespace Deck.Pc;

/// <summary>
/// 알림 영역과 창. 화면 스레드에서만 쓴다. 판단하는 스레드가 준 구획과 프로그램이 채우는 구획(권한, 연동, 지켜보기, 설정)을 모아 두고 열린 창에 나눠 준다.
/// 사용자의 뜻 가운데 프로그램에 관한 것은 여기서 하고 나머지는 판단하는 스레드에 넘긴다.
/// </summary>
internal sealed class Center : IDisposable
{
    /// <summary>먼저 켜진 프로그램에 창을 열어 달라고 보내는 메시지</summary>
    public static readonly uint Call = PInvoke.RegisterWindowMessage(App.Id + ".Open");
    /// <summary>설치하거나 제거하는 실행이 켜져 있는 프로그램에 끝내 달라고 보내는 메시지</summary>
    public static readonly uint Leave = PInvoke.RegisterWindowMessage(App.Id + ".Leave");
    public static readonly string Title = App.Id + ".Center";
    private static readonly string[] Views = ["overview", "tablets", "apps", "monitor", "settings", "log"];

    /// <summary>열려 있는 창. 시험에서 들여다본다.</summary>
    internal (View? Main, View? Overlay) Windows => (main, overlay);

    private readonly Loop ui;
    private readonly Body body;
    private readonly string folder;
    private readonly Action quit;
    private readonly Pane pane;
    private readonly Tray tray;
    private readonly Dialogs dialogs = new();
    private readonly Queue<long> falls = [];
    /// <summary>마지막으로 받은 구획과 마지막으로 채운 구획</summary>
    private readonly JsonObject now = [], own = [];
    private Theme systemTheme = Theme.Read();
    private Theme theme;
    private string skin;
    private bool synced;
    private Task<CoreWebView2Environment>? web;
    private View? main, overlay;
    private string view = "overview";
    private (string Id, string Text)? notice;
    private (string Link, JsonObject Grid)? grid;
    private bool stopped, comparing, full, over;
    /// <summary>작은 창을 띄우지 못했다. 지금 답할 일이 끝날 때까지 다시 띄우지 않는다.</summary>
    private bool blind;

    private string Lang => App.Lang(body.Setup.Now.Lang);
    private Runner Runner => body.Runner;

    /// <param name="folder">화면이 쓰는 임시 자료를 두는 곳</param>
    /// <param name="quit">사용자가 끝내겠다고 했다.</param>
    public Center(Loop ui, Body body, string folder, Action quit)
    {
        this.ui = ui; this.body = body; this.folder = folder; this.quit = quit;
        (skin, synced, theme) = systemTheme.Resolve(body.Setup.Now, null, null);
        pane = new Pane(Hear, Title);
        tray = new Tray(pane.Handle) { Chosen = () => Open(), Menu = Menu };
        body.Vault.Failed = _ => ui.Post(() => Notice("saveFailed"));
        body.Changed += () => ui.Post(Refresh);
        body.Setup.Changed += () => ui.Post(() => { UpdateTheme(); Meta(); Refresh(); });
        Runner.Fell = (e, over) => { Trouble.Note(folder, e); ui.Post(() => { stopped |= over; Notice(over ? "stopped" : "restarted"); Bar(); }); };
        Runner.Show = p => ui.Post(() => Merge(p));
        Refresh(); Bar();
    }
    public void Dispose()
    {
        if (over) return;
        over = true; Keep(); main?.Dispose(); overlay?.Dispose(); tray.Dispose(); dialogs.Dispose(); pane.Dispose(); body.Dispose();
    }

    // ── 받은 것을 나눠 준다 ──

    private void Merge(JsonObject patch)
    {
        if (over) return;
        if (patch["pairing"] is JsonObject p) Grid(p);
        foreach (var (name, value) in patch) now[name] = value?.DeepClone();
        if (patch.ContainsKey("status") && UpdateTheme()) Meta();
        Tell(patch); Bar(); Prompt();
        if (patch.ContainsKey("status")) Refresh();                                      // 태블릿이 이어졌는지에 따라 부탁할 일이 달라진다.
    }
    /// <summary>등록 주소를 QR 칸으로 바꾼다.</summary>
    private void Grid(JsonObject p)
    {
        var link = (string?)p["link"]; p.Remove("link");
        if (link is null) { grid = null; p["qr"] = null; return; }
        if (grid?.Link != link) { var (size, cells) = Qr.Encode(link); grid = (link, new JsonObject { ["size"] = size, ["cells"] = cells }); }
        p["qr"] = grid.Value.Grid.DeepClone();
    }
    private void Tell(JsonObject patch) { foreach (var v in new[] { main, overlay }) if (v is { Live: true }) v.Post(patch); }

    /// <summary>프로그램이 채우는 구획 가운데 달라진 것을 보낸다.</summary>
    private void Refresh()
    {
        if (over) return;
        var s = body.Setup.Now; var nodes = body.Nodes.ToDictionary(n => n.Id, n => n.State); var entry = body.Door.Entry;
        if (body.Door.Full != full) { full = body.Door.Full; if (full) Notice("portsBusy"); else if (notice?.Id == "portsBusy") notice = null; }
        JsonObject next = new()
        {
            ["permissions"] = Lacking(entry, (string?)now["status"]?["tablet"]?["link"] == "up"),
            ["links"] = new JsonArray([.. body.Links.Select(l => l.Card).Select(c => (JsonNode)new JsonObject { ["id"] = c.Id, ["name"] = c.Name, ["state"] = c.State, ["version"] = c.Version, ["appVersion"] = c.AppVersion, ["steps"] = c.Steps is { } t ? Both(t) : null, ["action"] = c.Action })]),
            ["monitor"] = new JsonObject { ["metrics"] = s.Metrics, ["nodes"] = new JsonArray([.. s.Nodes.Select(n => (JsonNode)new JsonObject { ["id"] = n.Id, ["name"] = n.Name, ["kind"] = n.Kind, ["state"] = nodes.GetValueOrDefault(n.Id, "unknown") })]) },
            ["settings"] = new JsonObject { ["autostart"] = Startup.Mine.On, ["lang"] = s.Lang, ["skin"] = s.Skin, ["appearance"] = s.Appearance, ["showInTray"] = s.Tray, ["workFolder"] = s.Folder is { } f ? NameOf(f) : null, ["firewall"] = entry },
            ["notice"] = notice is { } n ? new JsonObject { ["id"] = n.Id, ["text"] = Both(n.Text), ["tone"] = "warn" } : null,
        };
        JsonObject changed = [];
        foreach (var (name, value) in next) if (!own.ContainsKey(name) || !JsonNode.DeepEquals(own[name], value)) { own[name] = value?.DeepClone(); changed[name] = value?.DeepClone(); }
        if (changed.Count > 0) Tell(changed);
        tray.Show(main is null || s.Tray);
    }
    /// <summary>방화벽에 관해 부탁할 일. 일부 네트워크만 막혔으면 이어진 태블릿이 없을 때만 권한다. 태블릿이 이어졌으면 막힌 네트워크는 쓰지 않는 것이다.</summary>
    internal static JsonArray Lacking(string? entry, bool linked) => entry == "blocked" || entry == "partly" && !linked
        ? new(new JsonObject { ["id"] = "firewall", ["state"] = "missing", ["title"] = Both("firewallTitle"), ["why"] = Both(entry == "blocked" ? "firewallWhy" : "firewallPartly"), ["required"] = entry == "blocked" }) : [];
    private static JsonObject Both(string id) => Both(App.Say(id));
    private static JsonObject Both(Text t) => t.Node();
    /// <summary>저장 창에 채워 둘 파일 이름. 파일 이름에 쓸 수 없는 글자는 뺀다.</summary>
    internal static string FileOf(string name) => string.Concat(HostWire.Tidy(name, 80).Split(Path.GetInvalidFileNameChars())).Trim(' ', '.') is { Length: > 0 } n ? n : App.Name + ".txt";
    private static string NameOf(string path) => Path.GetFileName(path.TrimEnd('\\')) is { Length: > 0 } n ? n : path;

    private JsonObject MetaOf(View v) => new()
    {
        ["product"] = App.Name, ["version"] = App.Version, ["os"] = "windows", ["window"] = v.Overlay ? "overlay" : "main", ["view"] = view, ["lang"] = Lang,
        ["skin"] = skin, ["synced"] = synced, ["dark"] = theme.Dark, ["contrast"] = theme.Contrast, ["material"] = v.Material, ["motion"] = theme.Still ? "reduced" : "full",
    };
    private void Meta() { foreach (var v in new[] { main, overlay }) if (v is { Live: true }) v.Post(new JsonObject { ["meta"] = MetaOf(v) }); Bar(); }

    /// <summary>창에 띠로 알린다. 창이 닫혀 있으면 알림 영역에서 말한다.</summary>
    private void Notice(string id)
    {
        if (over || notice?.Id == id) return;
        notice = (id, id);
        if (main is null) tray.Say(App.Say(id).Of(Lang));
        ui.Post(Refresh);
    }

    // ── 알림 영역 ──

    private void Bar()
    {
        var control = stopped ? "none" : (string?)now["status"]?["control"];
        var (look, tip) = control switch { "here" or "manual" => (Tray.Look.Control, "tipHere"), "elsewhere" => (Tray.Look.Idle, "tipElsewhere"), "paused" => (Tray.Look.Paused, "tipPaused"), _ => (Tray.Look.Idle, stopped ? "stopped" : "tipNone") };
        tray.Set(look, theme.DarkBar, App.Say(tip).Of(Lang));
    }
    private void Menu(int x, int y)
    {
        var paused = (string?)now["status"]?["control"] == "paused";
        switch (tray.Ask(x, y, Tray.Items(Lang, paused, stopped)))
        {
            case Tray.Command.Open: Open(); break;
            case Tray.Command.Apps: Open("apps"); break;
            case Tray.Command.Log: Open("log"); break;
            case Tray.Command.Settings: Open("settings"); break;
            case Tray.Command.Pair: Open("tablets"); Runner.Post(h => { if (!h.PairingOpen) h.OpenPairing(); }); break;
            case Tray.Command.Pause: Runner.Post(h => h.Pause(true)); break;
            case Tray.Command.Resume: Runner.Post(h => h.Pause(false)); break;
            case Tray.Command.Quit: quit(); break;
        }
    }

    // ── 창 ──

    public void Open(string? at = null)
    {
        if (at is not null && at != view) { view = at; Meta(); }
        if (main is not null) { main.Front(); return; }
        main = Make(false); body.Shown = true; Runner.Showing(true);
        tray.Show(body.Setup.Now.Tray);
        _ = body.Door.Look();                                                            // 사용자가 그사이 방화벽을 직접 바꿨을 수 있다.
    }
    private View Make(bool small) => new(small, theme, App.Name, small ? null : body.Setup.Now.Place, web ??= Web()) { Heard = Heard, Shut = Close, Fell = Fell, Back = Look };
    /// <summary>막혀 있다고 알리는 동안 사용자가 Windows 설정에서 직접 허용하고 돌아왔을 수 있다.</summary>
    private void Look() { if (body.Door.Entry is "blocked" or "partly") _ = body.Door.Look(); }
    private Task<CoreWebView2Environment> Web()
    {
        // 통계와 충돌 보고를 밖으로 보내지 않는다.
        var o = new CoreWebView2EnvironmentOptions { Language = Lang == "ko" ? "ko-KR" : "en-US", IsCustomCrashReportingEnabled = true, EnableTrackingPrevention = false, AreBrowserExtensionsEnabled = false };
        return CoreWebView2Environment.CreateAsync(null, Path.Combine(folder, "view"), o);
    }
    private void Close(View v)
    {
        if (v.Overlay) { if (v != overlay) return; overlay = null; v.Dispose(); Refuse(); Unpair(); }
        else
        {
            if (v != main) return;
            Keep(); main = null; v.Dispose(); body.Shown = false; Runner.Showing(false);
            // 닫기는 창과 WebView만 놓는다. 태블릿 연결과 트레이는 계속 살아 있다.
            tray.Show(true);
            if (!body.Setup.Now.TrayHintSeen && tray.Say(App.Say("trayHint").Of(Lang), warning: false))
                body.Setup.Change(s => s with { TrayHintSeen = true });
            Unpair(); Prompt();
        }
        if (main is null && overlay is null) web = null;
    }
    /// <summary>작은 창을 답하지 않고 닫았다. 묻던 것을 모두 거절한 것으로 본다. 그대로 두면 창이 곧 다시 뜬다.</summary>
    private void Refuse()
    {
        bool asked = now["confirm"] is not null, recording = now["recorder"] is not null, matching = comparing && (string?)now["pairing"]?["step"] == "compare";
        if (asked || recording || matching) Runner.Post(h => { if (asked) h.Confirm(false); if (recording) h.RecordDenied(); if (matching) h.Match(false); });
        // 거절한 것이 전해지기 전에 다른 소식이 와도 다시 묻지 않는다.
        if (asked) now["confirm"] = null; if (recording) now["recorder"] = null; if (matching) now["pairing"] = new JsonObject { ["step"] = "closed" };
    }
    /// <summary>보고 있던 등록 창이나 그 결과를 닫았다. 숫자를 비교하는 중이면 작은 창이 이어받는다.</summary>
    private void Unpair() { comparing = false; if ((string?)now["pairing"]?["step"] is "open" or "done" or "failed") Runner.Post(h => h.ClosePairing()); }
    private void Keep() { if (main?.Spot is { } spot && !(body.Setup.Now.Place?.AsSpan().SequenceEqual(spot) ?? false)) body.Setup.Change(s => s with { Place = spot }); }

    /// <summary>지금 답해야 하는 일이 있으면 작은 창을 띄우고, 없어졌으면 닫는다.</summary>
    private void Prompt()
    {
        var step = (string?)now["pairing"]?["step"];
        if (step == "compare" && main is null) comparing = true; else if (step is not ("compare" or "done" or "failed") || main is not null) comparing = false;
        var need = now["confirm"] is not null || now["recorder"] is not null || comparing;
        if (!need) blind = false;
        if (need && !stopped) { if (overlay is null) { if (!blind) overlay = Make(true); } else if (overlay.Live) _ = overlay.Fit(); }
        else if (overlay is { } v) { overlay = null; v.Dispose(); if (main is null) web = null; }
    }

    private void Fell(View v, Exception e)
    {
        if (v != main && v != overlay) return;
        Trouble.Note(folder, e); web = null;
        var t = Environment.TickCount64; falls.Enqueue(t); while (falls.Peek() < t - 60_000) falls.Dequeue();
        var again = falls.Count <= 3 && !Missing(e);
        if (v == overlay) { overlay = null; v.Dispose(); if (again) { Prompt(); return; } blind = true; }
        else
        {
            Keep(); main = null; v.Dispose();
            if (again) { main = Make(false); return; }
            body.Shown = false; Runner.Showing(false); tray.Show(true);
            Unpair(); Prompt();
        }
        dialogs.Tell(default, Lang, App.Say(Missing(e) ? "viewMissing" : "viewFailed"));
    }
    private static bool Missing(Exception e) => e is WebView2RuntimeNotFoundException or DllNotFoundException;

    // ── 사용자의 뜻 ──

    private void Heard(View v, JsonElement o)
    {
        if (over) return;
        string Text(string name) => o.TryGetProperty(name, out var x) && x.ValueKind == JsonValueKind.String ? x.GetString()! : "";
        bool On(string name) => o.TryGetProperty(name, out var x) && x.ValueKind == JsonValueKind.True;
        void Set(Func<Settings, Settings> how) => body.Setup.Change(how);
        var owner = main?.Handle ?? default;
        switch (Text("t"))
        {
            case "ready": Ready(v); break;
            case "view": if (Views.Contains(Text("view"))) { view = Text("view"); Meta(); } break;
            case "close": Close(v); break;
            case "quit": quit(); break;
            case "notice.close": if (notice?.Id == Text("id")) { notice = null; Refresh(); } break;
            case "computer.rename": if (HostWire.Tidy(Text("name"), HostLimits.Name) is { Length: > 0 } name && name != body.Setup.Now.Name) { Set(s => s with { Name = name }); body.Door.Tell(); Runner.Regreet(); } break;
            case "permission.open": if (Text("id") == "firewall") _ = Allow(); break;
            case "permission.recheck": _ = body.Door.Look(); break;
            // 그사이 상태가 바뀌었으면 단추도 바뀌었다. 사용자가 본 것과 다른 일은 하지 않는다.
            case "link": if (body.Links.FirstOrDefault(l => l.Card.Id == Text("id")) is { } link && link.Card.Action is { } can && can == Text("action")) link.Do(can); break;
            case "monitor.metrics": Set(s => s with { Metrics = On("on") }); break;
            case "node.add" when body.Setup.Now.Nodes.Count >= HostLimits.Nodes: break;
            case "node.add" when Text("kind") == "folder": dialogs.Folder(owner, App.Say("folderWatch"), Lang, path => Watch("folder", NameOf(path), path)); break;
            case "node.add": if (Text("kind") == "web" && Outposts.Address(Text("url")) is { } at) Watch("web", at.Host, at.AbsoluteUri); break;
            case "node.rename": if (HostWire.Tidy(Text("name"), HostLimits.Name) is { Length: > 0 } called) Set(s => s with { Nodes = [.. s.Nodes.Select(n => n.Id == Text("id") ? n with { Name = called } : n)] }); break;
            case "node.remove": Set(s => s with { Nodes = [.. s.Nodes.Where(n => n.Id != Text("id"))] }); break;
            case "setting":
                if (Text("key") == "lang" && (Presentation.HasLanguage(Text("value")) || Text("value") == "system")) Set(s => s with { Lang = Text("value") });
                else if (Text("key") == "skin" && (Presentation.HasSkin(Text("value")) || Text("value") == "tablet"))
                    Set(s => s with { Skin = Text("value"), Appearance = Text("value") == "tablet" ? "system" : "preset" });
                else if (Text("key") == "appearance" && Text("value") is "system" or "light" or "dark" or "preset") Set(s => s with { Appearance = Text("value") });
                else if (Text("key") == "showInTray") Set(s => s with { Tray = On("value") });
                else if (Text("key") == "autostart") { try { Startup.Mine.On = On("value"); } catch (Exception e) when (e is UnauthorizedAccessException or IOException or System.Security.SecurityException) { Trouble.Note(folder, e); } own.Remove("settings"); Refresh(); }
                break;
            case "folder.choose": dialogs.Folder(owner, App.Say("folderPick"), Lang, path => Set(s => s with { Folder = path })); break;
            case "folder.clear": Set(s => s with { Folder = null }); break;
            case "log.export": if (Text("text") is { Length: > 0 and <= HostLimits.Log } text) dialogs.Save(owner, FileOf(Text("name")), text.ReplaceLineEndings(), () => dialogs.Tell(owner, Lang, App.Say("logFailed"))); break;
            default: Runner.Intent(o, _ => { }); break;
        }
        void Watch(string kind, string called, string where) =>
            Set(s => s with { Nodes = [.. s.Nodes, new Settings.Watched("n-" + Chance.Text(10), HostWire.Tidy(called, HostLimits.Name) is { Length: > 0 } n ? n : "-", kind, where)] });
    }
    private async Task Allow()
    {
        var owner = main?.Handle ?? default;
        if (!await body.Door.Allow(owner)) dialogs.Tell(owner, Lang, App.Say("firewallFailed"));
    }
    /// <summary>화면이 준비됐다. 모든 구획을 한 번에 준다. 남은 시간이 정확하도록 지금 새로 받는다.</summary>
    private void Ready(View v)
    {
        v.Live = false;
        Runner.Whole(w => ui.Post(() =>
        {
            // 부탁한 창이 그사이 닫혔어도 다른 창은 이것을 받아야 한다. 뒤로는 여기서 달라진 것만 온다.
            Merge(w);
            if (over || v != main && v != overlay) return;
            if (now.Count == 0) { Notice("stopped"); return; }                           // 한 번도 켜지지 못했다.
            Refresh();
            var first = new JsonObject { ["meta"] = MetaOf(v) };
            foreach (var part in new[] { now, own }) foreach (var (name, value) in part) first[name] = value?.DeepClone();
            v.Live = true; v.Post(first);
            if (v.Overlay) _ = v.Fit();
        }));
    }

    // ── Windows의 알림 ──

    private bool UpdateTheme()
    {
        var tablet = now["status"]?["tablet"];
        var (id, sync, next) = systemTheme.Resolve(body.Setup.Now, (string?)tablet?["skin"], (bool?)tablet?["dark"]);
        var changed = skin != id || synced != sync;
        (skin, synced) = (id, sync);
        if (next == theme) return changed;
        theme = next;
        main?.Wear(next); overlay?.Wear(next);
        return true;
    }

    private nint? Hear(uint message, nuint w, nint l)
    {
        if (tray is not null && tray.Hear(message, w, l)) return 0;
        if (message == Call) { Open(); return 0; }
        if (message == Leave) { quit(); return 0; }
        switch (message)
        {
            case PInvoke.WM_SETTINGCHANGE or PInvoke.WM_THEMECHANGED or PInvoke.WM_SYSCOLORCHANGE or PInvoke.WM_DISPLAYCHANGE:
                var next = Theme.Read();
                if (next != systemTheme) { systemTheme = next; UpdateTheme(); Meta(); }
                tray?.Refresh();
                return null;
            case PInvoke.WM_QUERYENDSESSION: return 1;
            case PInvoke.WM_ENDSESSION: if (w != 0) Dispose(); return 0;
        }
        return null;
    }
}
