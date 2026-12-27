using System.Text;

namespace Deck.Pc;

/// <summary>
/// 설정 파일. 새 내용을 옆에 다 쓰고 디스크에 닿은 것을 읽어 확인한 뒤 이름을 바꾼다. 앞의 정상 파일을 하나 더 둔다.
/// 쓰는 일은 전용 스레드가 하고, 같은 파일에 밀린 것이 있으면 마지막 것만 쓴다.
/// </summary>
internal sealed class Vault : IDisposable
{
    private readonly string folder;
    private readonly Thread thread;
    private readonly AutoResetEvent signal = new(false);
    private readonly ManualResetEventSlim idle = new(true);
    private readonly Lock gate = new();
    private readonly HashSet<string> waiting = [];
    /// <summary>맡았지만 아직 디스크에 온전히 닿지 않은 내용. 쓰지 못한 것도 남는다.</summary>
    private readonly Dictionary<string, string> kept = [];
    private volatile bool stop;

    /// <summary>쓰지 못했다. 다음에 저장할 때 다시 시도한다. 전용 스레드에서 부른다. 처음 켤 때처럼 듣는 곳보다 먼저 실패한 것은 정하자마자 그 자리에서 알린다.</summary>
    public Action<Exception>? Failed
    {
        get { lock (gate) return failed; }
        set { Exception? late = null; lock (gate) { failed = value; if (value is not null) (late, unheard) = (unheard, null); } if (late is not null) value!(late); }
    }
    private Action<Exception>? failed;
    private Exception? unheard;

    public Vault(string folder)
    {
        this.folder = folder; Directory.CreateDirectory(folder);
        thread = new Thread(Run) { IsBackground = true, Name = "저장" }; thread.Start();
    }
    /// <summary>밀린 것을 모두 쓰고 끝낸다.</summary>
    public void Dispose() { stop = true; signal.Set(); thread.Join(3000); }

    public void Save(string name, string text) { lock (gate) { kept[name] = text; waiting.Add(name); idle.Reset(); } signal.Set(); }
    /// <summary>밀린 것이 디스크에 닿을 때까지 기다린다.</summary>
    public bool Flush(int ms) => idle.Wait(ms);

    private string At(string name) => Path.Combine(folder, name + ".json");

    /// <summary>마지막 정상 내용. 처음이거나 둘 다 읽을 수 없으면 null. 읽을 수 없는 파일은 지우지 않고 옆에 남긴다.</summary>
    /// <param name="read">내용이 망가졌으면 null을 돌려준다.</param>
    public T? Load<T>(string name, Func<string, T?> read) where T : class
    {
        // 아직 디스크에 닿지 않았거나 쓰지 못한 것이 있으면 그것이 마지막 내용이다. 디스크에 있는 것은 옛것이다. 다시 시작해도 뺀 태블릿이 되살아나지 않는다.
        idle.Wait(2000); string? text; lock (gate) kept.TryGetValue(name, out text);
        if (text != null && read(text) is { } held) return held;
        foreach (var path in new[] { At(name), At(name) + ".bak" })
        {
            try
            {
                if (!File.Exists(path)) continue;
                if (read(File.ReadAllText(path, Strict)) is { } value) return value;
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException or DecoderFallbackException) { }
            try { File.Copy(path, $"{path}.{DateTime.UtcNow:yyyyMMddHHmmss}.unread", true); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        }
        return null;
    }
    private static readonly UTF8Encoding Strict = new(false, true);

    private void Run()
    {
        while (true)
        {
            signal.WaitOne();
            // 쓰는 사이에 또 맡았으면 그것이 마지막 내용이다. 내용이 같아도 다음 차례가 읽는다.
            while (Next() is var (name, text)) if (Write(name, text)) lock (gate) if (!waiting.Contains(name)) kept.Remove(name);
            lock (gate) { if (waiting.Count > 0) continue; idle.Set(); if (stop) return; }
        }
    }
    private (string Name, string Text)? Next() { lock (gate) { if (waiting.FirstOrDefault() is not { } name) return null; waiting.Remove(name); return (name, kept[name]); } }
    private void Fell(Exception e) { Action<Exception>? to; lock (gate) { to = failed; if (to is null) unheard = e; } to?.Invoke(e); }
    private bool Write(string name, string text)
    {
        var path = At(name); var next = path + ".new";
        try
        {
            using (var f = new FileStream(next, FileMode.Create, FileAccess.Write, FileShare.None, 4096, FileOptions.WriteThrough)) { f.Write(Strict.GetBytes(text)); f.Flush(true); }
            if (File.ReadAllText(next, Strict) != text) throw new IOException("쓴 것과 읽은 것이 다르다");
            if (File.Exists(path)) File.Replace(next, path, path + ".bak", true); else File.Move(next, path);
            return true;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or DecoderFallbackException or EncoderFallbackException) { Fell(e); return false; }
    }
}
