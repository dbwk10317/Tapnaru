using System.Runtime.InteropServices;
using Windows.Media.Control;
using Windows.Win32;
using Windows.Win32.Foundation;
using Windows.Win32.Media.Audio;
using Windows.Win32.System.Com;
using Session = Windows.Media.Control.GlobalSystemMediaTransportControlsSession;
using Manager = Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager;

namespace Deck.Pc;

// 소리 스레드에서만 접근한다. 장치의 음량 알림이 올 때마다 앱 전체를 다시 읽지 않는다.
internal sealed unsafe partial class Sound
{
    private IReadOnlyList<AudioReport.Channel>? channels;
    private Dictionary<string, string> ids = [];
    private long serial, generation;
    private Manager? manager;
    private Session? spotify;
    private AudioReport.Player? player;
    private int pending;

    public void Poll(bool music)
    {
        if (Interlocked.Exchange(ref pending, 1) != 0) return;
        orders.Enqueue(() =>
        {
            try
            {
                Mix(null, null);
                if (music) ReadPlayer(); else ResetPlayer();
                Refresh();
            }
            finally { Volatile.Write(ref pending, 0); }
        });
        signal.Set();
    }

    public void Forget()
    {
        orders.Enqueue(() => { ResetPlayer(); ids.Clear(); channels = null; Refresh(); });
        signal.Set();
    }

    private Done Adjust(string name, Args a)
    {
        if (output is null || a.Gen != output.Gen || channels?.Any(x => x.Ref == a.Ref) != true)
            return new Done("cancelled", "endpoint_changed");
        var ok = Mix(name, a);
        Refresh();
        return ok ? new Done("done") : new Done("cancelled", "endpoint_changed");
    }

    // 1개 프로세스에 여러 세션이 있을 수 있다. 화면의 별칭을 다시 찾을 때도 세션 인스턴스까지 대조한다.
    private bool Mix(string? command, Args? args)
    {
        IMMDevice? device = null;
        IAudioSessionManager2? sessions = null;
        IAudioSessionEnumerator? list = null;
        var found = new List<AudioReport.Channel>();
        var next = new Dictionary<string, string>();
        var applied = false;
        try
        {
            if (enumerator is null || output is null) return false;
            enumerator.GetDefaultAudioEndpoint(EDataFlow.eRender, ERole.eConsole, out device);
            device.GetId(out var id);
            if (TakeString(id) != output.Id) { devices = true; return false; }
            device.Activate(typeof(IAudioSessionManager2).GUID, CLSCTX.CLSCTX_ALL, null, out var instance);
            sessions = (IAudioSessionManager2)instance;
            list = sessions.GetSessionEnumerator();
            list.GetCount(out var count);
            for (int i = 0; i < count && found.Count < 16; i++)
            {
                IAudioSessionControl? control = null;
                try
                {
                    list.GetSession(i, out control);
                    control.GetState(out var state);
                    if (state == AudioSessionState.AudioSessionStateExpired) continue;
                    var info = (IAudioSessionControl2)control;
                    info.GetProcessId(out var pid);
                    if (pid == 0 || pid > int.MaxValue) continue;
                    using var process = System.Diagnostics.Process.GetProcessById((int)pid);
                    var name = HostWire.Tidy(process.ProcessName, 32);
                    info.GetSessionInstanceIdentifier(out var key);
                    var identity = TakeString(key);
                    if (identity.Length == 0 || next.ContainsKey(identity)) continue;
                    var token = ids.TryGetValue(identity, out var value) ? value : "s" + ++serial;
                    next.Add(identity, token);
                    var volume = (ISimpleAudioVolume)control;
                    if (args?.Ref == token && !devices)
                    {
                        if (command == "host.app.volume" && args.Value is >= 0 and <= 100)
                        { volume.SetMasterVolume(args.Value.Value / 100f, null); applied = true; }
                        if (command == "host.app.mute" && args.On is bool on)
                        { volume.SetMute(on, null); applied = true; }
                    }
                    volume.GetMasterVolume(out var level);
                    volume.GetMute(out var muted);
                    found.Add(new(token, name, Math.Clamp((int)MathF.Round(level * 100), 0, 100), muted));
                }
                catch (Exception e) when (e is COMException or InvalidCastException or ArgumentException or InvalidOperationException or System.ComponentModel.Win32Exception) { }
                finally { if (control != null) Release(control); }
            }
        }
        catch (Exception e) when (e is COMException or InvalidCastException) { }
        finally
        {
            if (list != null) Release(list);
            if (sessions != null) Release(sessions);
            if (device != null) Release(device);
            ids = next;
            channels = found.OrderBy(x => x.Name, StringComparer.OrdinalIgnoreCase).ThenBy(x => x.Ref, StringComparer.Ordinal).ToArray();
        }
        return applied;
    }

    private static string TakeString(PWSTR value)
    {
        try { return value.ToString(); }
        finally { Marshal.FreeCoTaskMem((nint)value.Value); }
    }

    private void ResetPlayer() { player = null; spotify = null; manager = null; }

    private static T Await<T>(Windows.Foundation.IAsyncOperation<T> op) =>
        op.AsTask().WaitAsync(TimeSpan.FromMilliseconds(600)).GetAwaiter().GetResult();

    // Position은 읽은 시각의 값이 아니라 LastUpdatedTime의 값이다. 종료 시각이 없는 방송과 이전 곡의 범위를 벗어난 값은 숨긴다.
    internal static (int? Elapsed, int? Duration) PlaybackTime(double start, double end, double position, double age, double rate)
    {
        var length = end - start;
        if (length is < 1 or > 86400 || position < start || position > end || age < -1 || rate < 0) return default;
        var played = position - start + Math.Max(0, age) * rate;
        if (!double.IsFinite(played) || !double.IsFinite(length) || played > length + 1) return default;
        return ((int)Math.Min(played, length), (int)length);
    }

    private static (int? Elapsed, int? Duration) Timeline(Session session, GlobalSystemMediaTransportControlsSessionPlaybackInfo info, bool playing)
    {
        try
        {
            var t = session.GetTimelineProperties();
            if (t is null || t.LastUpdatedTime == default) return default;
            return PlaybackTime(t.StartTime.TotalSeconds, t.EndTime.TotalSeconds, t.Position.TotalSeconds,
                (DateTimeOffset.UtcNow - t.LastUpdatedTime).TotalSeconds, playing ? info.PlaybackRate ?? 1 : 0);
        }
        catch (Exception) { return default; } // 재생 시간을 읽을 수 없어도 세션과 제어는 유효하다.
    }

    // 기본 미디어 세션은 브라우저일 수 있다. Spotify가 한 개일 때만 그 세션에 직접 요청한다.
    private void ReadPlayer()
    {
        try
        {
            manager ??= Await(Manager.RequestAsync());
            var matches = manager.GetSessions().Where(s =>
                s.SourceAppUserModelId.Equals("Spotify.exe", StringComparison.OrdinalIgnoreCase) ||
                s.SourceAppUserModelId.Equals("SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify", StringComparison.OrdinalIgnoreCase)).Take(2).ToArray();
            if (matches.Length != 1) { player = null; spotify = null; return; }
            var s = matches[0];
            if (!ReferenceEquals(spotify, s)) { generation++; spotify = s; }
            var info = s.GetPlaybackInfo();
            var controls = info.Controls;
            var playing = info.PlaybackStatus == GlobalSystemMediaTransportControlsSessionPlaybackStatus.Playing;
            var track = Await(s.TryGetMediaPropertiesAsync());
            var (elapsed, duration) = Timeline(s, info, playing);
            player = new(generation, HostWire.Tidy(track.Title ?? "", 80), HostWire.Tidy(track.Artist ?? "", 60), playing,
                controls.IsPreviousEnabled, playing ? controls.IsPauseEnabled : controls.IsPlayEnabled, controls.IsNextEnabled, elapsed, duration);
        }
        catch (Exception) { ResetPlayer(); } // Windows에서 미디어 접근을 허용하지 않거나 앱이 사라졌다.
    }

    private Done Transport(string name, Args a)
    {
        try
        {
            ReadPlayer();
            if (player is not { } p || p.Gen != a.Gen || spotify is not { } s) return new Done("cancelled", "choice_gone");
            var ok = name switch
            {
                "host.spotify.play" when p.Toggle && a.On is bool on => p.Playing == on || Await(on ? s.TryPlayAsync() : s.TryPauseAsync()),
                "host.spotify.previous" when p.Previous => Await(s.TrySkipPreviousAsync()),
                "host.spotify.next" when p.Next => Await(s.TrySkipNextAsync()),
                _ => false
            };
            return ok ? new Done("done") : new Done("failed", "choice_gone");
        }
        catch (Exception) { ResetPlayer(); return new Done("failed", "choice_gone"); }
    }
}
