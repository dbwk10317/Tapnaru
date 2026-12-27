namespace Deck;

/// <summary>
/// USB 장치 하나. 여러 인터페이스로 보이는 장치는 하나로 묶는다.
/// Id는 이 컴퓨터에서의 자리와 제품을 합친 값, Product는 제품만의 값이다. 둘 다 밖으로 내보내지 않는다.
/// </summary>
public sealed record UsbNode(string Id, string? Parent, string Product, IReadOnlyList<string> Kinds)
{
    public bool Is(string kind) => Kinds.Contains(kind);
    public bool Equals(UsbNode? o) => o is not null && Id == o.Id && Parent == o.Parent && Product == o.Product && Kinds.Count == o.Kinds.Count && Kinds.All(o.Is);
    public override int GetHashCode() => Id.GetHashCode(StringComparison.Ordinal);
}

/// <summary>교정으로 정한 기준. 이 컴퓨터에만 저장한다.</summary>
/// <param name="Hub">통째로 움직이는 허브. Basis가 keyboard면 null</param>
public sealed record Boundary(string Cal, string Basis, IReadOnlyList<Boundary.Device> Keyboards, IReadOnlyList<Boundary.Device> Speakers, Boundary.Device? Hub = null)
{
    /// <param name="Only">교정할 때 이 컴퓨터에 같은 제품이 따로 없었다. 그러면 자리가 달라져도 알아본다(노트북의 다른 포트에 꽂은 경우).</param>
    public sealed record Device(string Id, string Product, bool Only);
}

/// <summary>
/// 공유 장치가 지금 이 컴퓨터에 있는지 본다. 교정하는 동안에는 무엇이 함께 움직이는지 찾는다.
/// 시각은 이 컴퓨터의 단조 시계. contract/vectors/usb.json이 기준이다.
/// </summary>
public sealed class UsbWatch(Boundary? saved, Action<FromHost.CalReport> report, Action<Boundary> save)
{
    private IReadOnlyList<UsbNode> tree = [];
    private long gen;
    public Boundary? Boundary { get; private set; } = saved;
    public Usb Usb { get; private set; } = new(saved?.Cal, 0, "unknown", "unknown");
    /// <summary>교정한 자리에 지금 있는 공유 키보드들의 Id</summary>
    public IReadOnlyCollection<string> Keyboards { get; private set; } = [];
    /// <summary>공유 스피커가 지금 붙어 있는가. 교정에서 찾지 못했으면 null</summary>
    public bool? Speaker => Boundary is { Speakers.Count: > 0 } b ? b.Speakers.Any(s => Find(s, tree) is not null) : null;
    /// <summary>지금 붙어 있는 공유 스피커의 Id</summary>
    public string? SpeakerId => Boundary?.Speakers.Select(s => Find(s, tree)).FirstOrDefault(n => n is not null)?.Id;
    /// <summary>공유 장치가 이 컴퓨터에 와 있으니 공유 스피커도 있어야 한다.</summary>
    public bool SpeakerDue => Boundary is { Speakers.Count: > 0 } b && (Usb.Hub == "present" || b.Hub is null && Usb.Keyboard == "on_path");

    /// <summary>
    /// 장치 목록을 새로 읽었다. replugged는 그 사이 떨어졌다 다시 붙은 장치의 id. 목록이 같아도 연결은 끊겼던 것이다.
    /// 돌려주는 값은 <see cref="Usb"/>가 달라졌는지다.
    /// </summary>
    public bool Seen(IReadOnlyList<UsbNode> next, long now, IReadOnlySet<string> replugged)
    {
        var before = tree;
        if (replugged.Count == 0 && (ReferenceEquals(before, next) || before.SequenceEqual(next))) return false;
        tree = next;
        bool moved;
        if (Boundary is not { } b)
        {
            static bool Watched(UsbNode n) => n.Is("hub") || n.Is("keyboard");
            moved = !before.Where(Watched).Select(n => n.Id).ToHashSet().SetEquals(next.Where(Watched).Select(n => n.Id)) || next.Any(n => replugged.Contains(n.Id) && Watched(n));
        }
        else moved = Basis(b, before) != Basis(b, next) || Basis(b, next) is { } id && replugged.Contains(id);
        if (moved) gen++;
        if (run?.Old(now) == true) run = null;
        run?.Changed(now);
        return Refresh();
    }

    private bool Refresh()
    {
        Usb next;
        if (Boundary is not { } b) next = new Usb(null, gen, "unknown", "unknown");
        else
        {
            var hub = Hub(b, tree);
            var here = hub is null ? null : Under(hub.Id, tree);
            Keyboards = hub is null && b.Hub is not null ? [] : [.. b.Keyboards.Select(k => here is null ? Find(k, tree) : here.FirstOrDefault(n => n.Product == k.Product)).OfType<UsbNode>().Select(n => n.Id).Distinct()];
            next = new Usb(b.Cal, gen, b.Hub is null ? "unknown" : hub is not null ? "present" : "absent",
                Keyboards.Count > 0 ? "on_path"
                : hub is not null && tree.Any(n => b.Keyboards.Any(k => k.Product == n.Product)) ? "off_path" : "absent");
        }
        var changed = next != Usb;
        Usb = next;
        return changed;
    }

    private static string? Basis(Boundary b, IReadOnlyList<UsbNode> t) => b.Hub is not null ? Hub(b, t)?.Id : b.Keyboards.Select(k => Find(k, t)).FirstOrDefault(n => n is not null)?.Id;
    private static UsbNode? Find(Boundary.Device d, IReadOnlyList<UsbNode> t) => t.FirstOrDefault(n => n.Id == d.Id) ?? (d.Only ? t.FirstOrDefault(n => n.Product == d.Product) : null);
    /// <summary>다른 포트에 꽂힌 허브는 교정한 키보드까지 그 아래에 있어야 같은 허브로 본다. 나중에 산 같은 허브에 속지 않는다.</summary>
    private static UsbNode? Hub(Boundary b, IReadOnlyList<UsbNode> t)
    {
        if (b.Hub is not { } d) return null;
        return t.FirstOrDefault(n => n.Id == d.Id)
            ?? (d.Only ? t.FirstOrDefault(h => h.Product == d.Product && Under(h.Id, t).Any(n => b.Keyboards.Any(k => k.Product == n.Product))) : null);
    }

    // ── 교정 ──

    private Run? run;
    public long? WakeAt => run?.SettleAt;

    public void Begin(string id, long now) => run = new Run(this, id, now);
    public void Mark(string id, int leg, long now) { if (run?.Id == id) run.Mark(leg, now); }
    public void Tick(long now) => run?.Tick(now);
    /// <summary>통과했으면 기준을 저장한다. 그 밖에는 앞서 쓰던 기준을 그대로 둔다.</summary>
    public bool End(string id, bool accept, string basis)
    {
        if (run is not { } r || r.Id != id) return false;
        run = null;
        if (!accept || r.Boundary(basis) is not { } b) return false;
        Boundary = b; save(b);
        return Refresh();
    }

    /// <summary>교정 한 번. 구간마다 앞 구간이 끝났을 때의 모습과 견준다.</summary>
    private sealed class Run(UsbWatch watch, string id, long at)
    {
        public string Id => id;
        private int leg;
        private IReadOnlyList<UsbNode> from = watch.tree;
        /// <summary>마지막으로 조용했을 때의 모습. 구간은 이 모습에서 끝난다. 다음 전환이 일찍 시작돼도 섞이지 않는다.</summary>
        private IReadOnlyList<UsbNode> calm = watch.tree;
        /// <summary>지금까지의 모든 구간에서 빠짐없이 오간 장치</summary>
        private OrderedDictionary<string, UsbNode>? moving;
        private readonly long startedAt = at;
        private long changedAt = at;
        private bool Calm => ReferenceEquals(calm, watch.tree);
        public long? SettleAt => Calm ? null : changedAt + Limits.Settle;

        public bool Old(long now) => now - startedAt > Limits.Cal;
        public void Changed(long now) { changedAt = now; if (leg > 0) Say(); }
        public void Tick(long now) { if (!Calm && now >= changedAt + Limits.Settle) { calm = watch.tree; if (leg > 0) Say(); } }

        /// <summary>새 구간. 같은 번호가 다시 오면(다시 이어졌다) 견주는 모습은 그대로 두고 지금 모습만 다시 알린다.</summary>
        public void Mark(int next, long now)
        {
            if (next > leg)
            {
                if (leg > 0) { moving = Together(calm); from = calm; }
                leg = next;
            }
            if (!Calm && now >= changedAt + Limits.Settle) calm = watch.tree;
            Say();
        }

        private List<UsbNode> Gained(IReadOnlyList<UsbNode> to) => [.. to.Where(n => !from.Any(x => x.Id == n.Id))];
        private List<UsbNode> Lost(IReadOnlyList<UsbNode> to) => [.. from.Where(n => !to.Any(x => x.Id == n.Id))];
        private OrderedDictionary<string, UsbNode> Together(IReadOnlyList<UsbNode> to)
        {
            var changed = Map(Gained(to).Concat(Lost(to)));
            return moving is null ? changed : Map(moving.Values.Where(n => changed.ContainsKey(n.Id)));
        }
        /// <summary>키보드와 같은 때에 붙고 같은 때에 떨어진 장치만. 공유 장치가 떠날 때 나타나는 것은 다른 일로 움직인 것이다.</summary>
        private OrderedDictionary<string, UsbNode> Shared(IReadOnlyList<UsbNode> to)
        {
            var all = Together(to);
            var here = to.Select(n => n.Id).ToHashSet();
            var keyboards = all.Values.Where(n => n.Is("keyboard")).ToList();
            var key = keyboards.FirstOrDefault(k => Top(k, all) is not null) ?? keyboards.FirstOrDefault();
            return key is null ? all : Map(all.Values.Where(n => here.Contains(n.Id) == here.Contains(key.Id)));
        }
        /// <summary>키보드 위쪽에서 함께 움직인 허브 가운데 가장 위의 것</summary>
        private static UsbNode? Top(UsbNode keyboard, OrderedDictionary<string, UsbNode> among)
        {
            UsbNode? top = null;
            for (var h = keyboard; h.Parent is not null && among.TryGetValue(h.Parent, out var up); h = up) if (up.Is("hub")) top = up;
            return top;
        }
        private static UsbNode? Top(OrderedDictionary<string, UsbNode> among) => among.Values.Where(n => n.Is("keyboard")).Select(k => Top(k, among)).FirstOrDefault(n => n is not null);

        private void Say()
        {
            var m = Shared(watch.tree);
            bool? Has(string kind) => m.Count == 0 ? null : m.Values.Any(n => n.Is(kind));
            watch.Report(new FromHost.CalReport(id, leg, Calm, Count(Gained(watch.tree)), Count(Lost(watch.tree)), m.Count == 0 ? null : Top(m) is not null, Has("keyboard"), Has("speaker"), Has("tablet")));
        }

        public Boundary? Boundary(string basis)
        {
            var m = Shared(calm);
            var all = calm.Concat(from).DistinctBy(n => n.Id).ToList();
            Boundary.Device Device(UsbNode n) => new(n.Id, n.Product, Only: !all.Any(x => x.Product == n.Product && !m.ContainsKey(x.Id)));
            var hub = basis == "hub" ? Top(m) : null;
            if (basis == "hub" && hub is null) return null;
            var keyboards = (hub is null ? m.Values.AsEnumerable() : Under(hub.Id, [.. m.Values])).Where(n => n.Is("keyboard")).Select(Device).ToList();
            if (keyboards.Count == 0) return null;
            return new Boundary(id, basis, keyboards, [.. m.Values.Where(n => n.Is("speaker")).Select(Device)], hub is null ? null : Device(hub));
        }
    }
    private void Report(FromHost.CalReport r) => report(r);

    private static OrderedDictionary<string, UsbNode> Map(IEnumerable<UsbNode> nodes)
    {
        var m = new OrderedDictionary<string, UsbNode>();
        foreach (var n in nodes) m[n.Id] = n;
        return m;
    }
    private static List<UsbNode> Under(string root, IReadOnlyList<UsbNode> nodes)
    {
        var parents = new Dictionary<string, string?>(nodes.Count);
        foreach (var n in nodes) parents[n.Id] = n.Parent;
        bool Below(UsbNode n) { for (var p = n.Parent; p is not null; p = parents.GetValueOrDefault(p)) if (p == root) return true; return false; }
        return [.. nodes.Where(Below)];
    }
    private static CalCount Count(List<UsbNode> nodes)
    {
        int Of(string kind) => nodes.Count(n => n.Is(kind));
        return new CalCount(Of("hub"), Of("keyboard"), Of("mouse"), Of("speaker"), nodes.Count(n => !n.Is("hub") && !n.Is("keyboard") && !n.Is("mouse") && !n.Is("speaker")));
    }
}
