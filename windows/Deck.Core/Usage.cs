using System.Text.Json;

namespace Deck;

/// <summary>컴퓨터가 알려 주는 한 에이전트의 사용량. 시각은 모두 보낸 순간부터 센다.</summary>
public sealed record Agent(string Id, long? AgeMs, IReadOnlyList<Agent.Limit> Limits)
{
    public sealed record Limit(int Minutes, string? Model, int Used, long? LeftMs);

    /// <summary>ms가 흐른 뒤의 값. 다시 찰 때가 지난 한도는 새 값이 올 때까지 쓰지 않은 것으로 본다.</summary>
    public Agent After(long ms) => this with { AgeMs = AgeMs + ms, Limits = [.. Limits.Select(l => l.LeftMs is not { } left ? l : left > ms ? l with { LeftMs = left - ms } : l with { Used = 0, LeftMs = null })] };
}

/// <summary>
/// 이 컴퓨터의 Orca가 아는 코딩 에이전트의 사용량. 'orca account list --json'이 적은 글에서 한도의 숫자와 시각만 꺼낸다.
/// 그 글에는 계정의 이름과 주소도 들어 있다. 읽지 않고, 보내지 않고, 어디에도 남기지 않는다.
/// </summary>
public static class Usage
{
    private const double Sane = 1e15;
    private const long Year = 527_040;
    private static readonly (string Id, string[] From)[] Who;
    private static readonly (string From, string? Model)[] What;

    static Usage()
    {
        using var d = JsonDocument.Parse(Contract.Bytes("agents.json")); var all = d.RootElement;
        Who = [.. all.GetProperty("agents").EnumerateArray().Select(a => (a.GetProperty("id").GetString()!, a.GetProperty("from").EnumerateArray().Select(f => f.GetString()!).ToArray()))];
        What = [.. all.GetProperty("limits").EnumerateArray().Select(l => (l.GetProperty("from").GetString()!, l.GetProperty("model").GetString()))];
    }

    /// <summary>읽을 수 없는 글이면 null. now는 달력의 시각(epoch ms)</summary>
    public static IReadOnlyList<Agent>? Read(ReadOnlyMemory<byte> text, long now)
    {
        if (!HostWire.Sound(text.Span)) return null;
        using var d = JsonDocument.Parse(text);
        if (Part(Part(d.RootElement, "result"), "rateLimits") is not { ValueKind: JsonValueKind.Object } all) return null;
        var agents = new List<Agent>();
        foreach (var (id, from) in Who)
        {
            // 쓰지 않거나 로그인하지 않은 서비스는 없는 것과 같다.
            var told = from.Select(n => Part(all, n)).OfType<JsonElement>().Where(o => o.ValueKind == JsonValueKind.Object && !Says(o, "unavailable"u8)).Select(o => (Of: o, Limits: Limits(o, now))).ToList();
            if (told.Count == 0) continue;
            var best = told.FindIndex(t => t.Limits.Count > 0 && Says(t.Of, "ok"u8)); if (best < 0) best = told.FindIndex(t => t.Limits.Count > 0);
            agents.Add(best < 0 ? new Agent(id, null, []) : new Agent(id, Math.Max(0, now - At(told[best].Of)!.Value), told[best].Limits));
        }
        return agents;
    }

    /// <summary>서비스에서 값을 마지막으로 받은 때. 모르면 얼마나 묵은 값인지 말할 수 없으므로 그 값도 쓰지 않는다.</summary>
    private static long? At(JsonElement o) => Number(o, "updatedAt") is { } at && (long)at > 0 ? (long)at : null;

    private static List<Agent.Limit> Limits(JsonElement o, long now)
    {
        var limits = new List<Agent.Limit>(); if (At(o) is null) return limits;
        foreach (var (from, model) in What)
        {
            if (Part(o, from) is not { } w || Number(w, "windowMinutes") is not { } span || (long)span is not (>= 1 and <= Year) || Number(w, "usedPercent") is not { } used) continue;
            long? left = Number(w, "resetsAt") is { } at and > 0 ? (long)at - now : null;
            // 반올림하지 않는다. 100은 막혔다는 뜻이다.
            limits.Add(left <= 0 ? new Agent.Limit((int)span, model, 0, null) : new Agent.Limit((int)span, model, (int)Math.Clamp(used, 0, 100), left));
        }
        return limits;
    }

    private static JsonElement? Part(JsonElement? o, string name) => o is { ValueKind: JsonValueKind.Object } e && e.TryGetProperty(name, out var v) ? v : null;
    private static bool Says(JsonElement o, ReadOnlySpan<byte> status) => Part(o, "status") is { ValueKind: JsonValueKind.String } s && s.ValueEquals(status);
    /// <summary>시각으로도 비율로도 말이 되지 않는 수는 없는 것으로 본다.</summary>
    private static double? Number(JsonElement o, string name) => Part(o, name) is { ValueKind: JsonValueKind.Number } v && v.TryGetDouble(out var n) && n is >= -Sane and <= Sane ? n : null;
}
