using System.Net;
using System.Net.NetworkInformation;
using System.Net.Sockets;

namespace Deck.Pc;

/// <summary>태블릿이 들어오는 길 하나. 네트워크 어댑터(GUID) 하나와 그 집 안 주소들이다.</summary>
internal sealed record Lane(string Adapter, IReadOnlyList<IPAddress> At);

/// <summary>태블릿이 찾아올 수 있는 주소. 집 안 주소만 쓴다. VPN과 가상 어댑터는 뺀다.</summary>
internal sealed class Net : IDisposable
{
    private static readonly (uint Net, int Bits)[] Private = [(0x0A000000, 8), (0xAC100000, 12), (0xC0A80000, 16)];
    private readonly Action changed;
    private readonly IPAddress? only;
    private volatile IReadOnlyList<Lane> lanes = [];
    /// <summary>방화벽이 막는 어댑터</summary>
    private volatile IReadOnlyList<string> shut = [];
    private int port;
    private volatile bool open = true;

    /// <summary>주소:포트 넷까지. 인터넷으로 나가는 어댑터의 것이 앞에 온다. 방화벽이 막는 길의 것은 뺀다. 모두 막혔으면 열린 뒤에 쓸 수 있게 다 말한다.</summary>
    public IReadOnlyList<string> Addresses => port == 0 ? [] : only is not null ? [$"{only}:{port}"] : [.. (Free is { Count: > 0 } free ? free : lanes).SelectMany(w => w.At).Distinct().Take(4).Select(a => $"{a}:{port}")];
    /// <summary>집 안 네트워크로 이어진 길. 막힌 것도 있다.</summary>
    public IReadOnlyList<Lane> Lanes => lanes;
    private List<Lane> Free => [.. lanes.Where(w => !shut.Contains(w.Adapter))];
    /// <summary>ready, offline, blocked(방화벽이 모든 길을 막는다)</summary>
    public string State => only is null && lanes.Count == 0 ? "offline" : open ? "ready" : "blocked";
    /// <summary>이 주소로 들어온 연결만 받는다.</summary>
    public bool Ours(IPAddress a) => only is not null ? IPAddress.IsLoopback(a) : Free.Any(w => w.At.Contains(a));

    /// <param name="changed">주소가 달라졌다. 다른 스레드에서 부른다.</param>
    /// <param name="only">시험할 때 이 컴퓨터 안에서만 쓰는 주소</param>
    public Net(Action changed, IPAddress? only = null)
    {
        this.changed = changed;
        this.only = only;
        if (only is not null) return;
        Look(); NetworkChange.NetworkAddressChanged += Moved;
    }
    public void Dispose() => NetworkChange.NetworkAddressChanged -= Moved;

    /// <summary>문을 연 포트와, 들어올 길이 하나라도 있는지와, 방화벽이 막는 어댑터</summary>
    public void Opened(int port, bool open, IReadOnlyList<string> shut)
    {
        var moved = this.port != port || this.open != open || !this.shut.SequenceEqual(shut);
        (this.port, this.open, this.shut) = (port, open, shut);
        if (moved) changed();
    }

    private void Moved(object? sender, EventArgs e) => Look();
    private void Look()
    {
        var now = Find(); var was = lanes;
        if (now.Count == was.Count && now.Zip(was).All(x => x.First.Adapter == x.Second.Adapter && x.First.At.SequenceEqual(x.Second.At))) return;
        lanes = now; changed();
    }
    /// <summary>집 안 주소가 있는 어댑터들. 인터넷으로 나가는 것이 앞에 온다.</summary>
    internal static IReadOnlyList<Lane> Find()
    {
        var all = new List<(Lane Lane, bool Out, bool Air)>();
        try
        {
            foreach (var n in NetworkInterface.GetAllNetworkInterfaces())
            {
                if (n.OperationalStatus != OperationalStatus.Up || n.NetworkInterfaceType is not (NetworkInterfaceType.Ethernet or NetworkInterfaceType.GigabitEthernet or NetworkInterfaceType.Wireless80211)) continue;
                var p = n.GetIPProperties(); var way = p.GatewayAddresses.Any(g => g.Address.AddressFamily == AddressFamily.InterNetwork && !g.Address.Equals(IPAddress.Any));
                if (p.UnicastAddresses.Select(a => a.Address).Where(Home).ToList() is { Count: > 0 } at) all.Add((new Lane(n.Id, at), way, n.NetworkInterfaceType == NetworkInterfaceType.Wireless80211));
            }
        }
        catch (NetworkInformationException) { }
        return Pick(all);
    }
    /// <summary>
    /// 바깥으로 나가는 길(Out)이 없는 유선 어댑터는 대개 가상 컴퓨터의 것이다. 진짜 길이 하나라도 있으면 쓰지 않는다.
    /// 무선(Air)은 남긴다. 이 컴퓨터가 연 핫스팟은 바깥으로 나가는 길이 적혀 있지 않지만 태블릿이 거기에 붙는다.
    /// </summary>
    internal static IReadOnlyList<Lane> Pick(IReadOnlyList<(Lane Lane, bool Out, bool Air)> all) => [.. all.Where(x => x.Out || x.Air || !all.Any(y => y.Out)).OrderBy(x => x.Out ? 0 : 1).Select(x => x.Lane)];
    internal static bool Home(IPAddress a)
    {
        if (a.AddressFamily != AddressFamily.InterNetwork) return false;
        var b = a.GetAddressBytes(); var n = (uint)(b[0] << 24 | b[1] << 16 | b[2] << 8 | b[3]);
        return Private.Any(p => n >> (32 - p.Bits) == p.Net >> (32 - p.Bits));
    }
}
