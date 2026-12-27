using System.Net;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Threading.Channels;

namespace Deck.Pc;

/// <summary>통로로 이어진 모듈 하나. 보내는 것은 어느 스레드에서나 한다.</summary>
internal interface IInlaid { void Send(JsonObject message); void Close(); }
/// <summary>모듈이 하는 말을 듣는 쪽. 판단하는 스레드에서만 부른다.</summary>
internal interface IInlaidEar { void Hear(JsonObject message); void Closed(); }

/// <summary>
/// 앱 안의 모듈이 붙는 통로. 이 컴퓨터 안에서만 열리고, 사용자 폴더의 파일에 적힌 열쇠를 아는 프로그램만 통과한다.
/// 서로 열쇠를 안다는 증거만 보인다. 한 줄에 JSON 하나씩 주고받는다. 규약은 addons/blender/wire.py와 같다.
/// </summary>
internal sealed class Inlet : IDisposable
{
    private const int Greeting = 3000, Longest = 64 * 1024, Doorstep = 8;
    private readonly string file, key = Chance.Text(43);
    private readonly TcpListener door = new(IPAddress.Loopback, 0) { ExclusiveAddressUse = true };
    private readonly CancellationTokenSource stop = new();
    private readonly Action<Action> post;
    private readonly Func<IInlaid, JsonObject, IInlaidEar?> connect;
    private readonly SemaphoreSlim step = new(Doorstep);

    /// <param name="file">포트와 열쇠를 적어 둘 파일. 이 사용자만 읽을 수 있는 폴더에 있어야 한다.</param>
    /// <param name="connect">열쇠를 확인한 모듈과 그 인사말. 판단하는 스레드에서 부른다. 받지 않으려면 null</param>
    public Inlet(string file, Action<Action> post, Func<IInlaid, JsonObject, IInlaidEar?> connect)
    {
        this.file = file; this.post = post; this.connect = connect;
        door.Start(Doorstep);
        var text = new JsonObject { ["port"] = ((IPEndPoint)door.LocalEndpoint).Port, ["key"] = key }.ToJsonString();
        File.WriteAllText(file + ".new", text); File.Move(file + ".new", file, true);
        _ = Accept();
    }
    public void Dispose()
    {
        stop.Cancel(); door.Dispose();
        // 뒤에 켜진 프로그램이 적어 둔 것이면 남긴다.
        try { if (File.ReadAllText(file).Contains(key, StringComparison.Ordinal)) File.Delete(file); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }

    internal static string Prove(string key, string who, string first, string second) => Proof.Encode(HMACSHA256.HashData(Encoding.UTF8.GetBytes(key), Encoding.UTF8.GetBytes(string.Join('\n', "deck.link.1", who, first, second))));

    private async Task Accept()
    {
        while (true)
        {
            Socket s;
            try { await step.WaitAsync(stop.Token).ConfigureAwait(false); s = await door.AcceptSocketAsync(stop.Token).ConfigureAwait(false); }
            catch (Exception e) when (e is ObjectDisposedException or OperationCanceledException or InvalidOperationException) { return; }
            catch (SocketException) { step.Release(); await Task.Delay(50).ConfigureAwait(false); continue; }
            _ = Task.Run(() => Serve(s));
        }
    }
    private async Task Serve(Socket s)
    {
        var line = new Line(s); JsonObject? hello = null;
        try
        {
            s.NoDelay = true;
            using var limit = CancellationTokenSource.CreateLinkedTokenSource(stop.Token); limit.CancelAfter(Greeting);
            hello = await Greet(line, limit.Token).ConfigureAwait(false);
        }
        catch (Exception e) when (Broken(e)) { }
        finally { step.Release(); }
        if (hello is not null) await line.Run(post, l => connect(l, hello), stop.Token).ConfigureAwait(false);
        s.Dispose();
    }
    /// <summary>열쇠를 아는 상대의 인사말. 아니면 null</summary>
    private async Task<JsonObject?> Greet(Line line, CancellationToken limit)
    {
        var mine = Chance.Text(24);
        await line.Say(new JsonObject { ["t"] = "hello", ["v"] = 1, ["n"] = mine }, limit).ConfigureAwait(false);
        if (await line.Next(limit).ConfigureAwait(false) is not { } m || Str(m, "n") is not { } theirs || Str(m, "proof") is not { } proof) return null;
        if (!CryptographicOperations.FixedTimeEquals(Encoding.UTF8.GetBytes(proof), Encoding.UTF8.GetBytes(Prove(key, "addon", mine, theirs)))) return null;
        await line.Say(new JsonObject { ["t"] = "ready", ["proof"] = Prove(key, "host", theirs, mine) }, limit).ConfigureAwait(false);
        return m;
    }

    internal static string? Str(JsonObject m, string name) => m[name] is JsonValue v && v.TryGetValue(out string? s) ? s : null;
    internal static long? Num(JsonObject m, string name) => m[name] is JsonValue v && v.TryGetValue(out long n) ? n : null;
    private static bool Broken(Exception e) => e is IOException or SocketException or OperationCanceledException or ObjectDisposedException or JsonException or InvalidOperationException or ArgumentException;

    private sealed class Line(Socket socket) : IInlaid
    {
        private readonly Channel<JsonObject> outbox = Channel.CreateBounded<JsonObject>(new BoundedChannelOptions(256) { SingleReader = true, FullMode = BoundedChannelFullMode.DropWrite });
        private readonly byte[] b = new byte[Longest];
        /// <summary>이름이 두 번 나오는 객체는 꺼내 쓸 때에야 오류가 난다. 읽을 때 거른다.</summary>
        private static readonly JsonDocumentOptions Strict = new() { AllowDuplicateProperties = false };
        private int from, to;

        public void Send(JsonObject message) => outbox.Writer.TryWrite(message);
        public void Close() => outbox.Writer.TryComplete();

        public async Task Say(JsonObject m, CancellationToken stop)
        {
            var text = Encoding.UTF8.GetBytes(m.ToJsonString() + "\n");
            for (var n = 0; n < text.Length;) n += await socket.SendAsync(text.AsMemory(n), stop).ConfigureAwait(false);
        }
        /// <summary>다음 줄. 끊겼거나 너무 길면 null</summary>
        public async Task<JsonObject?> Next(CancellationToken stop)
        {
            while (true)
            {
                var end = b.AsSpan(from, to - from).IndexOf((byte)'\n');
                if (end >= 0) { var m = JsonNode.Parse(b.AsSpan(from, end), null, Strict) as JsonObject; from += end + 1; return m ?? throw new JsonException(); }
                if (from > 0) { b.AsSpan(from, to - from).CopyTo(b); to -= from; from = 0; }
                if (to == b.Length) return null;
                var got = await socket.ReceiveAsync(b.AsMemory(to), stop).ConfigureAwait(false);
                if (got == 0) return null;
                to += got;
            }
        }
        public async Task Run(Action<Action> post, Func<IInlaid, IInlaidEar?> connect, CancellationToken stop)
        {
            IInlaidEar? ear = null;
            using var both = CancellationTokenSource.CreateLinkedTokenSource(stop);
            post(() => { ear = connect(this); if (ear is null) Close(); });
            async Task Read() { try { while (await Next(both.Token).ConfigureAwait(false) is { } m) post(() => ear?.Hear(m)); } catch (Exception e) when (Broken(e)) { } }
            async Task Write() { try { await foreach (var m in outbox.Reader.ReadAllAsync(both.Token).ConfigureAwait(false)) await Say(m, both.Token).ConfigureAwait(false); } catch (Exception e) when (Broken(e)) { } }
            var read = Read(); var write = Write();
            await Task.WhenAny(read, write).ConfigureAwait(false);
            await both.CancelAsync().ConfigureAwait(false);
            await Task.WhenAll(read, write).ConfigureAwait(false);
            post(() => ear?.Closed());
        }
    }
}
