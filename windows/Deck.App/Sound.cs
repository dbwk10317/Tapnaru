using System.Collections.Concurrent;
using System.Runtime.InteropServices;
using Windows.Win32;
using Windows.Win32.Foundation;
using Windows.Win32.Media.Audio;
using Windows.Win32.Media.Audio.Endpoints;
using Windows.Win32.System.Com;

namespace Deck.Pc;

/// <summary>지금의 소리. 바뀔 때마다 통째로 새로 만든다.</summary>
/// <param name="Output">지금 출력의 장치 이름(MMDevice ID). 태블릿에는 Report 안의 별칭만 보낸다.</param>
/// <param name="Outputs">쓸 수 있는 모든 출력의 장치 이름</param>
internal sealed record SoundNow(AudioReport Report, string? Output, IReadOnlyList<string> Outputs)
{
    public static readonly SoundNow None = new(new AudioReport(null, "none", [], false, null), null, []);
}

/// <summary>
/// Windows의 소리 장치. 소리 장치에 묻는 일은 드물게 오래 걸린다(막 붙은 장치, 다시 켜진 소리 서비스). 그래서 스레드 하나가 맡고,
/// 밖에는 마지막으로 읽은 값만 내놓는다. 알림은 다시 볼 때를 알려 줄 뿐이고 값은 언제나 새로 읽는다.
/// </summary>
internal sealed unsafe partial class Sound : IMMNotificationClient, IAudioEndpointVolumeCallback, IDisposable
{
    private const int Again = 1000;
    private static readonly Guid Volume = typeof(IAudioEndpointVolume).GUID;

    /// <summary>쓰고 있는 장치 하나</summary>
    private sealed record Active(string Id, string Name, string Kind, string Ref, long Gen, IAudioEndpointVolume? Level);

    private readonly Action changed;
    private readonly Thread thread;
    private readonly AutoResetEvent signal = new(false);
    private readonly ConcurrentQueue<Action> orders = [];
    /// <summary>붙거나 떨어지거나 기본이 된 장치. 세대 번호를 올린다.</summary>
    private readonly ConcurrentQueue<string> moved = [];
    private volatile bool devices = true, levels, closing;
    private volatile SoundNow now = SoundNow.None;

    // 소리 스레드만 만진다.
    private readonly Dictionary<string, (string Ref, long Gen)> known = [];
    private IMMDeviceEnumerator? enumerator;
    private Active? output, mic;
    private IReadOnlyList<(string Id, AudioReport.Choice Choice)> outputs = [];

    public SoundNow Now => now;

    /// <param name="changed">소리 스레드에서 부른다. 곧바로 돌아와야 한다.</param>
    public Sound(Action changed)
    {
        this.changed = changed;
        thread = new Thread(Run) { IsBackground = true, Name = "소리", Priority = ThreadPriority.AboveNormal };
        thread.SetApartmentState(ApartmentState.MTA);
        thread.Start();
    }
    public void Dispose() { closing = true; signal.Set(); thread.Join(1000); }

    /// <summary>음량, 음소거, 마이크. 화면에서 보던 장치가 지금도 그 장치일 때만 바꾼다. done은 소리 스레드에서 부른다.</summary>
    public void Set(ToHost.Action a, Action<Done> done) { orders.Enqueue(() => done(Apply(a.Name, a.Args ?? new Args()))); signal.Set(); }

    private void Run()
    {
        while (!closing)
        {
            var wait = Timeout.Infinite;
            if (devices || levels) wait = Refresh();
            while (orders.TryDequeue(out var order)) order();
            if (!closing && !devices && !levels && orders.IsEmpty) { if (!signal.WaitOne(wait) && wait != Timeout.Infinite) devices = true; }
        }
        Close();
    }

    private Done Apply(string name, Args a)
    {
        // 장치가 막 바뀌었으면 다시 본 뒤에 견준다.
        if (devices && Refresh() != Timeout.Infinite) return new Done("failed", "endpoint_changed");
        if (name is "host.app.volume" or "host.app.mute") return Adjust(name, a);
        if (name.StartsWith("host.spotify.", StringComparison.Ordinal)) return Transport(name, a);
        if (name is not ("host.volume" or "host.mute" or "host.mic")) return new Done("failed", "update_host");
        var x = name == "host.mic" ? mic : output;
        if (x?.Level is not { } level || x.Ref != a.Ref || x.Gen != a.Gen) return new Done("cancelled", "endpoint_changed");
        try
        {
            if (name == "host.volume") level.SetMasterVolumeLevelScalar(a.Value!.Value / 100f, null);
            else level.SetMute(name == "host.mic" ? !a.On!.Value : a.On!.Value, null);
        }
        catch (COMException) { devices = true; return new Done("failed", "endpoint_changed"); }
        Refresh();
        return new Done("done");
    }

    // ── 읽기 ──

    /// <summary>다시 읽고 달라졌으면 알린다. 돌려주는 값은 다시 볼 때까지 기다릴 시간</summary>
    private int Refresh()
    {
        var all = devices; devices = false; levels = false;
        SoundNow next; var wait = Timeout.Infinite;
        try { if (all) Look(); next = Read(); }
        // 소리 서비스가 멈췄거나 읽는 사이에 장치가 떨어졌다. 처음부터 다시 본다.
        catch (Exception e) when (e is COMException or InvalidCastException) { Close(); next = SoundNow.None; wait = Again; }
        if (next.Output == now.Output && next.Report.Equals(now.Report) && next.Outputs.SequenceEqual(now.Outputs)) return wait;
        now = next; changed();
        return wait;
    }

    private void Look()
    {
        if (enumerator is null) { enumerator = (IMMDeviceEnumerator)new MMDeviceEnumerator(); enumerator.RegisterEndpointNotificationCallback(this); }
        while (moved.TryDequeue(out var id)) if (known.TryGetValue(id, out var k)) known[id] = k with { Gen = k.Gen + 1 };
        enumerator.EnumAudioEndpoints(EDataFlow.eRender, DEVICE_STATE.DEVICE_STATE_ACTIVE, out var list);
        var found = new List<(string Id, string Kind, string Short, string Full)>();
        try
        {
            list.GetCount(out var count);
            for (var i = 0u; i < count; i++)
            {
                list.Item(i, out var d);
                try { found.Add(Describe(d)); } finally { Release(d); }
            }
        }
        finally { Release(list); }
        // 이름이 겹치면 하는 일까지 적는다(같은 사운드 카드의 스피커와 헤드폰).
        string Name((string Id, string Kind, string Short, string Full) d) => found.Count(x => x.Short == d.Short) > 1 ? d.Full : d.Short;
        outputs = [.. found.Select(d => (d.Id, new AudioReport.Choice(Known(d.Id, "o").Ref, Name(d), d.Kind)))];
        var previous = output;
        Use(ref output, EDataFlow.eRender, "o", id => outputs.FirstOrDefault(o => o.Id == id).Choice?.Name);
        if (previous?.Id != output?.Id || previous?.Gen != output?.Gen) channels = null;
        Use(ref mic, EDataFlow.eCapture, "i", _ => null);
    }

    /// <summary>기본 장치를 따라간다. 같은 장치면 이어서 쓴다.</summary>
    private void Use(ref Active? slot, EDataFlow flow, string prefix, Func<string, string?> named)
    {
        IMMDevice? d = null;
        try { enumerator!.GetDefaultAudioEndpoint(flow, ERole.eConsole, out d); }
        catch (COMException e) when (e.HResult == unchecked((int)0x80070490)) { }     // 그런 장치가 하나도 없다.
        if (d is null) { Drop(ref slot); return; }
        try
        {
            var x = Describe(d); var k = Known(x.Id, prefix);
            var same = slot?.Id == x.Id && slot.Gen == k.Gen;
            // 알림 없이 기본 장치가 바뀌었어도 옛 손잡이를 끊는다.
            if (!same && slot is not null && slot.Id != x.Id && slot.Gen == k.Gen) k = known[x.Id] = k with { Gen = k.Gen + 1 };
            var name = named(x.Id) ?? x.Short;
            if (same) { slot = slot! with { Name = name, Kind = x.Kind }; return; }
            Drop(ref slot);
            IAudioEndpointVolume? level = null;
            // 음량이 없는 출력도 있다. 그때는 읽지도 바꾸지도 못한다고 알린다.
            try { d.Activate(Volume, CLSCTX.CLSCTX_ALL, null, out var o); level = (IAudioEndpointVolume)o; level.RegisterControlChangeNotify(this); }
            catch (Exception e) when (e is COMException or InvalidCastException)
            {
                if (level is not null) Release(level);
                level = null;
            }
            slot = new Active(x.Id, name, x.Kind, k.Ref, k.Gen, level);
        }
        finally { Release(d); }
    }

    private SoundNow Read()
    {
        var o = output is null ? default : Level(output); var m = mic is null ? default : Level(mic);
        return new SoundNow(new AudioReport(
            output is null ? null : new AudioReport.Endpoint(output.Ref, output.Gen, output.Name, output.Kind, false, o.Volume, o.Muted, output.Level is not null, output.Level is not null),
            "none", [.. outputs.Select(x => x.Choice)], false,
            mic is null ? null : new AudioReport.Microphone(mic.Ref, mic.Gen, mic.Name, m.Muted is { } off ? !off : null, mic.Level is not null), channels, player), output?.Id, [.. outputs.Select(x => x.Id)]);
    }
    private static (int? Volume, bool? Muted) Level(Active a)
    {
        if (a.Level is null) return default;
        a.Level.GetMasterVolumeLevelScalar(out var v); BOOL mute; a.Level.GetMute(&mute);
        return (Math.Clamp((int)MathF.Round(v * 100), 0, 100), mute);
    }

    private (string Ref, long Gen) Known(string id, string prefix) => known.TryGetValue(id, out var k) ? k : known[id] = (prefix + (known.Count + 1), 1);

    private static (string Id, string Kind, string Short, string Full) Describe(IMMDevice d)
    {
        PWSTR p; d.GetId(&p); var id = p.ToString(); Marshal.FreeCoTaskMem((nint)p.Value);
        d.OpenPropertyStore(STGM.STGM_READ, out var store);
        try
        {
            var props = (IProps)store;
            var kind = props.Number(Props.Form) switch { 1 => "speaker", 3 or 5 or 6 => "headphones", 9 => "display", _ => "other" };
            var full = props.Text(Props.Full) ?? "";
            return (id, kind, HostWire.Tidy((kind == "display" ? props.Text(Props.Role) : props.Text(Props.Device)) ?? full, 40), HostWire.Tidy(full, 40));
        }
        finally { Release(store); }
    }

    private void Drop(ref Active? slot)
    {
        if (slot?.Level is { } level) { try { level.UnregisterControlChangeNotify(this); } catch (COMException) { } Release(level); }
        slot = null;
    }
    private void Close()
    {
        Drop(ref output); Drop(ref mic); outputs = []; channels = null;
        if (enumerator is null) return;
        try { enumerator.UnregisterEndpointNotificationCallback(this); } catch (COMException) { }
        Release(enumerator); enumerator = null;
    }
    // 여러 스레드가 같은 소리 장치의 COM 래퍼를 공유할 수 있다. Windows에서 받은 참조 하나만 돌려준다.
    // 다른 조회가 사용 중인 참조까지 해제하면 기본 장치를 읽는 도중 프로세스가 종료된다.
    private static void Release(object o) => Marshal.ReleaseComObject(o);

    // ── 알림. 소리 서비스의 스레드에서 온다. 적어 두고 곧바로 돌아간다. ──

    private void Moved(PCWSTR id) { moved.Enqueue(id.ToString()); devices = true; signal.Set(); }
    void IMMNotificationClient.OnDeviceStateChanged(PCWSTR id, DEVICE_STATE state) => Moved(id);
    void IMMNotificationClient.OnDeviceAdded(PCWSTR id) => Moved(id);
    void IMMNotificationClient.OnDeviceRemoved(PCWSTR id) => Moved(id);
    void IMMNotificationClient.OnDefaultDeviceChanged(EDataFlow flow, ERole role, PCWSTR id)
    {
        if (role != ERole.eConsole) return;
        if (id.Value is not null) Moved(id); else { devices = true; signal.Set(); }
    }
    void IMMNotificationClient.OnPropertyValueChanged(PCWSTR id, PROPERTYKEY key) { if (key.fmtid == Props.Full.fmtid) { devices = true; signal.Set(); } }
    void IAudioEndpointVolumeCallback.OnNotify(AUDIO_VOLUME_NOTIFICATION_DATA* data) { levels = true; signal.Set(); }
}
