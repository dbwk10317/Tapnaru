using System.Net;
using Windows.Win32.Foundation;

namespace Deck.Pc;

/// <summary>
/// 태블릿이 들어오는 문. 방화벽이 막고 있으면 열지 않는다. 막힌 채로 열면 Windows가 묻는 창을 띄우고, 거기서 취소하면 막는 규칙이 생긴다.
/// 방화벽을 읽는 데 시간이 걸리므로 뒤에서 살피고, 한 번에 하나씩 한다.
/// </summary>
internal sealed class Door : IDisposable
{
    private readonly Server server;
    private readonly Net net;
    private readonly Setup setup;
    private readonly IPAddress? only;
    private readonly Beacon beacon = new();
    private readonly SemaphoreSlim turn = new(1);
    private readonly Action changed;
    /// <summary>
    /// 네트워크의 종류는 주소가 정해지고 몇 초 뒤에야 정해지고 사용자가 바꾸기도 하는데, 그때는 주소가 바뀌었다는 알림이 오지 않는다. 가끔 보고 달라졌으면 방화벽을 다시 본다.
    /// </summary>
    private readonly Timer again;
    private const int Soon = 3000, Rarely = 30_000;
    private IReadOnlyList<int?> kinds = [];
    /// <summary>listening: 문을 열어 두었다. lacking: 열려던 주소 가운데 열지 못한 것이 있어 조금 뒤에 다시 해 본다.</summary>
    private bool listening, lacking, gone;

    /// <summary>방화벽이 태블릿을 들여보내는가. open, partly(이 컴퓨터가 쓰는 네트워크 가운데 일부에서만 막는다), blocked. 아직 모르거나 알 수 없으면 null</summary>
    public string? Entry { get; private set; }
    /// <summary>정해 둔 포트를 모두 다른 프로그램이 쓰고 있다.</summary>
    public bool Full { get; private set; }

    /// <param name="only">시험할 때 이 컴퓨터 안에서만 쓰는 주소</param>
    /// <param name="changed">달라졌다. 다른 스레드에서 부른다.</param>
    public Door(Server server, Net net, Setup setup, IPAddress? only, Action changed)
    {
        this.server = server; this.net = net; this.setup = setup; this.only = only; this.changed = changed;
        again = new Timer(_ => { if (lacking || !Firewall.Kinds(net.Lanes).SequenceEqual(kinds)) Look(); });
    }
    public void Dispose() { turn.Wait(); gone = true; again.Dispose(); beacon.Dispose(); server.Shut(); turn.Release(); }

    /// <summary>방화벽을 다시 보고 그에 맞게 연다. 이미 이어진 태블릿은 끊지 않는다.</summary>
    public Task Look() => Task.Run(async () =>
    {
        await turn.WaitAsync().ConfigureAwait(false);
        try
        {
            if (gone) return;
            var before = (Entry, Full); var lanes = net.Lanes; IReadOnlyList<bool>? open = null;
            if (only is null) { kinds = Firewall.Kinds(lanes); open = Firewall.Open(Environment.ProcessPath!, App.Ports, lanes, kinds); }
            var (want, shut) = only is null ? Plan(lanes, open) : ([only], []);
            Entry = Sum(open);
            // 쓰던 포트를 먼저 연다. 태블릿이 기억하는 주소가 그대로 맞는다.
            var at = server.Open(want, server.Port > 0 ? App.Ports.Prepend(server.Port) : only is null ? App.Ports : [0], out var busy);
            Full = busy; listening = at.Count > 0; lacking = at.Count < want.Count;
            net.Opened(server.Port, want.Count > 0, shut);
            Tell();
            if (before != (Entry, Full)) changed();
            if (only is null) { var next = want.Count == 0 || lacking && !Full ? Soon : Rarely; again.Change(next, next); }
        }
        finally { turn.Release(); }
    });
    /// <param name="open">길마다 들어올 수 있는가</param>
    internal static string? Sum(IReadOnlyList<bool>? open) => open is null ? null : open.All(x => x) ? "open" : open.Contains(true) ? "partly" : "blocked";
    /// <summary>
    /// 문을 열 주소와 막힌 어댑터. 막힌 길이 없거나 방화벽을 읽을 수 없으면 모든 주소로 연다. 주소가 바뀌어도 그대로 열려 있다.
    /// 막힌 길이 있으면 열린 길의 주소로만 연다. 막힌 길에까지 열면 그 길 때문에 Windows가 묻는다. 모두 막혔으면 열지 않는다.
    /// </summary>
    /// <param name="open">길마다 들어올 수 있는가. 길이 없으면 앞으로 생길 길 하나에 대한 답이다.</param>
    internal static (IReadOnlyList<IPAddress> At, IReadOnlyList<string> Shut) Plan(IReadOnlyList<Lane> lanes, IReadOnlyList<bool>? open)
    {
        if (open is null || open.All(x => x)) return ([IPAddress.Any], []);
        var shut = lanes.Where((_, i) => !open[i]).ToList();
        return ([.. lanes.Except(shut).SelectMany(w => w.At)], [.. shut.Select(w => w.Adapter)]);
    }
    /// <summary>이름이 달라졌으면 다시 알린다.</summary>
    public void Tell() { if (only is null) beacon.Set(listening ? (setup.Now.Id, setup.Now.Name, server.Port) : null); }

    /// <summary>관리자 승인을 묻고 방화벽을 연다. 바꾸지 못했으면 false. 사용자가 거절한 것은 실패가 아니다.</summary>
    public async Task<bool> Allow(HWND owner)
    {
        var done = await Aside.Run(() => Firewall.Allow(owner)).ConfigureAwait(false);
        await Look().ConfigureAwait(false);
        return done != false;
    }
}
