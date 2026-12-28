using System.Diagnostics;
using System.Net;
using System.Net.Sockets;
using System.Text.Json;
using Deck.Pc;
using Windows.Win32;
using Windows.Win32.Foundation;

namespace Deck.Tests;

/// <summary>진짜 Blender를 임시 설정으로 켜서 애드온을 넣고, 부탁하고, 끊어 보고, 지운다. 사용자의 Blender 설정은 건드리지 않는다.</summary>
[TestClass, TestCategory("blender"), DoNotParallelize]
public sealed class BlenderTests
{
    private static readonly string Exe = Environment.GetEnvironmentVariable("BLENDER") ?? "blender.exe";
    private static readonly string Inside = Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "../../../../../tests/blender/inside.py"));

    /// <summary>프로그램의 연동 부분과 임시 설정 폴더</summary>
    private sealed class Stand : IDisposable
    {
        public readonly string Folder = Directory.CreateTempSubdirectory("deck-blender-").FullName;
        public readonly BlenderLink Link;
        public int Linked, Reports, Learned, Cards;
        private readonly Loop loop = new Loop("시험", ApartmentState.MTA, ThreadPriority.Highest).Start();
        public Stand()
        {
            Environment.SetEnvironmentVariable("BLENDER_USER_RESOURCES", Path.Combine(Folder, "user")); Directory.CreateDirectory(Path.Combine(Folder, "user"));
            Link = new BlenderLink(Folder, () => [Exe]);
            On(() => { Link.Begin(new Ears(loop.Post, () => Linked++, () => Reports++, () => Learned++, () => Cards++)); return 0; });
        }
        public T On<T>(Func<T> work)
        {
            T r = default!; Exception? bad = null; using var done = new ManualResetEventSlim();
            loop.Post(() => { try { r = work(); } catch (Exception e) { bad = e; } finally { done.Set(); } });
            Assert.IsTrue(done.Wait(5000), "판단하는 스레드가 멈췄다"); return bad is null ? r : throw new InvalidOperationException("판단하는 스레드의 오류", bad);
        }
        /// <summary>부탁하고 결과를 기다린다. 걸린 시간(ms)도 돌려준다.</summary>
        public (Done Done, double Took) Run(uint process, string action, Foreground.Ahead? ahead)
        {
            Done? r = null; using var done = new ManualResetEventSlim(); long from = 0, to = 0;
            On(() => { from = Stopwatch.GetTimestamp(); Link.Watch(true, ahead); Link.Run(process, "blender." + action, d => { to = Stopwatch.GetTimestamp(); Assert.IsNull(r, "결과는 한 번만 온다"); r = d; done.Set(); }); return 0; });
            Assert.IsTrue(done.Wait(3000), "태블릿이 기다리는 시간 안에 답이 없다: " + action); return (r!, Stopwatch.GetElapsedTime(from, to).TotalMilliseconds);
        }
        public void Dispose() { Link.Dispose(); loop.Dispose(); try { Directory.Delete(Folder, true); } catch (IOException) { } catch (UnauthorizedAccessException) { } }
    }

    /// <summary>켜 둔 Blender 하나. 안에서 파이썬 식을 셈해 볼 수 있다.</summary>
    private sealed class Shown : IDisposable
    {
        public readonly System.Diagnostics.Process Process; public readonly Foreground.Ahead Ahead;
        private readonly StreamReader from; private readonly StreamWriter to; private readonly TcpClient line;
        public uint Id => (uint)Process.Id;
        public Shown(Stand stand)
        {
            var door = new TcpListener(IPAddress.Loopback, 0); door.Start();
            var start = new ProcessStartInfo(Exe, ["--enable-event-simulate", "--window-geometry", "100", "100", "1280", "800", "-P", Inside]) { UseShellExecute = false, CreateNoWindow = true };
            start.Environment["DECK_LINK"] = Path.Combine(stand.Folder, "link.json"); start.Environment["DECK_TEST"] = $"{((IPEndPoint)door.LocalEndpoint).Port}";
            Process = System.Diagnostics.Process.Start(start)!;
            Assert.IsTrue(door.Server.Poll(30_000_000, SelectMode.SelectRead), "Blender가 켜지지 않았다"); line = door.AcceptTcpClient(); door.Stop();
            from = new StreamReader(line.GetStream()); to = new StreamWriter(line.GetStream()) { AutoFlush = true };
            nint window = 0; Assert.IsTrue(Until(5000, () => (window = Main()) != 0), "Blender의 창이 없다");
            Ahead = At(window);
        }
        /// <summary>Blender가 스스로 만든 창. 그래픽 드라이버의 알림처럼 같은 프로세스에 얹힌 다른 창이 먼저 잡힐 수 있어 종류로 찾는다.</summary>
        private unsafe nint Main() { nint found = 0; PInvoke.EnumWindows((w, _) => { uint id; PInvoke.GetWindowThreadProcessId(w, &id); if (id != Id || !PInvoke.IsWindowVisible(w) || Foreground.ClassOf(w) != "GHOST_WindowClass") return true; found = (nint)w.Value; return false; }, 0); return found; }
        public unsafe Foreground.Ahead At(nint window) { var h = new HWND(window); return new Foreground.Ahead(new Foreground.Key(window, Id), new Foreground.Key(window, Id), h, h, PInvoke.GetWindowThreadProcessId(h), Foreground.ClassOf(h), null, true); }
        /// <summary>떠 있는 창 모두</summary>
        public unsafe List<Foreground.Ahead> Windows() { var all = new List<Foreground.Ahead>(); PInvoke.EnumThreadWindows(Ahead.Thread, (w, _) => { if (PInvoke.IsWindowVisible(w) && Foreground.ClassOf(w) == Ahead.Class) all.Add(At((nint)w.Value)); return true; }, 0); return all; }
        public string Eval(string code) { Send(code); return from.ReadLine() ?? throw new EndOfStreamException(); }
        public void Send(string code) => to.Write(JsonSerializer.Serialize(code) + "\n");
        public string Hear() => from.ReadLine()!;
        public void Dispose() { line.Dispose(); if (!Process.WaitForExit(8000)) Process.Kill(true); Process.WaitForExit(); Process.Dispose(); }
    }
    private static bool Until(int ms, Func<bool> ok) { var t = Stopwatch.StartNew(); while (!ok()) { if (t.ElapsedMilliseconds > ms) return false; Thread.Sleep(5); } return true; }
    private static string Shape(List<double> all) { all.Sort(); return $"p50 {all[all.Count / 2]:0.0} · p95 {all[all.Count * 95 / 100]:0.0} · 최대 {all[^1]:0.0} ms"; }

    [TestMethod(DisplayName = "애드온을 넣고 이어서 쓰다가 지운다"), Timeout(240_000)]
    public void Whole()
    {
        if (!File.Exists(Exe)) Assert.Inconclusive("BLENDER에 실행 파일 경로를 지정하세요.");
        var file = FileVersionInfo.GetVersionInfo(Exe);
        var version = $"{file.FileMajorPart}.{file.FileMinorPart}.{file.FileBuildPart}";
        if (System.Diagnostics.Process.GetProcessesByName("blender").Length > 0) Assert.Inconclusive("Blender가 켜져 있다");
        using var s = new Stand(); var clock = Stopwatch.StartNew(); double Lap() { var t = clock.Elapsed.TotalMilliseconds; clock.Restart(); return t; }
        Assert.IsTrue(Until(3000, () => s.Link.Card.State == "not_installed"), s.Link.Card.ToString()); Assert.IsNull(s.Link.Card.Version); Assert.AreEqual(version, s.Link.Card.AppVersion); Assert.AreEqual("install", s.Link.Card.Action); Lap();

        s.Link.Do("install"); s.Link.Do("install");
        Assert.IsTrue(Until(1000, () => s.Link.Card.Steps == Deck.Pc.App.Say("blenderInstalling")), s.Link.Card.ToString()); Assert.IsNull(s.Link.Card.Action, "하는 동안에는 누를 것이 없다");
        Assert.IsTrue(Until(60000, () => s.Link.Card is { State: "installed", Steps: null, Action: "remove" }), s.Link.Card.ToString()); Assert.AreEqual(BlenderAddon.Newest, s.Link.Card.Version); Console.WriteLine($"설치 {Lap():0} ms");
        Assert.IsFalse(File.Exists(Path.Combine(s.Folder, "deck_link.zip")), "쓰고 난 묶음은 남기지 않는다");

        using (var b = new Shown(s))
        {
            s.Link.Look(); Assert.IsTrue(Until(10000, () => s.Link.Up)); Console.WriteLine($"켜서 이어지기까지 {Lap():0} ms");
            Assert.IsTrue(Until(1000, () => s.Link.Card is { State: "connected", Version: var v, AppVersion: var actual } && actual == version && v == BlenderAddon.Newest), s.Link.Card.ToString());
            Assert.AreEqual(("on", "OBJECT"), s.On(() => s.Link.Of(b.Id))); Assert.AreEqual(("none", null), s.On(() => s.Link.Of(1)));

            // 앞에 있는 창을 알아보는 값은 Blender가 아는 창의 자리와 같다.
            foreach (var place in new[] { "", "SW_MAXIMIZE", "SW_RESTORE" })
            {
                if (place.Length > 0) { PInvoke.ShowWindow(b.Ahead.Window, place == "SW_MAXIMIZE" ? Windows.Win32.UI.WindowsAndMessaging.SHOW_WINDOW_CMD.SW_MAXIMIZE : Windows.Win32.UI.WindowsAndMessaging.SHOW_WINDOW_CMD.SW_RESTORE); Thread.Sleep(600); }
                PInvoke.GetClientRect(b.Ahead.Window, out var r); var at = default(System.Drawing.Point); PInvoke.ClientToScreen(b.Ahead.Window, ref at);
                Assert.AreEqual($"[{at.X}, {r.right}, {r.bottom}]", b.Eval("[window().x, window().width, window().height]"), "창의 자리 " + place);
            }

            // 실행
            s.On(() => { s.Link.Watch(true, b.Ahead); return 0; }); Thread.Sleep(300);
            var took = new List<double>(); var slowest = new List<(double, int, string)>(); string[] views = ["front", "right", "top", "wireframe", "xray", "frameAll", "undo", "redo"];
            for (var i = 0; i < 160; i++) { var (r, ms) = s.Run(b.Id, views[i % 6], b.Ahead); Assert.AreEqual(new Done("done"), r, views[i % 6]); took.Add(ms); slowest.Add((ms, i, views[i % 6])); Thread.Sleep(15); }
            Console.WriteLine("부탁하고 답을 받기까지 " + Shape(took) + " · 느린 것 " + string.Join(", ", slowest.OrderDescending().Take(4)));
            Assert.AreEqual(new Done("failed", "app_refused"), s.Run(b.Id, "bevel", b.Ahead).Done); Assert.AreEqual(new Done("cancelled", "unsupported_version"), s.Run(b.Id, "nothing", b.Ahead).Done);
            Assert.AreEqual(new Done("done"), s.Run(b.Id, "editMode", b.Ahead).Done); Assert.AreEqual(("on", "EDIT_MESH"), s.On(() => s.Link.Of(b.Id)), "모드는 결과보다 먼저 온다"); Assert.AreEqual(new Done("done"), s.Run(b.Id, "editMode", b.Ahead).Done);

            // 왼쪽과 크기가 같은 창이 둘이면 위에서 몇 번째인지로 가린다. 똑같이 겹쳐 있으면 가릴 수 없어 단축키로 보내라고 한다.
            b.Eval("bpy.ops.wm.window_new_main()"); var pair = b.Windows(); Assert.HasCount(2, pair);
            void Put(int gap) { for (var i = 0; i < 2; i++) PInvoke.SetWindowPos(pair[i].Window, default, 120, 100 + gap * i, 900, 700, Windows.Win32.UI.WindowsAndMessaging.SET_WINDOW_POS_FLAGS.SWP_NOZORDER | Windows.Win32.UI.WindowsAndMessaging.SET_WINDOW_POS_FLAGS.SWP_NOACTIVATE); Thread.Sleep(500); }
            string[] Looks() => JsonSerializer.Deserialize<string[]>(b.Eval("[next(a for a in w.screen.areas if a.type == 'VIEW_3D').spaces.active.shading.type for w in sorted(bpy.context.window_manager.windows, key=lambda w: -w.y)]"))!;
            Put(60);
            foreach (var i in new[] { 0, 1, 1, 0 }) { var was = Looks(); Assert.AreEqual(new Done("done"), s.Run(b.Id, "wireframe", pair[i]).Done); var now = Looks(); Assert.AreNotEqual(was[i], now[i], $"{i}번째 창"); Assert.AreEqual(was[1 - i], now[1 - i], $"{1 - i}번째 창은 그대로다"); }
            Put(0); var same = Looks(); foreach (var w in pair) Assert.AreEqual(new Done("key"), s.Run(b.Id, "wireframe", w).Done); CollectionAssert.AreEqual(same, Looks()); Assert.AreEqual(("on", "OBJECT"), s.On(() => s.Link.Of(b.Id)));
            b.Eval("exec('with bpy.context.temp_override(window=bpy.context.window_manager.windows[1]): bpy.ops.wm.window_close()')"); Assert.HasCount(1, b.Windows()); Assert.AreEqual(new Done("done"), s.Run(b.Id, "wireframe", b.Ahead).Done); Assert.AreEqual(new Done("done"), s.Run(b.Id, "wireframe", b.Ahead).Done);

            // 글자 칸이 열린 동안에만 글자를 쓰는 중이다. 바쁘면 모른다고 한다.
            using (var eyes = new Eyes())
            {
                bool Writes() { var s1 = eyes.Look(b.Ahead, "blender"); Assert.IsTrue(s1.Known); return s1.Text; }
                // 보이지 않는 바탕 화면에서는 새 창이 초점을 얻지 못한다. 입력기는 초점이 있는 창에만 답한다.
                unsafe { b.Eval($"__import__('ctypes').windll.user32.SetFocus(__import__('ctypes').c_void_p({(nint)b.Ahead.Window.Value}))"); }
                b.Eval("tap('ESC')"); Thread.Sleep(300);       // 처음 켠 Blender의 시작 화면을 닫는다. 첫 키는 시작 화면이 받는다.
                foreach (var (open, close) in new[] { ("tap('F2')", "tap('ESC')"), ("tap('F3')", "tap('ESC')"), ("tap('F2')", "tap('RET')") })
                {
                    Assert.IsFalse(Writes(), open); b.Eval(open); Assert.IsTrue(Until(1500, Writes), "글자 칸을 알아보지 못했다: " + open); b.Eval(close); Assert.IsTrue(Until(1500, () => !Writes()), "글자 칸이 닫힌 것을 모른다: " + close);
                }
                var looks = new List<double>(); for (var i = 0; i < 300; i++) { var t = Stopwatch.GetTimestamp(); Writes(); looks.Add(Stopwatch.GetElapsedTime(t).TotalMilliseconds); } Console.WriteLine("글자 칸 살피기 " + Shape(looks));
                b.Send("import time; time.sleep(1)"); Thread.Sleep(150); var w = Stopwatch.StartNew(); Assert.AreEqual(Sight.Mute, eyes.Look(b.Ahead, "blender")); Assert.IsTrue(w.ElapsedMilliseconds is >= 100 and < 260, $"{w.ElapsedMilliseconds}"); b.Hear();
            }

            // 키 설정
            Assert.IsTrue(Until(2000, () => s.On(() => s.Link.Keys.Count) == Packs.All["blender"].Actions.Count), $"{s.On(() => s.Link.Keys.Count)}");
            var off = Packs.All["blender"].Actions.Where(a => s.Link.Keys["blender." + a.Key] != a.Value.Win).Select(a => a.Key).ToList(); Assert.IsEmpty(off, string.Join(' ', off));

            // Blender가 바쁘면 1초 안에 포기하고, 한가해진 뒤에도 하지 않는다.
            b.Eval("bpy.ops.object.select_all(action='SELECT')"); b.Send("import time; time.sleep(2.2)"); Thread.Sleep(100); var (late, waited) = s.Run(b.Id, "hide", b.Ahead);
            Assert.AreEqual(new Done("cancelled", "app_busy"), late); Assert.IsTrue(waited is > 700 and < 1300, $"{waited}"); b.Hear(); Thread.Sleep(300); Assert.AreEqual("0", b.Eval("sum(o.hide_get() for o in bpy.context.scene.objects)"), "늦은 부탁은 실행하지 않는다");
            Assert.AreEqual(new Done("done"), s.Run(b.Id, "hide", b.Ahead).Done); Assert.AreEqual("3", b.Eval("sum(o.hide_get() for o in bpy.context.scene.objects)")); Assert.AreEqual(new Done("done"), s.Run(b.Id, "reveal", b.Ahead).Done);

            // 오래 걸리는 일은 시작했다는 것을 알고 기다리다가 보냈다고 답한다.
            b.Eval("bpy.ops.object.select_all(action='DESELECT'); bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=7, radius=2); bpy.context.object.data.remesh_voxel_size = 0.0045; bpy.ops.object.mode_set(mode='SCULPT')");
            Assert.IsTrue(Until(2000, () => s.On(() => s.Link.Of(b.Id)).Mode == "SCULPT")); Assert.AreEqual(new Done("cancelled", "wrong_mode"), s.Run(b.Id, "duplicate", b.Ahead).Done); Thread.Sleep(300); clock.Restart(); var (slow, held) = s.Run(b.Id, "remesh", b.Ahead); Assert.AreEqual("done", slow.State == "sent" ? "done" : slow.State, slow.ToString());
            b.Eval("1"); Console.WriteLine($"오래 걸리는 일: 답 {slow.State} {held:0} ms, 실제 {clock.Elapsed.TotalMilliseconds:0} ms"); b.Eval("bpy.ops.object.mode_set(mode='OBJECT'); bpy.ops.object.delete()"); Lap();
            b.Eval("late = lambda *_: time.sleep(2.8); bpy.app.handlers.undo_post.append(late)"); var (sent, until) = s.Run(b.Id, "undo", b.Ahead); Assert.AreEqual(new Done("sent"), sent); Assert.IsTrue(until is > 2400 and < 2700, $"{until}"); b.Eval("bpy.app.handlers.undo_post.remove(late)");

            // 렌더링
            b.Eval("s = bpy.context.scene; s.render.engine = 'BLENDER_WORKBENCH'; s.render.resolution_x = s.render.resolution_y = 64; s.frame_end = 40; s.render.filepath = " + JsonSerializer.Serialize(Path.Combine(s.Folder, "frame")) + "; bpy.context.preferences.view.render_display_type = 'NONE'");
            Assert.AreEqual(new Done("done"), s.Run(b.Id, "render", b.Ahead).Done);
            Assert.IsTrue(Until(20000, () => s.On(() => s.Link.Jobs) is [{ State: "done", App: "Blender", Kind: "render", Unit: "frame" }])); var one = s.On(() => s.Link.Jobs)[0]; Console.WriteLine($"한 장 {one.ElapsedMs} ms"); Assert.IsNull(one.Total); Assert.IsTrue(one.AgeMs < 1000);
            var before = s.Reports; b.Eval("bpy.ops.render.render('INVOKE_DEFAULT', animation=True)"); var steps = new HashSet<int?>();
            Assert.IsTrue(Until(30000, () => { var j = s.On(() => s.Link.Jobs)[0]; steps.Add(j.Done); return j is { State: "done", Done: 40, Total: 40 } && j.Id != one.Id; })); Console.WriteLine($"40장 {s.On(() => s.Link.Jobs)[0].ElapsedMs} ms, 본 진행 {steps.Count}, 알림 {s.Reports - before}");
            Assert.IsTrue((s.Reports - before) <= s.On(() => s.Link.Jobs)[0].ElapsedMs / 250 + 5, "진행은 모아서 알린다");

            // 다시 이어지면 끝난 지 얼마나 됐는지 안다.
            Thread.Sleep(1200); var age = s.On(() => s.Link.Jobs)[0].AgeMs; Assert.IsTrue(age is > 1000 and < 5000, $"{age}");

            // 사용자가 애드온을 껐다 켠다. 잠깐은 다시 이어지기를 기다리고 그 뒤에는 단축키로 쓴다.
            b.Eval("bpy.ops.preferences.addon_disable(module='bl_ext.user_default.deck_link')"); Assert.IsTrue(Until(2000, () => s.On(() => s.Link.Of(b.Id)) == ("lost", null))); Assert.AreEqual("installed", s.Link.Card.State);
            Assert.IsTrue(Until(11000, () => s.On(() => s.Link.Of(b.Id)) == ("none", null))); Assert.IsTrue(Until(16000, () => s.Link.Card.Steps == Deck.Pc.App.Say("blenderOff")), s.Link.Card.ToString());
            b.Eval("bpy.ops.preferences.addon_enable(module='bl_ext.user_default.deck_link')"); Assert.IsTrue(Until(4000, () => s.On(() => s.Link.Of(b.Id)) == ("on", "OBJECT"))); Assert.IsTrue(Until(1000, () => s.Link.Card is { State: "connected", Steps: null }), s.Link.Card.ToString());

            // 켜 둔 채로 지우려 하면 닫힐 때까지 기다린다. 마음을 바꿔도 된다.
            bool Waits() => s.Link.Card.Steps == Deck.Pc.App.Say("blenderCloseRemove");
            s.Link.Do("remove"); Assert.IsTrue(Until(1000, Waits), s.Link.Card.ToString()); Assert.AreEqual(("connected", "cancel"), (s.Link.Card.State, s.Link.Card.Action));
            s.Link.Do("cancel"); Assert.IsTrue(Until(1000, () => s.Link.Card is { State: "connected", Steps: null, Action: "remove" }), s.Link.Card.ToString()); Assert.IsFalse(Until(2000, Waits), "그만둔 일을 다시 꺼내지 않는다");
            s.Link.Do("remove"); s.Link.Do("cancel"); s.Link.Do("remove"); Assert.IsTrue(Until(1000, Waits), s.Link.Card.ToString());

            // 렌더링하던 Blender가 갑자기 사라진다.
            b.Eval("bpy.context.scene.frame_end = 100000; bpy.ops.render.render('INVOKE_DEFAULT', animation=True)"); Assert.IsTrue(Until(5000, () => s.On(() => s.Link.Jobs)[0] is { State: "running", Total: 100000 }));
            b.Process.Kill(); Assert.IsTrue(Until(3000, () => !s.Link.Up)); Assert.AreEqual(("lost", null), s.On(() => s.Link.Of(b.Id))); Assert.AreEqual(new Done("failed", "link_lost"), s.Run(b.Id, "front", null).Done);
            Assert.IsTrue(Until(5000, () => s.On(() => s.Link.Jobs)[0].State == "failed"), "끝까지 하지 못한 렌더링"); Lap();
        }
        Assert.IsTrue(Until(60000, () => s.Link.Card is { State: "not_installed", Steps: null, Version: null }), s.Link.Card.ToString()); Console.WriteLine($"닫힌 뒤 제거까지 {Lap():0} ms · 알림 이음 {s.Linked} 작업 {s.Reports} 키 {s.Learned} 상태 {s.Cards}");
        Assert.IsTrue(Until(12000, () => s.On(() => s.Link.Of(1)).State == "none"));
    }
}
