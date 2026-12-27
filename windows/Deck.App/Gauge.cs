using System.Runtime.InteropServices;
using Windows.Win32;
using Windows.Win32.System.SystemInformation;

namespace Deck.Pc;

/// <summary>부하와 온도. 태블릿이 보고 있는 동안에만 1초마다 잰다. 재는 일이 판단을 늦추지 않게 따로 스레드를 둔다.</summary>
internal sealed unsafe class Gauge : IDisposable
{
    private const int Every = 1000, Lull = 4000;
    private readonly Thread thread;
    private readonly AutoResetEvent wake = new(false);
    private readonly string drive = Path.GetPathRoot(Environment.SystemDirectory)!;
    private volatile Metrics? now;
    private long askedAt = long.MinValue / 2;
    private volatile bool stop;
    private (ulong Idle, ulong All) before;

    public Gauge() { thread = new Thread(Run) { IsBackground = true, Name = "부하", Priority = ThreadPriority.BelowNormal }; thread.Start(); }
    public void Dispose() { stop = true; wake.Set(); thread.Join(1000); }

    /// <summary>마지막으로 잰 값. 한동안 묻지 않았으면 다음 물음부터 새 값이 나온다.</summary>
    public Metrics Read()
    {
        var t = Environment.TickCount64; var asleep = t - Interlocked.Exchange(ref askedAt, t) > Lull;
        if (asleep) { now = null; wake.Set(); }
        return now ?? new Metrics();
    }

    private void Run()
    {
        using var gpu = Nvidia.Find();
        while (!stop)
        {
            if (Environment.TickCount64 - Interlocked.Read(ref askedAt) > Lull) { wake.WaitOne(); Load(); wake.WaitOne(200); continue; }
            now = new Metrics(Load(), gpu?.Load, Memory(), gpu?.Memory, gpu?.Heat, Disk());
            wake.WaitOne(Every);
        }
    }
    /// <summary>앞의 물음 뒤로 CPU가 일한 비율</summary>
    private int? Load()
    {
        System.Runtime.InteropServices.ComTypes.FILETIME idle, kernel, user;
        if (!PInvoke.GetSystemTimes(&idle, &kernel, &user)) return null;
        static ulong N(System.Runtime.InteropServices.ComTypes.FILETIME f) => (ulong)(uint)f.dwHighDateTime << 32 | (uint)f.dwLowDateTime;
        var next = (Idle: N(idle), All: N(kernel) + N(user)); var all = next.All - before.All; var rest = next.Idle - before.Idle; before = next;
        return all == 0 ? null : (int)Math.Clamp(Math.Round(100.0 * (all - rest) / all), 0, 100);
    }
    private static double[]? Memory()
    {
        var m = new MEMORYSTATUSEX { dwLength = (uint)sizeof(MEMORYSTATUSEX) };
        return PInvoke.GlobalMemoryStatusEx(ref m) ? [Gb(m.ullTotalPhys - m.ullAvailPhys), Gb(m.ullTotalPhys)] : null;
    }
    private int? Disk()
    {
        try { var d = new DriveInfo(drive); return (int)Math.Round(100.0 * (d.TotalSize - d.AvailableFreeSpace) / d.TotalSize); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }
    private static double Gb(ulong bytes) => Math.Round(bytes / 1073741824.0, 1);

    /// <summary>NVIDIA 드라이버와 함께 깔리는 관리 도구. 없는 컴퓨터에서는 쓰지 않는다. 여러 개면 가장 바쁜 것을 본다.</summary>
    private sealed class Nvidia : IDisposable
    {
        [StructLayout(LayoutKind.Sequential)] private struct Use { public uint Gpu, Memory; }
        [StructLayout(LayoutKind.Sequential)] private struct Room { public ulong Total, Free, Used; }
        private readonly nint library; private readonly nint[] cards;
        private readonly delegate* unmanaged<nint, Use*, int> use; private readonly delegate* unmanaged<nint, Room*, int> room; private readonly delegate* unmanaged<nint, int, uint*, int> heat;

        private Nvidia(nint library, nint[] cards)
        {
            this.library = library; this.cards = cards;
            use = (delegate* unmanaged<nint, Use*, int>)NativeLibrary.GetExport(library, "nvmlDeviceGetUtilizationRates");
            room = (delegate* unmanaged<nint, Room*, int>)NativeLibrary.GetExport(library, "nvmlDeviceGetMemoryInfo");
            heat = (delegate* unmanaged<nint, int, uint*, int>)NativeLibrary.GetExport(library, "nvmlDeviceGetTemperature");
        }
        public static Nvidia? Find()
        {
            if (!NativeLibrary.TryLoad(Path.Combine(Environment.SystemDirectory, "nvml.dll"), out var l)) return null;
            try
            {
                if (((delegate* unmanaged<int>)NativeLibrary.GetExport(l, "nvmlInit_v2"))() != 0) { NativeLibrary.Free(l); return null; }
                uint n; if (((delegate* unmanaged<uint*, int>)NativeLibrary.GetExport(l, "nvmlDeviceGetCount_v2"))(&n) != 0) n = 0;
                var at = (delegate* unmanaged<uint, nint*, int>)NativeLibrary.GetExport(l, "nvmlDeviceGetHandleByIndex_v2");
                var all = new List<nint>(); for (var i = 0u; i < n; i++) { nint card; if (at(i, &card) == 0) all.Add(card); }
                return new Nvidia(l, [.. all]);
            }
            catch (EntryPointNotFoundException) { NativeLibrary.Free(l); return null; }
        }
        public void Dispose() { ((delegate* unmanaged<int>)NativeLibrary.GetExport(library, "nvmlShutdown"))(); NativeLibrary.Free(library); }

        public int? Load { get { int? most = null; foreach (var c in cards) { Use u; if (use(c, &u) == 0) most = Math.Max(most ?? 0, (int)Math.Min(100, u.Gpu)); } return most; } }
        public int? Heat { get { int? most = null; foreach (var c in cards) { uint t; if (heat(c, 0, &t) == 0) most = Math.Max(most ?? 0, (int)t); } return most; } }
        public double[]? Memory { get { double[]? most = null; foreach (var c in cards) { Room r; if (room(c, &r) == 0 && (most is null || Gb(r.Total) > most[1])) most = [Gb(r.Used), Gb(r.Total)]; } return most; } }
    }
}
