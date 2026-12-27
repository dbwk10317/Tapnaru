using System.Net;

namespace Deck.Pc;

/// <summary>프로그램의 부품을 이어 붙인다. 창이 없어도 돈다.</summary>
internal sealed class Body : IDisposable
{
    public Vault Vault { get; }
    public Setup Setup { get; }
    public Identity Identity { get; }
    public Net Net { get; }
    public IReadOnlyList<ILink> Links { get; } = [];
    public Runner Runner { get; }
    public Door Door { get; }
    /// <summary>지켜보는 장비의 마지막 상태</summary>
    public IReadOnlyList<Node> Nodes => desk?.Nodes ?? [];
    /// <summary>창이 열려 있다.</summary>
    public bool Shown { set { if (desk is not null) desk.Shown = value; if (value) Look(); } }
    private readonly Desk? desk;
    private readonly Programs programs;
    private readonly Server server;
    private readonly Timer settled;

    /// <summary>방화벽, 주소, 연동, 지켜보는 장비 가운데 달라진 것이 있다. 여러 스레드에서 부른다.</summary>
    public event Action? Changed;

    /// <param name="folder">설정을 두는 곳</param>
    /// <param name="key">키 저장소에서 이 컴퓨터의 신원을 부르는 이름</param>
    /// <param name="only">시험할 때 이 컴퓨터 안에서만 쓰는 주소</param>
    /// <param name="sim">진짜 Windows 대신 쓸 흉내</param>
    public Body(string folder, string key, IPAddress? only = null, IDesk? sim = null)
    {
        Vault = new Vault(folder);
        Setup = new Setup(Vault, HostWire.Tidy(Environment.MachineName, 32) is { Length: > 0 } n ? n : "PC");
        Identity = new Identity(key);
        // 네트워크가 바뀌면 방화벽의 종류도 달라질 수 있다. 여러 번 이어서 바뀌므로 잠잠해진 뒤에 본다.
        settled = new Timer(_ => Door?.Look());
        Net = new Net(() => { Runner?.Changed(); settled.Change(1500, Timeout.Infinite); Changed?.Invoke(); }, only);
        programs = new Programs(Setup.Now.Salt, () => { Runner?.AppsChanged(); Look(); });
        Links = sim is null ? [new BlenderLink(folder, () => programs.Places("blender")), new ResolveLink(folder, () => programs.Places("resolve"), Setup), new ObsLink(() => programs.Places("obs"), Setup)] : [];
        if (sim is null) desk = new Desk(Setup, Net, programs, Links) { Observed = () => Changed?.Invoke() };
        Runner = new Runner(sim ?? desk!, Identity.Spki, Vault);
        server = new Server(Identity, Runner.OnThread, Runner.Connect, Net.Ours);
        Door = new Door(server, Net, Setup, only, () => Changed?.Invoke());
        // 다 이어 붙이기 전에 다른 스레드에서 온 알림은 듣지 못했다. 한 번 새로 읽는다.
        Runner.AppsChanged(); Runner.Changed();
        Door.Look();
    }
    /// <summary>깔린 앱이 달라졌을 수 있다.</summary>
    private void Look() { foreach (var l in Links) l.Look(); }
    /// <summary>태블릿에 알리고, 밀린 저장을 마치고 끝낸다.</summary>
    public void Dispose()
    {
        settled.Dispose(); Net.Dispose(); Door.Dispose(); Runner.Dispose(); server.Dispose(); programs.Dispose(); Vault.Dispose(); Identity.Dispose();
    }
}
