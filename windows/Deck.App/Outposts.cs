using System.Net;
using System.Net.Http.Headers;

namespace Deck.Pc;

/// <summary>
/// 사용자가 지켜보기로 한 폴더와 주소. 태블릿이 붙어 있는 동안에만 가끔 살핀다. 멈춘 공유 폴더에 물으면 오래 돌아오지 않으므로 하나씩 따로 묻고,
/// 돌아올 때까지 그 폴더에는 다시 묻지 않는다.
/// 태블릿에는 이름과 상태만 간다.
/// </summary>
internal sealed class Outposts : IDisposable
{
    private const int Every = 30_000, Patience = 8000, Sluggish = 3000;
    private static readonly Text Slow = App.Say("monitorSlow"), Full = App.Say("monitorFull");

    private sealed class Post(Settings.Watched what)
    {
        public Settings.Watched What = what; public Node Seen = new(what.Id, what.Name, "unknown", null, null, null);
        /// <summary>마지막으로 물은 때와 답을 받은 때</summary>
        public long At = long.MinValue / 2; public long? Told; public bool Asking;
    }
    private readonly Action changed;
    private readonly HttpClient web;
    private readonly Lock gate = new();
    private readonly CancellationTokenSource stop = new();
    private List<Post> posts = [];
    /// <summary>폴더가 있는가, 그 드라이브를 몇 % 썼는가. 오래 걸릴 수 있다.</summary>
    internal Func<string, (bool There, int? Used)> Folder { get; init; } = Peek;

    /// <param name="changed">하나를 다시 살폈거나 목록이 달라졌다. 다른 스레드에서 부른다.</param>
    public Outposts(Action changed)
    {
        this.changed = changed;
        // 살아 있는지만 본다. 다른 주소로 옮겨 가라는 답도 살아 있다는 뜻이라 따라가지 않는다. HTTPS 인증서는 운영체제의 신뢰 설정을 따른다.
        web = new HttpClient(new SocketsHttpHandler { AllowAutoRedirect = false, UseCookies = false, UseProxy = false, ConnectTimeout = TimeSpan.FromSeconds(5) })
            { Timeout = TimeSpan.FromMilliseconds(Patience) };
        web.DefaultRequestHeaders.UserAgent.Add(new ProductInfoHeaderValue("Mozilla", "5.0"));
    }
    public void Dispose() { stop.Cancel(); web.Dispose(); }

    /// <summary>지켜볼 수 있는 웹 주소. http와 https만 받는다. 주소에 적은 암호는 받지 않는다. 창의 webAddress(contract/host-ui.ts)를 지나 온 것도 다시 본다.</summary>
    internal static Uri? Address(string text) =>
        text.Length <= HostLimits.Url && Uri.TryCreate(text, UriKind.Absolute, out var u) && u.Scheme is "http" or "https" && u.Host.Length > 0 && u.UserInfo.Length == 0 ? u : null;

    /// <summary>같은 곳이면 살피던 것을 이어 간다.</summary>
    public void Set(IReadOnlyList<Settings.Watched> list)
    {
        lock (gate) posts = [.. list.Select(w => { if (posts.Find(p => p.What.Id == w.Id && p.What.Where == w.Where && p.What.Kind == w.Kind) is not { } old) return new Post(w); old.What = w; return old; })];
        changed();
    }
    /// <summary>마지막으로 살핀 상태. AgeMs는 부른 순간의 값이고, 아직 답을 받지 못했으면 null이다.</summary>
    public IReadOnlyList<Node> List() { lock (gate) { var now = Environment.TickCount64; return [.. posts.Select(p => p.Seen with { Name = p.What.Name, AgeMs = now - p.Told })]; } }

    /// <summary>살필 때가 된 것을 살핀다. 자주 불러도 된다.</summary>
    public void Look()
    {
        List<(Post Post, Settings.Watched What)> due; var now = Environment.TickCount64;
        lock (gate) { due = [.. posts.Where(p => !p.Asking && now - p.At >= Every).Select(p => (p, p.What))]; foreach (var (p, _) in due) { p.Asking = true; p.At = now; } }
        foreach (var (p, what) in due) _ = Visit(p, what);
    }
    private async Task Visit(Post p, Settings.Watched w)
    {
        var look = w.Kind == "web" ? Knock(w) : Aside.Run(() => Open(w));
        if (await Task.WhenAny(look, Task.Delay(Patience)).ConfigureAwait(false) != look) Tell(p, new Node(w.Id, w.Name, "down", null, Slow, null));
        Tell(p, await look.ConfigureAwait(false));
        lock (gate) p.Asking = false;
    }
    /// <summary>그대로여도 알린다. 언제 살핀 것인지가 새로워졌다.</summary>
    private void Tell(Post p, Node seen)
    {
        lock (gate) { p.Seen = seen; p.Told = Environment.TickCount64; }
        if (!stop.IsCancellationRequested) changed();
    }

    private async Task<Node> Knock(Settings.Watched w)
    {
        var began = Environment.TickCount64;
        try
        {
            using var r = await web.GetAsync(w.Where, HttpCompletionOption.ResponseHeadersRead, stop.Token).ConfigureAwait(false);
            var slow = Environment.TickCount64 - began > Sluggish;
            if (r.StatusCode < HttpStatusCode.InternalServerError) return new Node(w.Id, w.Name, slow ? "warn" : "ok", null, slow ? Slow : null, null);
            var code = ((int)r.StatusCode).ToString(System.Globalization.CultureInfo.InvariantCulture);
            return new Node(w.Id, w.Name, "down", null, App.Say("httpStatus").Map(t => t.Replace("{code}", code)), null);
        }
        catch (HttpRequestException e) when (e.HttpRequestError == HttpRequestError.SecureConnectionError)
        {
            return new Node(w.Id, w.Name, "down", null, App.Say("secureConnection"), null);
        }
        catch (Exception e) when (e is HttpRequestException or OperationCanceledException or InvalidOperationException or UriFormatException or NotSupportedException) { return new Node(w.Id, w.Name, "down", null, null, null); }
    }
    private Node Open(Settings.Watched w)
    {
        var began = Environment.TickCount64; var (there, used) = Folder(w.Where);
        if (!there) return new Node(w.Id, w.Name, "down", null, null, null);
        var warn = used >= 95 ? Full : Environment.TickCount64 - began > Sluggish ? Slow : null;
        return new Node(w.Id, w.Name, warn is null ? "ok" : "warn", used, warn, null);
    }
    private static (bool There, int? Used) Peek(string folder) =>
        !Directory.Exists(folder) ? (false, null)
        : (true, Windows.Win32.PInvoke.GetDiskFreeSpaceEx(folder.EndsWith('\\') ? folder : folder + "\\", out _, out var total, out var free) && total > 0 ? (int)Math.Round(100.0 * (total - free) / total) : null);
}
