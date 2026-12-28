using System.Text.Json;
using System.Text.Json.Nodes;

namespace Deck;

/// <summary>창과 프로그램이 함께 지키는 한계(contract/host-ui.ts의 HOST_LIMITS)</summary>
public static class HostLimits
{
    public const int Name = 32;
    public const int Nodes = 32;
    public const int Url = 400;
    public const int Log = 65536;
}

/// <summary>
/// 컴퓨터 창이 보여 줄 상태(contract/host-ui.ts의 HostState)와 그 창에서 온 사용자의 뜻(HostIntent).
/// 권한, 연동 설치, 상태 표시, 설정과 창의 모양은 운영체제마다 달라 프로그램이 채운다. pairing의 link는 프로그램이 QR 칸으로 바꾼다.
/// </summary>
public sealed class HostScreen(Host host, IMachine machine, bool includeAvailable = false)
{
    private readonly Dictionary<string, JsonNode?> shown = [];
    /// <summary>긴 목록을 만들 때 쓴 것. 모두 그대로면 다시 만들지 않는다. 창에 보낼 것은 키를 판단하는 스레드가 만들므로 앱의 그림을 매번 새로 엮으면 키가 늦는다.</summary>
    private readonly Dictionary<string, object?[]> used = [];

    /// <summary>지금의 모든 구획. 새로 연 창에 보낸다.</summary>
    public JsonObject Whole()
    {
        JsonObject all = [];
        foreach (var name in Names)
        {
            if (Material(name) is { } now) used[name] = now;
            var value = Make(name); shown[name] = value?.DeepClone(); all[name] = Timed(name, value);
        }
        return all;
    }
    /// <summary>앞의 <see cref="Whole"/>이나 <see cref="Patch"/> 뒤에 달라진 구획. 없으면 null. 창이 닫혀 있으면(all이 거짓) 알림 영역과 작은 창이 쓰는 것만 본다.</summary>
    public JsonObject? Patch(bool all = true)
    {
        JsonObject? result = null;
        foreach (var name in all ? Names : Brief)
        {
            if (Material(name) is { } now) { if (used.TryGetValue(name, out var before) && Same(before, now)) continue; used[name] = now; }
            var value = Make(name);
            if (shown.TryGetValue(name, out var was) && JsonNode.DeepEquals(was, value)) continue;
            shown[name] = value?.DeepClone();
            (result ??= [])[name] = Timed(name, value);
        }
        return result;
    }

    private static readonly string[] Names = ["status", "devices", "pairing", "tablets", "apps", "approvals", "shortcuts", "recorder", "confirm", "log", "agents"], Brief = ["status", "pairing", "recorder", "confirm"];
    private JsonNode? Make(string name) => name switch
    {
        "status" => Status(), "devices" => Devices(), "pairing" => Pairing(), "tablets" => Tablets(), "apps" => Apps(),
        "approvals" => Approvals(), "shortcuts" => Shortcuts(), "recorder" => Recorder(), "confirm" => Confirm(), "agents" => host.UsageRevision, _ => Log(),
    };
    /// <summary>목록이 달라지게 하는 모든 것. 저장한 것과 앱 목록은 고칠 때마다 새 물건이 된다. 짧은 구획은 만들어 견주는 것이 더 싸다.</summary>
    private object?[]? Material(string name) => name switch
    {
        "apps" => [host.Shortcuts.Taken, host.Shortcuts.Changed, host.Saved.Apps, host.Saved.Names, host.Saved.User, host.Apps, .. host.Saved.Apps.Keys.Select(machine.Icon)],
        "approvals" => [host.Saved.Proposals, host.Saved.Names, host.Apps, machine.Lang()],
        "shortcuts" => [host.Saved.User, host.Saved.Names, host.Apps, machine.Lang()],
        "log" => [machine.Card.Name, .. host.Entries],
        _ => null,
    };
    private static bool Same(object?[] a, object?[] b)
    {
        if (a.Length != b.Length) return false;
        for (var i = 0; i < a.Length; i++) if (!ReferenceEquals(a[i], b[i]) && !(a[i] is string x && b[i] is string y && x == y)) return false;
        return true;
    }
    /// <summary>기한은 절대 시각으로 견주고 보낼 때 남은 시간으로 바꾼다. 시간이 흐른 것만으로는 다시 보내지 않는다.</summary>
    private JsonNode? Timed(string name, JsonNode? v)
    {
        // 같은 측정값은 다시 보내지 않는다. 창을 다시 열면 그동안 지난 시간만 반영한다.
        if (name == "agents") return new JsonArray([.. (host.CurrentAgents() ?? []).Select(a => (JsonNode)new JsonObject
        {
            ["id"] = a.Id, ["ageMs"] = a.AgeMs,
            ["limits"] = new JsonArray([.. a.Limits.Select(l => (JsonNode)new JsonObject
            {
                ["minutes"] = l.Minutes, ["model"] = l.Model, ["used"] = l.Used, ["leftMs"] = l.LeftMs,
            })]),
        })]);
        if (v is not JsonObject o || !o.TryGetPropertyValue("until", out var until)) return v;
        o.Remove("until");
        o["expiresInMs"] = until is null ? null : Math.Max(0, until.GetValue<long>() - machine.Now());
        return o;
    }

    private JsonObject? Reason(string? code, string? app = null, string? key = null)
    {
        if (code is null) return null;
        var p = new JsonObject { ["host"] = machine.Card.Name };
        if (app is not null) p["app"] = app;
        if (key is not null) p["key"] = Keys.Label(key, Os.Of(machine.Card.Os));
        return new JsonObject { ["code"] = code, ["params"] = p };
    }
    private static JsonObject? Legend(Chord? c) => c is null ? null : new JsonObject { ["kind"] = "keys", ["keys"] = new JsonArray([.. c.Legend.Select(k => (JsonNode)k)]) };
    private string Name(string? app) => app is null ? Texts.Anywhere.Of(machine.Lang()) : host.Apps.FirstOrDefault(a => a.Ref == app)?.Name ?? host.Saved.Names.GetValueOrDefault(app) ?? app;

    private JsonObject Status()
    {
        var t = host.Controller;
        var lease = t is null ? null : host.LeaseOf(t.Id);
        var up = t is not null && host.Up(t.Id);
        var control = host.Paused ? "paused" : lease?.Holding == "manual" ? "manual" : lease?.Holding is not null ? "here" : up ? "elsewhere" : "none";
        var usb = host.Usb.Usb;
        JsonObject? tablet = t is null ? null : new JsonObject { ["name"] = t.Name, ["link"] = up ? "up" : "down" };
        if (up && tablet is not null && host.TabletLook is { } look) { tablet["skin"] = look.Skin; tablet["dark"] = look.Dark; }
        return new JsonObject
        {
            ["computer"] = machine.Card.Name, ["control"] = control,
            ["reason"] = Reason(control == "elsewhere" && lease?.Why is { } why and not "hub_left" && (host.LegacyDevices || why is "host_locked" or "host_asleep") ? why : null),
            ["tablet"] = tablet,
            ["hub"] = host.Usb.Boundary is not { } b ? "unknown" : (b.Hub is not null ? usb.Hub == "present" : usb.Keyboard == "on_path") ? "here" : "away",
            ["network"] = machine.Network(),
        };
    }
    private JsonArray Devices()
    {
        if (!host.LegacyDevices) return [];
        static JsonObject One(string role, bool? present, bool basis) => new() { ["role"] = role, ["present"] = present, ["basis"] = basis };
        if (host.Usb.Boundary is not { } b) return [One("hub", null, false), One("keyboard", null, false)];
        var a = new JsonArray();
        if (b.Hub is not null) a.Add(One("hub", host.Usb.Usb.Hub == "present", true));
        a.Add(One("keyboard", host.Usb.Usb.Keyboard == "on_path", b.Hub is null));
        if (host.Usb.Speaker is { } speaker) a.Add(One("speaker", speaker, false));
        return a;
    }
    private JsonObject Pairing()
    {
        var w = host.Window; var o = host.Last;
        var compare = w?.Theirs is not null;
        return new JsonObject
        {
            ["step"] = compare ? "compare" : w is not null ? "open" : o?.Step ?? "closed",
            ["link"] = w is not null && !compare ? host.LinkOf(w) : null, ["until"] = w?.Until,
            ["tablet"] = compare ? w!.Tablet!.Name : o?.Tablet, ["code"] = compare ? host.CodeOf(w!) : null, ["matched"] = compare && w!.Yes,
            ["reason"] = Reason(w is null ? o?.Code : null),
        };
    }
    private JsonArray Tablets() => new([.. host.Saved.Tablets.Select(t => (JsonNode)new JsonObject
    {
        ["id"] = t.Id, ["name"] = t.Name, ["role"] = t.Role, ["link"] = host.Up(t.Id) ? "up" : "down", ["pairedAt"] = t.Paired, ["lastSeenAt"] = t.Seen,
    })]);
    private JsonArray Apps()
    {
        var rows = new JsonArray();
        var installed = host.Apps.ToDictionary(a => a.Ref);
        var custom = host.Saved.User.Values.Where(k => k.Ref != null).CountBy(k => k.Ref!).ToDictionary();
        void Add(string id, string state)
        {
            var app = installed.GetValueOrDefault(id);
            // 등록 전에는 목록을 통째로 보내도 수백 장의 PNG를 인코딩하지 않는다.
            var icon = state != "available" && app is { Icon: true } ? machine.Icon(id) : null;
            var conflicts = new JsonArray();
            if (app != null && state == "active" && host.Shortcuts.Taken.Count > 0)
            {
                var front = new Focus.FrontApp(app.Ref, app.Name, app.Pack, state);
                foreach (var (action, item) in host.Shortcuts.Items(front, app.Link == "on"))
                    if (item.Code == "chord_taken" && Packs.Action(action) is { } k)
                        conflicts.Add(new JsonObject { ["label"] = k.Label.Node(), ["chord"] = item.Chord });
            }
            var row = new JsonObject
            {
                ["ref"] = id, ["name"] = app?.Name ?? Name(id), ["state"] = state,
                ["icon"] = icon == null ? null : "data:image/png;base64," + icon,
                ["running"] = app?.Running == true, ["support"] = Packs.Of(app?.Pack)?.Support ?? "template",
                ["customKeys"] = custom.GetValueOrDefault(id),
            };
            if (conflicts.Count > 0) row["conflicts"] = conflicts;
            rows.Add(row);
        }
        foreach (var (id, state) in host.Saved.Apps) if (state != "available") Add(id, state);
        // PC에서 직접 앱을 추가할 수 있는 창만 미등록 앱도 요청한다.
        if (includeAvailable) foreach (var app in host.Apps)
            if (app.State == "available") Add(app.Ref, "available");
        return rows;
    }
    private JsonArray Approvals() => new([.. host.Saved.Proposals.Select(p => (JsonNode)new JsonObject
    {
        ["id"] = p.Key, ["app"] = Name(p.Value.Ref), ["label"] = p.Value.Label, ["legend"] = Legend(Chord.Parse(p.Value.Chord, Os.Of(machine.Card.Os))),
    })]);
    private JsonArray Shortcuts() => new([.. host.Saved.User.Select(p => (JsonNode)new JsonObject
    {
        ["id"] = p.Key, ["ref"] = p.Value.Ref, ["app"] = Name(p.Value.Ref), ["label"] = p.Value.Label, ["legend"] = Legend(Chord.Parse(p.Value.Chord, Os.Of(machine.Card.Os))),
    })]);
    private JsonObject? Recorder() => host.Recording is not { } r ? null : new JsonObject
    {
        ["app"] = Name(r.Ref), ["label"] = r.Label, ["state"] = r.Code is not null ? "rejected" : r.Chord is not null ? "captured" : "waiting",
        ["legend"] = Legend(r.Chord), ["reason"] = Reason(r.Code), ["until"] = r.Until,
    };
    private JsonObject? Confirm()
    {
        foreach (var t in host.Saved.Tablets) if (host.LeaseOf(t.Id)?.ConfirmBy is { } until) return new JsonObject { ["tablet"] = t.Name, ["key"] = Host.ConfirmKey, ["shared"] = host.Usb.Keyboards.Count > 0, ["until"] = until };
        return null;
    }
    private JsonArray Log() => new([.. host.Entries.Select(e => (JsonNode)new JsonObject
    {
        ["id"] = e.Id.ToString(System.Globalization.CultureInfo.InvariantCulture), ["at"] = e.At, ["kind"] = e.Kind,
        ["text"] = (e.App is null ? e.Text : e.Text.Map(value => $"{value} · {e.App}")).Node(),
        ["result"] = e.Result, ["reason"] = Reason(e.Code, e.App, e.Key),
    })]);

    /// <summary>창에서 온 사용자의 뜻. 여기서 정하지 않는 것(설정, 연동, 창)이면 false</summary>
    public bool Intent(JsonElement o)
    {
        string Text(string name) => o.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString()! : "";
        bool Flag(string name) => o.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.True;
        switch (Text("t"))
        {
            case "control.pause": host.Pause(Flag("on")); break;
            // 이미 열려 있으면 그대로 둔다. 새로 열면 태블릿이 읽고 있던 QR과 비교하던 숫자가 못 쓰게 된다.
            case "pair.open": if (!host.PairingOpen) host.OpenPairing(); break;
            case "pair.close": host.ClosePairing(); break;
            case "pair.match": host.Match(Flag("same")); break;
            case "tablet.role": if (Text("role") is "control" or "observe") host.Role(Text("id"), Text("role")); break;
            case "tablet.remove": host.Remove(Text("id")); break;
            case "app.state": if (Text("state") is "active" or "excluded" or "blocked") host.SetApp(Text("ref"), Text("state")); break;
            case "approval": host.Approve(Text("id"), Flag("allow")); break;
            case "approval.all": foreach (var id in host.Saved.Proposals.Keys.ToList()) host.Approve(id, Flag("allow")); break;
            case "shortcut.remove": host.Forget(Text("id")); break;
            case "recorder.accept": if (host.Recording?.Chord is { } c) host.Recorded(c.Text); break;
            case "recorder.retry": host.Retry(); break;
            case "recorder.cancel": host.RecordDenied(); break;
            case "confirm.deny": host.Confirm(false); break;
            default: return false;
        }
        return true;
    }
}
