namespace Deck.Pc;

/// <summary>앱 안의 모듈이나 앱의 스크립트 통로와 이어진 줄. 따로 적지 않은 것은 판단하는 스레드에서만 부른다.</summary>
internal interface ILink : IDisposable
{
    /// <summary>앱의 팩 이름</summary>
    string Pack { get; }
    /// <summary>창에 보일 상태. 어느 스레드에서나 읽는다.</summary>
    LinkCard Card { get; }
    /// <summary>켜져 있는 앱 가운데 하나라도 이어져 있다. 어느 스레드에서나 읽는다.</summary>
    bool Up { get; }
    void Begin(Ears to);
    /// <summary>
    /// 이 프로세스의 앱과 이어진 상태와 그 앱의 모드. on(이어져 있다), lost(방금 끊겨서 다시 이어지기를 기다린다), none.
    /// lost인 동안에는 모드에 기대는 동작이 잠긴다. 곧 이어지지 않으면 none이 되어 단축키로 보낸다.
    /// </summary>
    (string State, string? Mode) Of(uint process);
    /// <summary>앱 안에서 바로 실행한다. 결과는 판단하는 스레드에서 한 번 알린다. State가 key면 앱이 지금은 단축키로 받겠다고 한 것이다.</summary>
    void Run(uint process, string action, Action<Done> done);
    IReadOnlyList<Job> Jobs { get; }
    /// <summary>앱의 키 설정에서 읽은 것. 동작 → 단축키. 지웠으면 null</summary>
    IReadOnlyDictionary<string, string?> Keys { get; }
    /// <summary>한 차례의 일이 끝날 때마다 부른다. 태블릿이 붙어 있는가, 지금 앞에 있는 창은 무엇인가</summary>
    void Watch(bool connected, Foreground.Ahead? ahead);
    /// <summary>깔린 앱이 달라졌을 수 있다. 뒤에서 살피고 곧바로 돌아온다. 어느 스레드에서나 부른다.</summary>
    void Look();
    /// <summary>사용자가 카드의 단추(<see cref="LinkCard.Action"/>)를 눌렀다. 뒤에서 하고 곧바로 돌아온다. 어느 스레드에서나 부른다.</summary>
    void Do(string action);
}

/// <summary>다른 앱을 쓰는 동안에도 부릴 수 있는 앱과 이어진 줄. 모두 판단하는 스레드에서만 부른다.</summary>
internal interface ILive : ILink
{
    /// <summary>지금 태블릿에 보일 모습</summary>
    FromHost.Live Now { get; }
    /// <summary>팩 안의 동작 하나. args.On은 바라는 상태다. 결과는 한 번 알린다. 부르는 동안에 알릴 수도 있다.</summary>
    void Press(string name, Args args, Action<Done> done);
    /// <summary>고를 것(장면) 하나의 지금 모습. base64 JPEG를 한 번 알린다. 찍을 수 없으면 null</summary>
    void Shoot(string item, Action<string?> done);
}

/// <summary>연동이 달라진 것을 알리는 곳. 모두 어느 스레드에서나 부른다.</summary>
/// <param name="Post">판단하는 스레드에 일을 맡긴다.</param>
/// <param name="Linked">이어지거나 끊겼다. 모드가 바뀌었다.</param>
/// <param name="Jobs">앱이 하는 일이 달라졌다.</param>
/// <param name="Keys">앱의 키 설정이 달라졌다.</param>
/// <param name="Card">창에 보일 상태가 달라졌다.</param>
/// <param name="Live"><see cref="ILive.Now"/>가 달라졌다. 판단하는 스레드에서만 부른다.</param>
internal sealed record Ears(Action<Action> Post, Action Linked, Action Jobs, Action Keys, Action Card, Action? Live = null)
{
    /// <summary>판단하는 스레드에서 나중에 한다.</summary>
    public void After(int ms, Action work) => _ = Task.Delay(ms + 20).ContinueWith(_ => Post(work), TaskScheduler.Default);
}

/// <summary>창에 보일 연동의 상태(contract/host-ui.ts의 AppLink)</summary>
/// <param name="State">not_found, not_installed, installed, connected, outdated, failed, off</param>
/// <param name="Steps">지금 하고 있는 일이나 사용자가 직접 해야 하는 일</param>
/// <param name="Action">지금 누를 수 있는 단추. install, update, remove, enable, disable, cancel. 없으면 null</param>
internal sealed record LinkCard(string Id, string Name, string State, string? Version = null, string? AppVersion = null, Text? Steps = null, string? Action = null)
{
    /// <summary>태블릿에 알릴 말(contract/protocol.ts의 Apps). 사용자가 이 컴퓨터에서 할 일이 남아 있으면 저절로 이어지지 않는다.</summary>
    public string? Told(bool up) => up ? "on" : State switch { "not_found" => null, "not_installed" => "setup", "installed" or "outdated" or "connected" when Steps is null => "wait", _ => "off" };
}
