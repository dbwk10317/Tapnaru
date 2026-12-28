using System.Net;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text;
using System.Text.Json.Nodes;
using Deck.Pc;
using static Deck.Tests.Vectors;

namespace Deck.Tests;

/// <summary>창이나 장치에 묻지 않는 부품들. 임시 폴더만 쓴다.</summary>
[TestClass]
public sealed class PartsTests
{
    private static string Fresh() => Directory.CreateTempSubdirectory("deck-").FullName;

    [TestMethod(DisplayName = "화면의 명령은 짧고 종류가 있는 JSON 객체만 받는다")]
    public void ViewCommands()
    {
        Assert.IsNotNull(View.ReadMessage("{\"t\":\"ready\"}"));
        var log = new JsonObject { ["t"] = "log.export", ["name"] = "기록.txt", ["text"] = new string('가', HostLimits.Log) };
        Assert.IsNotNull(View.ReadMessage(log.ToJsonString()));
        log["text"] = new string('a', HostLimits.Log + 1);
        Assert.IsNull(View.ReadMessage(log.ToJsonString()));
        log["t"] = "ready";
        Assert.IsNull(View.ReadMessage(log.ToJsonString()));
        foreach (var m in new string?[] { null, "", "[]", "0", "{", "{}", "{\"t\":false}", "{\"t\":\"" + new string('a', 65537) + "\"}" })
            Assert.IsNull(View.ReadMessage(m));
    }

    // ── 저장 ──

    [TestMethod(DisplayName = "설정은 마지막 것이 남고 망가지면 앞의 정상 파일로 돌아간다")]
    public void Vaults()
    {
        var folder = Fresh(); var path = Path.Combine(folder, "a.json");
        static string? Read(string s) => s.StartsWith("좋음", StringComparison.Ordinal) ? s : null;
        int Unread() => Directory.GetFiles(folder, "*.unread").Length;
        try
        {
            using (var v = new Vault(folder))
            {
                Assert.IsNull(v.Load("a", Read)); Assert.AreEqual(0, Unread());
                for (var i = 0; i < 500; i++) v.Save("a", "좋음 " + i);
                Assert.AreEqual("좋음 499", v.Load("a", Read), "아직 쓰는 중이어도 마지막 내용을 읽어야 한다");
                // 쓰는 동안 같은 내용을 또 맡긴다.
                for (var i = 0; i < 500; i++) { v.Save("s", "좋음 같은 것"); if (i % 7 == 0) Thread.Sleep(0); }
                Assert.IsTrue(v.Flush(5000)); using (var other = new Vault(folder)) Assert.AreEqual("좋음 같은 것", other.Load("s", Read));
                v.Save("a", "좋음 끝"); v.Save("b", "좋음 다른 것");
            }
            Assert.AreEqual("좋음 끝", File.ReadAllText(path), "끝낼 때 밀린 것을 써야 한다"); Assert.IsFalse(File.Exists(path + ".new"));
            // 쓰다가 꺼진 것처럼 망가뜨린다.
            File.WriteAllBytes(path, new byte[40]);
            using (var v = new Vault(folder)) { StringAssert.StartsWith(v.Load("a", Read), "좋음 "); Assert.AreEqual(1, Unread()); v.Save("a", "좋음 새것"); Assert.AreEqual("좋음 새것", v.Load("a", Read)); Assert.AreEqual("좋음 다른 것", v.Load("b", Read)); }
            File.WriteAllBytes(path, [0xFF, 0xFE, 0x80]); File.WriteAllText(path + ".bak", "");
            using (var v = new Vault(folder)) { Assert.IsNull(v.Load("a", Read)); Assert.IsTrue(Unread() >= 2); }

            // 다른 프로그램이 파일을 붙들고 있으면 알리고, 놓으면 다음 저장이 된다.
            using (var v = new Vault(folder))
            {
                var fell = 0; v.Failed = _ => Interlocked.Increment(ref fell);
                v.Save("c", "좋음 1"); Assert.IsTrue(v.Flush(3000));
                using (File.Open(Path.Combine(folder, "c.json"), FileMode.Open, FileAccess.Read, FileShare.None)) { v.Save("c", "좋음 2"); Assert.IsTrue(v.Flush(3000)); Assert.AreEqual(1, fell); }
                Assert.AreEqual("좋음 2", v.Load("c", Read), "쓰지 못했어도 마지막 내용은 잃지 않는다"); using (var other = new Vault(folder)) Assert.AreEqual("좋음 1", other.Load("c", Read), "디스크에는 앞의 것이 남아 있다");
                v.Save("c", "좋음 3"); Assert.AreEqual("좋음 3", v.Load("c", Read)); Assert.AreEqual(1, fell);
            }
            using (var v = new Vault(folder)) Assert.AreEqual("좋음 3", v.Load("c", Read));
            // 처음 켤 때는 창보다 저장이 먼저다. 듣는 곳이 정해지기 전에 실패한 것도 한 번 알린다.
            using (var v = new Vault(folder)) using (File.Open(Path.Combine(folder, "c.json"), FileMode.Open, FileAccess.Read, FileShare.None))
            {
                v.Save("c", "좋음 4"); Assert.IsTrue(v.Flush(3000)); int first = 0, second = 0; v.Failed = _ => Interlocked.Increment(ref first); Assert.AreEqual(1, first); v.Failed = _ => Interlocked.Increment(ref second); Assert.AreEqual(0, second);
                v.Save("c", "좋음 5"); Assert.IsTrue(v.Flush(3000)); Assert.AreEqual((1, 1), (first, second));
            }
        }
        finally { Directory.Delete(folder, true); }
    }

    [TestMethod(DisplayName = "앱을 켜는 일이 막혀도 제때 한 번만 답하고, 밀린 것은 뒤늦게 열지 않는다")]
    public void Openings()
    {
        using var go = new ManualResetEventSlim(); var opened = new List<string>(); var said = new List<(string What, Done Done, double Ms)>(); var t = System.Diagnostics.Stopwatch.StartNew();
        using var programs = new Programs("시험", () => { }) { Launch = what => { lock (opened) opened.Add(what); if (what == "막힘") go.Wait(); return what != "없음"; } };
        void Ask(string what) { var at = t.Elapsed.TotalMilliseconds; programs.Run(what, d => { lock (said) said.Add((what, d, t.Elapsed.TotalMilliseconds - at)); }); }
        Done? Answer(string what, int from, int to) { for (var until = t.ElapsedMilliseconds + 4000; t.ElapsedMilliseconds < until; Thread.Sleep(2)) lock (said) if (said.FirstOrDefault(s => s.What == what) is { What: not null } s) { Assert.IsTrue(s.Ms >= from && s.Ms < to, $"{what} {s.Ms:0}ms"); return s.Done; } return null; }
        Ask("하나"); Ask("없음"); Assert.AreEqual(new Done("done"), Answer("하나", 0, 500)); Assert.AreEqual(new Done("failed", "app_refused"), Answer("없음", 0, 500));
        // 태블릿은 3초를 기다린다. 오가는 시간을 남기고 답해야 한다.
        Ask("막힘"); Ask("밀림"); Assert.AreEqual(new Done("sent"), Answer("막힘", 2000, 2700), "켜는 중이라고 한다"); Assert.AreEqual(new Done("cancelled", "expired"), Answer("밀림", 2000, 2700), "하지 않았다고 한다");
        go.Set(); Ask("다음"); Assert.AreEqual(new Done("done"), Answer("다음", 0, 500)); lock (opened) Assert.AreEqual("하나 없음 막힘 다음", string.Join(' ', opened)); lock (said) Assert.HasCount(5, said);
    }

    [TestMethod(DisplayName = "손댄 설정 파일을 읽어도 넘어지지 않는다")]
    public void Settings()
    {
        const string Id = "\"id\":\"h-0123456789abcdef\",\"salt\":\"0123456789abcdef01234567\"";
        var s = Pc.Settings.Read("{" + Id + "}")!; Assert.AreEqual("system", s.Lang); Assert.IsEmpty(s.Nodes); Assert.IsEmpty(s.Unlinked); Assert.IsNull(s.Folder); Assert.AreEqual("", s.Name);
        Assert.IsTrue(s.Tray); Assert.IsFalse(s.TrayHintSeen);
        var old = Pc.Settings.Read("{" + Id + ",\"tray\":false}")!;
        Assert.IsFalse(old.Tray); Assert.IsFalse(old.TrayHintSeen);
        var seen = Pc.Settings.Read((old with { TrayHintSeen = true }).Write())!;
        Assert.IsFalse(seen.Tray); Assert.IsTrue(seen.TrayHintSeen);
        s = Pc.Settings.Read("{" + Id + ",\"lang\":\"invalid-test\",\"folder\":null,\"place\":null,\"모르는 것\":[1,2]}")!; Assert.AreEqual("system", s.Lang); Assert.IsNull(s.Folder);
        foreach (var bad in new[] { "", "null", "[]", "{}", "{\"id\":\"h\",\"salt\":\"x\"}", "{\"id\":\"../../../x\",\"salt\":\"0123456789abcdef01234567\"}", "{" + Id + ",\"nodes\":[null]}", "{" + Id + ",\"nodes\":null}", "{" + Id + ",\"name\":null}", "{" + Id + ",\"nodes\":[{\"id\":\"n\"}]}", "{" + Id + ",\"unlinked\":[null]}", "{" + Id + ",\"tray\":\"예\"}", "{" + Id + "" })
            Assert.IsNull(Pc.Settings.Read(bad), bad);
        // 태블릿과 창에 그대로 보이는 이름이다. 보이지 않는 글자를 걷어 내고 길이를 맞춘다.
        foreach (var (given, want) in new[] { (@" \u0007작업\u202E실\n ", "작업실"), (new string('x', 40), new string('x', 32)), (@"\t \n", "") })
            Assert.AreEqual(want, Pc.Settings.Read("{" + Id + ",\"name\":\"" + given + "\"}")!.Name);
        var full = s with { Name = "작업실", Lang = "en", Tray = true, Metrics = false, Folder = @"D:\일", Nodes = [new("n-1", "NAS", "folder", @"\\nas\일")], Unlinked = ["resolve"], Place = [1, 2, 3, 4, 0] };
        var back = Pc.Settings.Read(full.Write())!; Assert.AreEqual(full.Write(), back.Write()); Assert.AreEqual(full.Nodes[0], back.Nodes[0]);
    }

    [TestMethod(DisplayName = "창의 테마를 저장하되 작업 표시줄과 고대비는 Windows를 따른다")]
    public void AppTheme()
    {
        var system = new Pc.Theme(false, false, false, true);
        var prefs = new Pc.Settings { Id = "h-0123456789abcdef", Salt = "0123456789abcdef01234567", Appearance = "dark" };
        Assert.AreEqual("dark", Pc.Settings.Read(prefs.Write())!.Appearance);
        Assert.AreEqual("system", (prefs with { Appearance = "?" }).Appearance);
        Assert.AreEqual("tablet", (prefs with { Skin = "bad" }).Skin);
        Assert.AreEqual("ko", Presentation.Language("ko-KR"));
        Assert.AreEqual("en", Presentation.Language("zz-ZZ"));
        Assert.AreEqual(("aurora", true, system with { Paper = Presentation.Paper("aurora", false) }), system.Resolve(prefs, "aurora", false));
        Assert.AreEqual(("space", false, system with { Dark = true, Paper = Presentation.Paper("space", true) }), system.Resolve(prefs, "invalid", false));
        Assert.AreEqual(("space", false, system with { Dark = true, Paper = Presentation.Paper("space", true) }), system.Resolve(prefs, null, null));
        var silver = prefs with { Skin = "silver", Appearance = "preset" };
        Assert.AreEqual(("silver", false, system with { Paper = Presentation.Paper("silver", false) }), system.Resolve(Pc.Settings.Read(silver.Write())!, "space", true));
        var protectedTheme = system with { Contrast = true, Dark = true };
        Assert.AreEqual(protectedTheme, protectedTheme.Resolve(prefs, "aurora", false).Window);
        var text = new Text("이름", "Name", new() { ["fr"] = "Nom" });
        Assert.AreEqual("Nom!", text.Map(s => s + "!").Of("fr"));
        Assert.AreEqual("Name", text.Of("unknown"));
        Assert.AreEqual(system, system.ForApp("system"));
        Assert.AreEqual(system with { Dark = true }, system.ForApp("dark"));
        Assert.AreEqual(system, system.ForApp("dark").ForApp("light"));
        var contrast = system with { Contrast = true };
        Assert.AreEqual(contrast, contrast.ForApp("dark"));
    }

    // ── 그림 ──

    [System.Runtime.InteropServices.DllImport("user32")] private static extern bool DrawIconEx(nint dc, int x, int y, nint icon, int w, int h, uint step, nint brush, uint flags);
    [System.Runtime.InteropServices.DllImport("gdi32")] private static extern nint CreateCompatibleDC(nint dc);
    [System.Runtime.InteropServices.DllImport("gdi32")] private static extern nint SelectObject(nint dc, nint what);
    [System.Runtime.InteropServices.DllImport("gdi32")] private static extern bool DeleteDC(nint dc);
    [System.Runtime.InteropServices.DllImport("gdi32")] private static extern bool DeleteObject(nint what);
    [System.Runtime.InteropServices.DllImport("gdi32")] private static extern unsafe nint CreateDIBSection(nint dc, int* info, uint use, uint** bits, nint section, uint offset);

    [TestMethod(DisplayName = "앱 아이콘의 색은 투명도가 곱해져 오든 그대로 오든 같다. 둘레가 밝게 번지지 않는다")]
    public void IconColours()
    {
        var r = new Random(1); int plains = 0;
        for (var round = 0; round < 300; round++)
        {
            byte[] want = new byte[96 * 4], plain = new byte[want.Length], times = new byte[want.Length]; int top = round % 3 == 0 ? 40 : 256;      // 어두운 그림도 섞는다.
            for (var i = 0; i < want.Length; i += 4)
            {
                var a = r.Next(4) switch { 0 => 0, 1 => 255, _ => r.Next(1, 255) }; want[i + 3] = plain[i + 3] = times[i + 3] = (byte)a;
                for (var c = 0; c < 3; c++) { var v = a == 0 ? 0 : r.Next(top); want[i + c] = plain[i + 2 - c] = (byte)v; times[i + 2 - c] = (byte)((v * a + 127) / 255); }
            }
            Icons.Straighten(times); for (var i = 0; i < want.Length; i++) Assert.IsTrue(i % 4 == 3 ? times[i] == want[i] : Math.Abs(times[i] - want[i]) <= 128 / Math.Max(1, (int)want[i | 3]) + 1, $"{round} {i} {times[i]} {want[i]} {want[i | 3]}");
            // 어느 색도 투명도를 넘지 않는 그림은 두 뜻이 다 될 수 있다. 그런 그림이 아니면 그대로 나와야 한다.
            if (!Enumerable.Range(0, 96).Any(p => plain[p * 4 + 3] < Math.Max(plain[p * 4], Math.Max(plain[p * 4 + 1], plain[p * 4 + 2])))) continue;
            Icons.Straighten(plain); CollectionAssert.AreEqual(want, plain, $"{round}"); plains++;
        }
        Assert.IsTrue(plains > 250, $"{plains}");
    }

    [TestMethod(DisplayName = "앱 아이콘은 크기를 바꿔도 색과 자리가 그대로이고, 투명한 점의 색이 새어 나오지 않는다")]
    public void IconSizes()
    {
        foreach (var side in new[] { 48, 64, 65, 128, 154, 256 })
        {
            // 한 가지 색의 원. 바깥의 투명한 점에는 엉뚱한 색이 들어 있다.
            var dots = new byte[side * side * 4]; double mid = side / 2.0, far = side * .4;
            for (var y = 0; y < side; y++) for (var x = 0; x < side; x++)
            {
                var a = Math.Clamp(far - Math.Sqrt(Math.Pow(x + .5 - mid, 2) + Math.Pow(y + .5 - mid, 2)) + .5, 0, 1); var i = (y * side + x) * 4;
                (dots[i], dots[i + 1], dots[i + 2], dots[i + 3]) = a > 0 ? ((byte)200, (byte)90, (byte)30, (byte)Math.Round(a * 255)) : ((byte)0, (byte)255, (byte)255, (byte)0);
            }
            var b = Icons.Fit(dots, side, Icons.Side); Assert.AreEqual(Icons.Side * Icons.Side * 4, b.Length); double area = 0, sx = 0, sy = 0;
            for (var y = 0; y < Icons.Side; y++) for (var x = 0; x < Icons.Side; x++)
            {
                int i = (y * Icons.Side + x) * 4, a = b[i + 3]; area += a / 255.0; sx += (x + .5) * a / 255; sy += (y + .5) * a / 255;
                if (a > 24) Assert.IsTrue(Math.Abs(b[i] - 200) <= 6 && Math.Abs(b[i + 1] - 90) <= 6 && Math.Abs(b[i + 2] - 30) <= 6, $"{side} {x},{y} {b[i]} {b[i + 1]} {b[i + 2]} {a}");
                // 원의 안쪽은 꽉 차고 바깥은 비어 있다.
                var d = Math.Sqrt(Math.Pow(x + .5 - 48, 2) + Math.Pow(y + .5 - 48, 2)); if (d < 96 * .4 - 3) Assert.IsTrue(a >= 250, $"{side} {x},{y} {a}"); if (d > 96 * .4 + 4) Assert.IsTrue(a <= 6, $"{side} {x},{y} {a}");
            }
            Assert.AreEqual(Math.PI * Math.Pow(96 * .4, 2), area, 40, $"{side}"); Assert.AreEqual(48, sx / area, .05, $"{side}"); Assert.AreEqual(48, sy / area, .05, $"{side}");
        }
        // 왼쪽 위가 왼쪽 위에 남는다.
        var corner = new byte[48 * 48 * 4]; for (var y = 0; y < 24; y++) for (var x = 0; x < 12; x++) corner[(y * 48 + x) * 4 + 3] = 255;
        var c = Icons.Fit(corner, 48, 96); Assert.AreEqual(255, c[(10 * 96 + 5) * 4 + 3]); Assert.AreEqual(255, c[(40 * 96 + 18) * 4 + 3]); Assert.AreEqual(0, c[(10 * 96 + 40) * 4 + 3]); Assert.AreEqual(0, c[(60 * 96 + 5) * 4 + 3]);
        Assert.AreSame(corner, Icons.Fit(corner, 48, 48));
    }

    [TestMethod(DisplayName = "작은 아이콘에 셸이 둘러 준 상자를 알아보고, 앱의 그림은 상자로 보지 않는다")]
    public void IconBoxes()
    {
        static byte[] Make(Func<int, int, uint> dot) { var b = new byte[96 * 96 * 4]; for (var y = 0; y < 96; y++) for (var x = 0; x < 96; x++) BitConverter.TryWriteBytes(b.AsSpan((y * 96 + x) * 4), dot(x, y)); return b; }
        static int Edge(int x, int y) => Math.Min(Math.Min(x, y), Math.Min(95 - x, 95 - y)); static int Corner(int x, int y) => Math.Min(x, 95 - x) + Math.Min(y, 95 - y);
        // Windows 11이 두르는 상자. 위와 왼쪽, 아래와 오른쪽의 색이 다르고 모서리가 둥글며 안이 옅게 칠해져 있다.
        var now = Make((x, y) => Edge(x, y) > 0 ? x is >= 24 and < 72 && y is >= 24 and < 72 ? 0xFF3080F0 : 0x24FFFFFF : Corner(x, y) switch { 0 => 0x0F000000, 1 => 0x2A555555, _ => y == 0 || x == 0 ? 0x30646464u : 0x2D494949u });
        Assert.IsTrue(Icons.Boxed(now)); Assert.IsTrue(Icons.Boxed(Make((x, y) => Edge(x, y) == 0 ? 0x40808080u : 0)), "한 가지 색의 얇은 상자");
        Assert.IsFalse(Icons.Boxed(new byte[96 * 96 * 4]), "빈 그림"); Assert.IsFalse(Icons.Boxed(Make((_, _) => 0xFF203040)), "꽉 찬 그림");
        Assert.IsFalse(Icons.Boxed(Make((x, y) => Corner(x, y) < 8 ? 0 : 0xFF203040)), "모서리가 둥근 그림"); Assert.IsFalse(Icons.Boxed(Make((x, y) => Edge(x, y) == 0 ? (uint)(0x20 + x % 7) << 24 : 0xFF203040)), "둘레가 부드러운 그림");
        Assert.IsFalse(Icons.Boxed(Make((x, y) => y == 95 ? 0u : Edge(x, y) == 0 ? 0x30646464u : 0)), "한 변이 없다");
    }

    [TestMethod(DisplayName = "크기만 다른 같은 그림을 알아보고, 색이나 모양이 다른 앱의 그림은 가려낸다")]
    public void IconTwins()
    {
        // 둥근 판에 흰 무늬를 얹은 그림. 크기마다 새로 그린다.
        static byte[] Make(int side, (int R, int G, int B) plate, double x, double y, double wide)
        {
            var b = new byte[side * side * 4];
            for (var v = 0; v < side; v++) for (var u = 0; u < side; u++)
            {
                double s = (u + .5) / side, t = (v + .5) / side, dx = Math.Max(Math.Abs(s - .5) - .3, 0), dy = Math.Max(Math.Abs(t - .5) - .3, 0), a = Math.Clamp((.2 - Math.Sqrt(dx * dx + dy * dy)) * side + .5, 0, 1), w = Math.Clamp((wide - Math.Sqrt((s - x) * (s - x) + (t - y) * (t - y))) * side + .5, 0, 1); var i = (v * side + u) * 4;
                (b[i], b[i + 1], b[i + 2], b[i + 3]) = ((byte)(plate.R + (255 - plate.R) * w), (byte)(plate.G + (255 - plate.G) * w), (byte)(plate.B + (255 - plate.B) * w), (byte)Math.Round(a * 255));
            }
            return b;
        }
        var small = Make(Icons.Small, (200, 60, 60), .5, .5, .2);
        Assert.IsTrue(Icons.Alike(Make(Icons.Side, (200, 60, 60), .5, .5, .2), small)); Assert.IsTrue(Icons.Alike(Make(Icons.Side, (206, 70, 64), .5, .5, .21), small), "크기에 맞춰 조금 다듬은 그림");
        Assert.IsFalse(Icons.Alike(Make(Icons.Side, (200, 125, 125), .5, .5, .2), small), "판의 색이 다르다"); Assert.IsFalse(Icons.Alike(Make(Icons.Side, (200, 60, 60), .3, .3, .2), small), "무늬의 자리가 다르다"); Assert.IsFalse(Icons.Alike(new byte[Icons.Side * Icons.Side * 4], small), "빈 그림");
    }

    [TestMethod(DisplayName = "PNG로 적은 그림이 한 점도 다르지 않게 돌아온다")]
    public void Pngs()
    {
        var r = new Random(2);
        foreach (var (wide, high) in new[] { (96, 96), (1, 1), (5, 3), (33, 2) }) for (var kind = 0; kind < 4; kind++)
        {
            var dots = new byte[wide * high * 4]; for (var i = 0; i < dots.Length; i++) dots[i] = kind switch { 0 => (byte)r.Next(256), 1 => (byte)(i / 4 + i % 4 * 60), 2 => 0, _ => (byte)(i / wide) };
            var (w, h, back) = Dots(Png.Encode(dots, wide, high)); Assert.AreEqual((wide, high), (w, h)); CollectionAssert.AreEqual(dots, back, $"{wide}×{high} {kind}");
        }
    }
    /// <summary>한 점에 R G B A 8비트인 PNG를 규격대로 푼다. 조각의 검사 값까지 본다.</summary>
    internal static (int Wide, int High, byte[] Dots) Dots(byte[] png)
    {
        static int Int(ReadOnlySpan<byte> b) => System.Buffers.Binary.BinaryPrimitives.ReadInt32BigEndian(b);
        CollectionAssert.AreEqual(new byte[] { 0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A }, png[..8]); int wide = 0, high = 0, at = 8; var packed = new MemoryStream(); var names = "";
        while (at < png.Length)
        {
            var n = Int(png.AsSpan(at)); var body = png.AsSpan(at + 4, n + 4); var crc = 0xFFFFFFFFu; foreach (var b in body) { crc ^= b; for (var k = 0; k < 8; k++) crc = (crc & 1) != 0 ? 0xEDB88320 ^ crc >> 1 : crc >> 1; }
            Assert.AreEqual((int)~crc, Int(png.AsSpan(at + 8 + n))); var name = Encoding.ASCII.GetString(body[..4]); names += name + " ";
            if (name == "IHDR") { (wide, high) = (Int(body[4..]), Int(body[8..])); CollectionAssert.AreEqual(new byte[] { 8, 6, 0, 0, 0 }, body[12..17].ToArray()); } else if (name == "IDAT") packed.Write(body[4..]);
            at += n + 12;
        }
        Assert.AreEqual("IHDR IDAT IEND ", names); packed.Position = 0; var raw = new MemoryStream(); using (var z = new System.IO.Compression.ZLibStream(packed, System.IO.Compression.CompressionMode.Decompress)) z.CopyTo(raw);
        var lines = raw.ToArray(); var row = wide * 4; Assert.AreEqual((row + 1) * high, lines.Length); var dots = new byte[row * high];
        for (var y = 0; y < high; y++) for (var x = 0; x < row; x++)
        {
            int a = x < 4 ? 0 : dots[y * row + x - 4], b = y == 0 ? 0 : dots[(y - 1) * row + x], c = x < 4 || y == 0 ? 0 : dots[(y - 1) * row + x - 4], p = a + b - c, pa = Math.Abs(p - a), pb = Math.Abs(p - b), pc = Math.Abs(p - c);
            dots[y * row + x] = (byte)(lines[y * (row + 1) + 1 + x] + lines[y * (row + 1)] switch { 0 => 0, 1 => a, 2 => b, 3 => (a + b) / 2, 4 => pa <= pb && pa <= pc ? a : pb <= pc ? b : c, var f => throw new InvalidDataException($"{f}") });
        }
        return (wide, high, dots);
    }

    [TestMethod(DisplayName = "트레이의 일시 정지와 재개는 한 자리를 쓰고 종료는 항상 따로 둔다")]
    public void TrayMenu()
    {
        foreach (var lang in new[] { "ko", "en" })
        foreach (var paused in new[] { true, false })
        foreach (var stopped in new[] { true, false })
        {
            var all = Tray.Items(lang, paused, stopped);
            var items = all.OfType<Tray.Item>().ToArray();
            CollectionAssert.AreEqual(new[] { Tray.Command.Open, Tray.Command.Apps, Tray.Command.Log, Tray.Command.Settings,
                paused ? Tray.Command.Resume : Tray.Command.Pause, Tray.Command.Pair, Tray.Command.Quit }, items.Select(m => m.Action).ToArray());
            Assert.IsNull(all[^2]);
            Assert.IsTrue(items.All(m => m.Off == (stopped && m.Action is Tray.Command.Pause or Tray.Command.Resume or Tray.Command.Pair)));
            Assert.AreEqual(lang == "ko" ? $"{Pc.App.Name} 종료" : $"Quit {Pc.App.Name}", items[^1].Text);
            Assert.IsTrue(items.All(m => !string.IsNullOrWhiteSpace(m.Text)));
        }
    }

    [TestMethod(DisplayName = "트레이 아이콘은 어느 크기와 밝기에서도 원본대로 그려진다")]
    public unsafe void TrayIcons()
    {
        int worst = 0, drawn = 0; var head = stackalloc int[10]; head[0] = 40; head[3] = 32 << 16 | 1;
        foreach (var name in new[] { "tray-idle", "tray-control", "tray-paused" })
        {
            using var file = Pc.App.Open(name)!; var mask = new byte[file.Length]; file.ReadExactly(mask); var sizes = mask[1..(1 + mask[0])];
            Assert.AreEqual(1 + mask[0] + sizes.Sum(s => s * s), mask.Length, name); CollectionAssert.AreEqual(sizes.Order().ToArray(), sizes);
            foreach (var size in sizes.Select(s => (int)s).Concat([18, 22, 36, 64])) foreach (var dark in new[] { true, false }) foreach (var back in new uint[] { 0x202020, 0xF3F3F3, 0x3366CC })
            {
                var icon = (nint)Tray.Make(mask, size, dark).Value; head[1] = size; head[2] = -size; uint* bits; var dc = CreateCompatibleDC(0); var map = CreateDIBSection(0, head, 0, &bits, 0, 0); var old = SelectObject(dc, map);
                try
                {
                    new Span<uint>(bits, size * size).Fill(back); Assert.IsTrue(DrawIconEx(dc, 0, 0, icon, size, size, 0, 0, 3));
                    int own = sizes.Last(s => s <= size), at = 1 + sizes.Length + sizes.TakeWhile(s => s < own).Sum(s => s * s), pad = (size - own) / 2, ink = dark ? 0xFF : 0x1C, full = 0;
                    for (var y = 0; y < size; y++) for (var x = 0; x < size; x++)
                    {
                        int u = x - pad, v = y - pad, a = u >= 0 && v >= 0 && u < own && v < own ? mask[at + v * own + u] : 0; if (a > 200) full++;
                        for (var k = 0; k < 24; k += 8) { int b = (int)(back >> k & 0xFF), want = (int)Math.Round(b + (ink - b) * a / 255.0), got = (int)(bits[y * size + x] >> k & 0xFF); worst = Math.Max(worst, Math.Abs(want - got)); }
                    }
                    Assert.IsTrue(full > own * own / 20, $"{name} {size} 거의 비었다"); drawn++;
                }
                finally { SelectObject(dc, old); DeleteObject(map); DeleteDC(dc); Windows.Win32.PInvoke.DestroyIcon((Windows.Win32.UI.WindowsAndMessaging.HICON)icon); }
            }
        }
        Console.WriteLine($"{drawn}장 · 가장 큰 차이 {worst}/255"); Assert.IsTrue(worst <= 2, $"{worst}");
    }

    // ── 키 ──

    [TestMethod(DisplayName = "입력이 일부만 들어갔으면 남은 키를 떼고 한글 상태를 되돌린다")]
    public void Stuck()
    {
        const ushort Toggle = 0x15;
        foreach (var hangul in new[] { false, true }) for (var n = 1; n <= 5; n++)
        {
            var keys = Enumerable.Range(0, n).Select(k => new Keys.Code((ushort)(0x41 + k), 0, false)).ToArray(); var all = Typist.Plan(keys, hangul);
            // 눌린 채 남은 것과 한글 상태. 한영 키는 누를 때 바뀐다.
            (HashSet<ushort> Down, bool Hangul, List<ushort> Typed) Play(IEnumerable<Typist.Step> steps)
            {
                var down = new HashSet<ushort>(); var on = hangul; var typed = new List<ushort>();
                foreach (var s in steps) { if (s.Up) Assert.IsTrue(down.Remove(s.Key.Vk), "누르지 않은 키를 뗐다"); else { Assert.IsTrue(down.Add(s.Key.Vk), "눌린 키를 또 눌렀다"); if (s.Key.Vk == Toggle) on = !on; else { Assert.IsFalse(on, "한글로 조합된다"); typed.Add(s.Key.Vk); } } }
                return (down, on, typed);
            }
            var whole = Play(all); Assert.IsEmpty(whole.Down); Assert.AreEqual(hangul, whole.Hangul); CollectionAssert.AreEqual(keys.Select(k => k.Vk).ToList(), whole.Typed);
            Assert.IsEmpty(Typist.Rest(all, 0)); Assert.IsEmpty(Typist.Rest(all, all.Length));
            for (var sent = 1; sent < all.Length; sent++) { var end = Play(all[..sent].Concat(Typist.Rest(all, sent))); Assert.IsEmpty(end.Down, $"{hangul} 키 {n}개 가운데 {sent}"); Assert.AreEqual(hangul, end.Hangul); Assert.AreEqual(Math.Min(n, Math.Max(0, hangul ? sent - 2 : sent)), end.Typed.Count); }
        }
    }

    [TestMethod(DisplayName = "누른 키들을 조합 하나로 읽는다")]
    public void Combinations()
    {
        const ushort LCtrl = 0xA2, RCtrl = 0xA3, LShift = 0xA0, LAlt = 0xA4, LWin = 0x5B, K = 0x4B, F13 = 0x7C, Enter = 0x0D, Hangul = 0x15;
        var c = new Combination(); (bool, string?) Down(ushort vk, bool ext = false) => c.Feed(vk, ext, false); (bool, string?) Up(ushort vk, bool ext = false) => c.Feed(vk, ext, true);
        c.Reset([]);
        Assert.AreEqual((true, null), Down(LCtrl)); Assert.AreEqual((true, "Ctrl+K"), Down(K)); Assert.AreEqual((true, null), Down(K), "누르고 있어 되풀이됐다"); Assert.AreEqual((true, null), Up(K)); Assert.AreEqual((true, null), Up(LCtrl), "조합에 쓴 수정 키는 따로 알리지 않는다");
        Assert.AreEqual((true, "K"), Down(K)); Assert.AreEqual((true, null), Up(K)); Assert.AreEqual((true, "F13"), Down(F13)); Up(F13);
        // 누른 순서와 상관없이 정해진 차례로 적는다.
        Down(LShift); Down(LWin); Down(LAlt); Down(RCtrl, true); Assert.AreEqual((true, "Ctrl+Alt+Shift+Win+Enter"), Down(Enter)); Up(Enter); Up(LShift); Up(LWin); Up(LAlt); Up(RCtrl, true);
        // 수정 키만 눌렀다 뗀다.
        Down(LCtrl); Down(LShift); Assert.AreEqual((true, "Ctrl+Shift"), Up(LShift)); Assert.AreEqual((true, null), Up(LCtrl));
        // 기록하기 전부터 눌려 있던 것
        c.Reset(["Ctrl"]); Assert.AreEqual((true, null), Down(LCtrl), "되풀이된 것이다"); Assert.AreEqual((true, "K"), Down(K)); Assert.AreEqual((false, null), Up(LCtrl), "앱도 뗀 것을 알아야 한다"); Up(K); Down(LCtrl); Assert.AreEqual((true, "Ctrl+K"), Down(K)); Up(K); Up(LCtrl);
        c.Reset([]); Assert.AreEqual((false, null), Up(K), "기록하기 전부터 눌려 있던 글자 키를 뗀다"); Assert.AreEqual((false, null), Down(Hangul), "이름이 없는 키는 그대로 보낸다"); Assert.AreEqual((false, null), Up(Hangul));
        Down(LCtrl); Down(K); c.Reset([]); Assert.AreEqual((true, "K"), Down(K), "다시 시작하면 앞의 것을 잊는다");
    }

    // ── 네트워크 ──

    [TestMethod(DisplayName = "집 안 주소만 알린다")]
    public void Homes()
    {
        foreach (var a in new[] { "10.0.0.1", "10.255.1.2", "172.16.0.1", "172.31.255.254", "192.168.0.1", "192.168.255.1" }) Assert.IsTrue(Net.Home(IPAddress.Parse(a)), a);
        foreach (var a in new[] { "9.255.255.255", "11.0.0.1", "172.15.0.1", "172.32.0.1", "192.167.1.1", "192.169.1.1", "169.254.1.1", "127.0.0.1", "100.64.0.1", "0.0.0.0", "8.8.8.8", "255.255.255.255", "::1", "fe80::1", "fd00::1" }) Assert.IsFalse(Net.Home(IPAddress.Parse(a)), a);
    }

    [TestMethod(DisplayName = "방화벽 규칙을 Windows와 같은 뜻으로 읽는다")]
    public void Walls()
    {
        const string Exe = @"C:\Users\a\AppData\Local\Programs\Deck\Deck.exe"; int[] ports = [47611, 47612, 47613]; IPAddress[] own = [IPAddress.Parse("192.168.50.20")];
        const int Private = 2, Public = 4, All = int.MaxValue;
        var allow = new Firewall.Rule(true, Exe, 6, "47611-47613", "LocalSubnet", "*", Private, true); var block = allow with { Allow = false, Ports = "*", From = "*" };
        bool Open(int active, params Firewall.Rule[] rules) => Firewall.Judge(new Firewall.Wall(active, 7, 0, 0, rules), Exe, ports, own);
        Assert.IsFalse(Open(Private)); Assert.IsTrue(Open(Private, allow)); Assert.IsFalse(Open(Public, allow), "공용 네트워크에는 해당하지 않는 규칙이다"); Assert.IsTrue(Open(Public, allow with { Profiles = All }));
        Assert.IsFalse(Open(Private | Public, allow), "두 네트워크에 모두 이어져 있다"); Assert.IsTrue(Open(Private | Public, allow, allow with { Profiles = Public }), "규칙 둘이 나눠 맡아도 된다");
        // 막는 규칙이 이긴다.
        Assert.IsFalse(Open(Private, allow, block)); Assert.IsFalse(Open(Private, block, allow)); Assert.IsTrue(Open(Private, allow, block with { Profiles = Public })); Assert.IsTrue(Open(Private, allow, block with { Program = @"C:\다른\Deck.exe" }));
        Assert.IsFalse(Open(Private, allow, block with { Program = "" }), "모든 프로그램을 막는 규칙"); Assert.IsTrue(Open(Private, allow, block with { Ports = "80,443,5000-6000" })); Assert.IsFalse(Open(Private, allow, block with { Ports = "80, 47612 ,443" }));
        Assert.IsTrue(Open(Private, allow, block with { From = "10.0.0.0/255.0.0.0" }), "다른 네트워크를 막는다"); Assert.IsFalse(Open(Private, allow, block with { From = "192.168.50.0/24" })); Assert.IsFalse(Open(Private, allow, block with { Protocol = 256, Ports = "" })); Assert.IsTrue(Open(Private, allow, block with { Protocol = 17 }));
        // 허용하는 범위가 모자라면 열린 것이 아니다.
        Assert.IsFalse(Open(Private, allow with { Ports = "47611,47612" })); Assert.IsTrue(Open(Private, allow with { Ports = "47611,47612-47613" })); Assert.IsTrue(Open(Private, allow with { Ports = "*" })); Assert.IsTrue(Open(Private, allow with { Protocol = 256, Ports = "" })); Assert.IsFalse(Open(Private, allow with { Protocol = 17 }));
        Assert.IsFalse(Open(Private, allow with { Everywhere = false }), "무선에서만 허용하는 규칙"); Assert.IsFalse(Open(Private, allow with { From = "192.168.51.0/24" })); Assert.IsTrue(Open(Private, allow with { From = "192.168.50.1-192.168.50.254" })); Assert.IsTrue(Open(Private, allow with { From = "192.168.50.0/255.255.255.0" })); Assert.IsFalse(Open(Private, allow with { From = "192.168.50.20/33" }));
        Assert.IsTrue(Open(Private, allow with { From = "10.0.0.1,LocalSubnet4" })); Assert.IsFalse(Open(Private, allow with { From = "fe80::/64" })); Assert.IsFalse(Open(Private, allow with { From = "Internet" })); Assert.IsTrue(Open(Private, allow with { From = "0.0.0.0/0" })); Assert.IsFalse(Open(Private, allow with { To = "10.0.0.5" }));
        Assert.IsTrue(Open(Private, allow with { Program = Exe.ToUpperInvariant() })); Assert.IsTrue(Open(Private, allow with { Program = "" }));
        Assert.IsFalse(Firewall.Judge(new Firewall.Wall(Private, 7, 0, 0, [allow with { From = "192.168.50.0/24" }]), Exe, ports, []), "주소를 모르면 맞는다고 하지 않는다");
        // 방화벽의 상태
        Assert.IsTrue(Firewall.Judge(new Firewall.Wall(Private, 0, 0, 0, []), Exe, ports, own), "꺼져 있다"); Assert.IsTrue(Firewall.Judge(new Firewall.Wall(Private, Public, 0, 0, []), Exe, ports, own), "이 네트워크에서는 꺼져 있다");
        Assert.IsFalse(Firewall.Judge(new Firewall.Wall(Private, 7, Private, 0, [allow]), Exe, ports, own), "모두 막는 중이다"); Assert.IsTrue(Firewall.Judge(new Firewall.Wall(Private, 7, 0, Private, []), Exe, ports, own), "규칙이 없으면 허용한다"); Assert.IsFalse(Firewall.Judge(new Firewall.Wall(Private, 7, 0, Private, [block]), Exe, ports, own));
    }

    private static Lane At(string adapter, params string[] at) => new(adapter, [.. at.Select(IPAddress.Parse)]);

    [TestMethod(DisplayName = "진짜 길이 있으면 가상 컴퓨터의 어댑터는 쓰지 않는다")]
    public void Picks()
    {
        var wire = At("유선", "192.168.50.20"); var air = At("무선", "192.168.50.21"); var spot = At("핫스팟", "192.168.137.1"); var guest = At("가상", "172.20.0.1");
        void Same(Lane[] want, params (Lane, bool, bool)[] all) => CollectionAssert.AreEqual(want, Net.Pick(all).ToArray());
        Same([wire], (guest, false, false), (wire, true, false)); Same([wire, air], (guest, false, false), (wire, true, false), (air, true, true));
        // 인터넷으로 나가는 길이 앞에 온다. 이 컴퓨터가 연 핫스팟은 나가는 길이 없어도 남긴다.
        Same([wire, spot], (spot, false, true), (guest, false, false), (wire, true, false)); Same([air, spot], (air, true, true), (spot, false, true));
        // 나가는 길이 하나도 없으면 가리지 않는다.
        Same([guest, wire], (guest, false, false), (wire, false, false)); Same([]);
    }

    [TestMethod(DisplayName = "한 어댑터가 막혀도 다른 어댑터로는 들어온다")]
    public void PerAdapter()
    {
        const string Exe = @"C:\Deck\Deck.exe"; int[] ports = [47611, 47612]; const int Private = 2, Public = 4, All = int.MaxValue;
        var wire = At("유선", "192.168.50.20"); var air = At("무선", "10.0.0.7", "10.0.0.8"); var allow = new Firewall.Rule(true, Exe, 6, "47611-47612", "LocalSubnet", "*", Private, true);
        IReadOnlyList<bool> Judge(int?[] kinds, Lane[] lanes, params Firewall.Rule[] rules) => Firewall.Judge(new Firewall.Wall(Private | Public, 7, 0, 0, rules), Exe, ports, lanes, kinds);
        void Same(bool[] want, IReadOnlyList<bool> got, string why) => CollectionAssert.AreEqual(want, got.ToArray(), why);
        Same([true, false], Judge([Private, Public], [wire, air], allow), "집의 유선은 열렸고 카페의 무선은 막혔다"); Same([true, true], Judge([Private, Public], [wire, air], allow with { Profiles = All }), "둘 다 열렸다"); Same([false, false], Judge([Private, Public], [wire, air]), "규칙이 없다");
        // 종류를 모르면 지금 켜져 있는 종류를 모두 통과해야 한다.
        Same([true, false], Judge([Private, null], [wire, air], allow), "모르는 쪽만 막혔다고 본다"); Same([true, true], Judge([Private, null], [wire, air], allow with { Profiles = All }), "모두 여는 규칙이면 몰라도 된다");
        // 규칙의 범위는 그 어댑터의 주소로만 따진다.
        Same([true, false], Judge([Private, Private], [wire, air], allow with { From = "192.168.50.0/24" }), "유선의 이웃만 허용한다"); Same([true, false], Judge([Private, Private], [wire, air], allow, allow with { Allow = false, From = "10.0.0.0/8" }), "무선의 이웃만 막는다");
        Same([true, false], Judge([Private, Private], [wire, air], allow with { To = "192.168.50.20" }), "유선의 주소로 온 것만 허용한다");
        // 아직 이어진 곳이 없으면 앞으로 생길 길 하나로 본다.
        Same([false], Judge([], [], allow), "공용까지 열려 있지 않다"); Same([true], Judge([], [], allow with { Profiles = All }), "어디로 이어지든 열려 있다");

        // 막힌 길이 있으면 열린 길의 주소로만 연다.
        void Doors(string[] at, string[] shut, Lane[] lanes, bool[]? open) { var (a, s) = Door.Plan(lanes, open); CollectionAssert.AreEqual(at, a.Select(x => x.ToString()).ToArray()); CollectionAssert.AreEqual(shut, s.ToArray()); }
        Doors(["0.0.0.0"], [], [wire, air], [true, true]); Doors(["0.0.0.0"], [], [wire, air], null); Doors(["0.0.0.0"], [], [], [true]); Doors(["0.0.0.0"], [], [], null);
        Doors(["192.168.50.20"], ["무선"], [wire, air], [true, false]); Doors(["10.0.0.7", "10.0.0.8"], ["유선"], [wire, air], [false, true]); Doors([], ["유선", "무선"], [wire, air], [false, false]); Doors([], [], [], [false]);

        // 일부만 막혔으면 그렇다고 말하고, 이어진 태블릿이 없을 때만 허용하기를 권한다. 모두 막혔을 때만 꼭 필요한 일이다.
        foreach (var (open, want) in new (bool[]?, string?)[] { (null, null), ([true], "open"), ([true, true], "open"), ([true, false], "partly"), ([false, true], "partly"), ([false, false], "blocked"), ([false], "blocked") }) Assert.AreEqual(want, Door.Sum(open));
        foreach (var linked in new[] { false, true })
        {
            Assert.IsEmpty(Center.Lacking(null, linked)); Assert.IsEmpty(Center.Lacking("open", linked));
            var all = Center.Lacking("blocked", linked); Assert.HasCount(1, all); Assert.IsTrue((bool)all[0]!["required"]!); Assert.AreEqual(Deck.Pc.App.Say("firewallWhy").Ko, (string?)all[0]!["why"]!["ko"]);
            var some = Center.Lacking("partly", linked); Assert.HasCount(linked ? 0 : 1, some); if (!linked) { Assert.IsFalse((bool)some[0]!["required"]!); Assert.AreEqual(Deck.Pc.App.Say("firewallPartly").Ko, (string?)some[0]!["why"]!["ko"]); }
        }
    }

    [TestMethod(DisplayName = "지켜볼 주소는 http와 https만 받는다")]
    public void WebAddresses()
    {
        foreach (var (text, want) in new[] { ("http://192.168.0.1", "http://192.168.0.1/"), ("https://nas.local:5001/상태", "https://nas.local:5001/%EC%83%81%ED%83%9C"), ("HTTP://Router/", "http://router/") }) Assert.AreEqual(want, Outposts.Address(text)?.AbsoluteUri, text);
        foreach (var bad in new[] { "", " ", "192.168.0.1", "nas", "ftp://nas/", "file:///C:/Windows", "javascript:alert(1)", "http://", "http://사람:암호@nas/", "http://user@nas/", "//nas/share", @"\\nas\share", "http://" + new string('a', 400) }) Assert.IsNull(Outposts.Address(bad), bad);
    }

    [TestMethod(DisplayName = "저장할 파일 이름에서 쓸 수 없는 글자를 뺀다")]
    public void FileNames()
    {
        foreach (var (name, want) in new[] { ("StreamDeck 기록 2026-12-25.txt", "StreamDeck 기록 2026-12-25.txt"), (@"..\..\a/b:c*?""<>|.txt", "abc.txt"), ("", "StreamDeck.txt"), (" . ", "StreamDeck.txt"), ("a\u202E\n.txt", "a.txt") })
            Assert.AreEqual(want.Replace("StreamDeck.txt", Pc.App.Name + ".txt", StringComparison.Ordinal), Center.FileOf(name), name);
        Assert.IsLessThanOrEqualTo(80, Center.FileOf(new string('가', 300)).Length);
    }

    // ── 사용자 단축키 ──

    [TestMethod(DisplayName = "단축키는 정한 수까지만 저장하고 그때도 표는 한 메시지에 담긴다")]
    public void Shortcuts()
    {
        const string Long = "Ctrl+Alt+Shift+PageDown"; static string Id(int i) => $"user.{new string('x', 60)}{i:000}"; var worst = 0;
        foreach (var label in new[] { new string('가', 24), string.Concat(Enumerable.Repeat("😀", 12)), new string('"', 24), new string('\u2028', 24) }) foreach (var pack in Packs.All.Keys)
        {
            var k = new Keymap(Os.Windows); for (var i = 0; i < Limits.Shortcuts; i++) k.User[Id(i)] = new UserKey(Long, label);
            worst = Math.Max(worst, Encoding.UTF8.GetByteCount(HostWire.Write(new FromHost.ActionMap("windows:" + new string('r', 120), 1_000_000, k.Items(new Focus.FrontApp("x", "x", pack, "active"), true)))));
        }
        Console.WriteLine($"가장 큰 표 {worst} 바이트"); Assert.IsLessThan(Limits.MessageBytes * 95 / 100, worst);

        // 승인을 기다리는 것까지 세므로 모두 승인해도 넘지 않는다.
        var saved = new HostSaved { User = new(Enumerable.Range(0, Limits.Shortcuts - 1).Select(i => KeyValuePair.Create(Id(i), new UserKey("Ctrl+J", "키")))), Proposals = new([KeyValuePair.Create("user.wait", new UserKey("F7", "기다림"))]) };
        var pc = new RunnerTests.Bare(); var host = new Host(pc, "spki", saved, s => saved = s); var screen = new HostScreen(host, pc);
        void Intent(string t, string id, bool allow = false) { using var o = System.Text.Json.JsonDocument.Parse(new JsonObject { ["t"] = t, ["id"] = id, ["allow"] = allow }.ToJsonString()); Assert.IsTrue(screen.Intent(o.RootElement)); }
        Intent("approval", "user.wait", true); Assert.HasCount(Limits.Shortcuts, saved.User); Assert.HasCount(Limits.Shortcuts, screen.Whole()["shortcuts"]!.AsArray());
        Intent("shortcut.remove", "user.wait"); Intent("shortcut.remove", "user.wait"); Intent("shortcut.remove", "blender.move"); Assert.HasCount(Limits.Shortcuts - 1, saved.User);
        Assert.AreEqual("단축키 삭제 · 기다림", (string?)screen.Whole()["log"]![0]!["text"]!["ko"]); Assert.AreEqual("모든 앱", (string?)screen.Whole()["shortcuts"]![0]!["app"]);
    }

    [TestMethod(DisplayName = "다른 프로그램이 먼저 가져가는 단축키는 까닭과 함께 잠근다")]
    public void Clashes()
    {
        var k = new Keymap(Os.Windows); k.User["user.one"] = new UserKey("Alt+Z", "화면 겹침"); var blender = new Focus.FrontApp("windows:blender", "Blender", "blender", "active");
        MapItem Now(string id, bool linked = false) => k.Items(blender, linked)[id]; var usual = Now("blender.xray"); Assert.AreEqual(new MapItem("Alt+Z", "keys"), usual);
        Assert.IsTrue(k.Take(new HashSet<string> { "Alt+Z", "Ctrl+S" })); Assert.IsFalse(k.Take(new HashSet<string> { "Ctrl+S", "Alt+Z" }), "같은 것이면 다시 알리지 않는다");
        Assert.AreEqual(new MapItem("Alt+Z", "none", "chord_taken"), Now("blender.xray")); Assert.AreEqual(new MapItem("Ctrl+S", "none", "chord_taken"), Now("common.save"));
        Assert.AreEqual("link", Now("blender.xray", linked: true).Via, "연동으로 실행하면 키를 보내지 않는다"); Assert.AreEqual(new MapItem("Alt+Z", "keys", Label: "화면 겹침"), Now("user.one"), "직접 기록한 단축키는 막지 않는다");
        // 앱에서 바꿔 둔 조합을 본다. 겹치지 않는 것으로 바꾸면 풀린다.
        k.Set(new Dictionary<string, string?> { ["blender.xray"] = "Ctrl+Alt+Z" }); Assert.AreEqual(new MapItem("Ctrl+Alt+Z", "keys"), Now("blender.xray"));
        k.Set(new Dictionary<string, string?>()); Assert.IsTrue(k.Take(new HashSet<string>())); Assert.AreEqual(usual, Now("blender.xray"));
    }

    // ── 신원 ──

    [TestMethod(DisplayName = "신원은 그대로 이어지고, 키가 망가졌을 때만 새로 만든다")]
    public void Self()
    {
        var name = "deck-lab-" + Guid.NewGuid().ToString("N"); var provider = CngProvider.MicrosoftSoftwareKeyStorageProvider;
        static void Works(Identity i) { using var key = i.Certificate.GetECDsaPrivateKey()!; using var open = i.Certificate.GetECDsaPublicKey()!; byte[] what = [1, 2, 3]; Assert.IsTrue(open.VerifyData(what, key.SignData(what, HashAlgorithmName.SHA256), HashAlgorithmName.SHA256)); }
        try
        {
            string first; using (var i = new Identity(name)) { first = i.Spki; Works(i); } using (var i = new Identity(name)) Assert.AreEqual(first, i.Spki);
            string file; using (var k = CngKey.Open(name, provider)) file = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "Microsoft", "Crypto", "Keys", k.UniqueName!);
            // 파일 전체, 앞부분, 암호로 잠근 끝부분이 망가진 것
            foreach (var how in new Func<byte[], byte[]>[] { b => new byte[b.Length], b => b[..(b.Length / 2)], b => { b[^40] ^= 0xFF; return b; } })
            {
                File.SetAttributes(file, FileAttributes.Normal); File.WriteAllBytes(file, how(File.ReadAllBytes(file))); var t = System.Diagnostics.Stopwatch.StartNew(); string next;
                using (var i = new Identity(name)) { next = i.Spki; Works(i); } Console.WriteLine($"새 신원까지 {t.ElapsedMilliseconds} ms"); Assert.AreNotEqual(first, next); using (var i = new Identity(name)) Assert.AreEqual(next, i.Spki); first = next;
            }
        }
        finally { Identity.Forget(name); }
        Assert.IsFalse(CngKey.Exists(name, provider));
    }

    // ── 앱 ──

    [TestMethod(DisplayName = "나중에 깐 Blender에 애드온이 없으면 그렇다고 말한다")]
    public void Lacking()
    {
        var folder = Fresh();
        // Windows의 작은 프로그램에 이름만 Blender로 붙인다. 판 번호가 있으면 된다. portable 폴더가 있으면 설정이 그 안에 있다.
        string Make(string name, string? has)
        {
            var at = Path.Combine(folder, name); var ours = Path.Combine(at, "portable", "extensions", "user_default", "deck_link"); Directory.CreateDirectory(ours); File.Copy(Path.Combine(Environment.SystemDirectory, "where.exe"), Path.Combine(at, "blender.exe"));
            if (has is not null) File.WriteAllText(Path.Combine(ours, "blender_manifest.toml"), $"id = \"deck_link\"\nversion = \"{has}\"\n"); return Path.Combine(at, "blender.exe");
        }
        LinkCard Of(string? connected, params string[] places) { using var done = new ManualResetEventSlim(); using var a = new BlenderAddon(folder, () => places, done.Set); a.Look(); if (places.Length > 0) Assert.IsTrue(done.Wait(Ample)); return a.Card(connected, null, false); }
        try
        {
            string good = Make("a", BlenderAddon.Newest), none = Make("b", null), old = Make("c", "0.0.1"), more = Deck.Pc.App.Say("blenderMore").Ko;
            Assert.AreEqual(("not_found", null, null), Is(Of(null))); Assert.AreEqual(("installed", null, "remove"), Is(Of(null, good))); Assert.AreEqual(("not_installed", null, "install"), Is(Of(null, none))); Assert.AreEqual(("outdated", null, "update"), Is(Of(null, old)));
            Assert.AreEqual(("outdated", more, "update"), Is(Of(null, good, none))); Assert.AreEqual(("outdated", more, "update"), Is(Of(null, none, old)));
            Assert.AreEqual(("connected", null, "remove"), Is(Of(BlenderAddon.Newest, good, none)), "이어져 있는 동안에는 그대로 둔다");
            // 한 번도 켜지 않은 것뿐이면 단추 대신 먼저 할 일을 말한다. 켠 적이 있는 것이 하나라도 있으면 그것에 넣는다.
            // portable 폴더가 없으면 설정은 %APPDATA%의 판 이름 폴더에 있다. 판 번호가 Windows의 것이라 그런 Blender는 없다.
            var fresh = Path.Combine(folder, "d", "blender.exe"); Directory.CreateDirectory(Path.GetDirectoryName(fresh)!); File.Copy(good, fresh);
            Assert.AreEqual(("not_installed", Deck.Pc.App.Say("blenderFirst").Ko, null), Is(Of(null, fresh))); Assert.AreEqual(("not_installed", null, "install"), Is(Of(null, fresh, none))); Assert.AreEqual(("connected", null, "remove"), Is(Of(BlenderAddon.Newest, fresh)));
        }
        finally { Directory.Delete(folder, true); }
        static (string, string?, string?) Is(LinkCard c) => (c.State, c.Steps?.Ko, c.Action);
    }

    [TestMethod(DisplayName = "저절로 이어질 연동과 사용자가 할 일이 남은 연동을 태블릿에 다르게 말한다")]
    [DataRow("not_found", false, null), DataRow("not_installed", false, "setup"), DataRow("installed", false, "wait"), DataRow("outdated", false, "wait"), DataRow("connected", false, "wait"), DataRow("failed", false, "off"), DataRow("off", false, "off")]
    [DataRow("installed", true, "off"), DataRow("outdated", true, "off"), DataRow("not_installed", true, "setup"), DataRow("off", true, "off"), DataRow("failed", true, "off")]
    public void Tells(string state, bool steps, string? told)
    {
        var card = new LinkCard("blender", "Blender", state, Steps: steps ? new Text("할 일", "To do") : null);
        Assert.AreEqual(told, card.Told(false)); Assert.AreEqual("on", card.Told(true));
    }

    [TestMethod(DisplayName = "업데이트한 앱도 같은 앱으로 보고 다른 앱과 섞지 않는다")]
    public void Identities()
    {
        string Id(string path) => Programs.IdentityOf(new Pc.Process(1, path, null, false));
        Assert.AreEqual(Id(@"C:\Users\a\AppData\Local\Discord\app-1.0.9001\Discord.exe"), Id(@"C:\Users\a\AppData\Local\Discord\app-1.0.9164\Discord.exe")); Assert.AreEqual(Id(@"C:\Program Files\X\1.2\x.exe"), Id(@"c:\program files\x\1.3.4-beta\X.EXE"));
        Assert.AreNotEqual(Id(@"C:\Program Files\X\a.exe"), Id(@"C:\Program Files\X\b.exe")); Assert.AreNotEqual(Id(@"C:\Program Files\Blender 5.3\blender.exe"), Id(@"C:\Program Files\Blender 4.2\blender.exe")); Assert.AreNotEqual(Id(@"C:\Python312\python.exe"), Id(@"C:\Python313\python.exe"));
        var program = Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles);
        Assert.IsTrue(Programs.Near(program + @"\Vendor\App\launcher.exe", program + @"\Vendor\App\bin\app.exe")); Assert.IsTrue(Programs.Near(program + @"\Vendor\App\bin\app.exe", program + @"\Vendor\App\launcher.exe")); Assert.IsTrue(Programs.Near(program + @"\App\a.exe", program + @"\App\A2.exe"));
        Assert.IsFalse(Programs.Near(program + @"\a.exe", program + @"\Other\b.exe"), "여러 프로그램이 모인 폴더"); Assert.IsFalse(Programs.Near(program + @"\App\a.exe", program + @"\App2\a.exe")); Assert.IsFalse(Programs.Near(@"C:\a.exe", @"C:\Tools\a.exe")); Assert.IsFalse(Programs.Near("", @"C:\Tools\a.exe")); Assert.IsFalse(Programs.Near(@"C:\Tools\X\a.exe", ""));
    }

    [TestMethod(DisplayName = "패키지 앱의 실행 파일을 설명서에서 읽는다. 읽을 수 없으면 모른다고 한다")]
    public void Manifests()
    {
        var folder = Fresh();
        try
        {
            var file = Path.Combine(folder, "AppxManifest.xml"); string? Of(string text, string app) { File.WriteAllText(file, text); return Programs.Runs(file, app); }
            var text = """
                <?xml version="1.0" encoding="utf-8"?>
                <Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10" xmlns:uap3="http://schemas.microsoft.com/appx/manifest/uap/windows10/3"><Identity Name="x" /><Applications>
                  <Application Id="App" Executable="app/One.exe" EntryPoint="Windows.FullTrustApplication"><Extensions><uap3:Extension Category="windows.appExecutionAlias" Id="Side" Executable="bin\side.exe" /></Extensions></Application>
                  <Application Id="Canva.Affinity" Executable="App\Affinity.exe" EntryPoint="Windows.FullTrustApplication" /><Application Id="Web" StartPage="https://example.com" /><Application Id="Odd" Executable="page.html" />
                </Applications></Package>
                """;
            Assert.AreEqual(@"App\Affinity.exe", Of(text, "canva.affinity"), "이름의 크기는 가리지 않는다"); Assert.AreEqual("app/One.exe", Of(text, "App"));
            foreach (var none in new[] { "Side", "Web", "Odd", "없는 앱", "" }) Assert.IsNull(Of(text, none), none);
            Assert.IsNull(Of(text[..^60], "없는 앱"), "잘린 파일"); Assert.IsNull(Of("", "App")); Assert.IsNull(Of("설명서가 아니다", "App")); Assert.IsNull(Of("<!DOCTYPE a [<!ENTITY b \"c\">]><Application Id=\"App\" Executable=\"a.exe\"/>", "App"), "바깥을 가리킬 수 있는 문서는 읽지 않는다");
            Assert.IsNull(Programs.Runs(file + ".없다", "App")); Assert.IsNull(Programs.Runs(folder, "App")); Assert.AreEqual("", Programs.ExeOf("Nobody.Nothing_0123456789abc!App"));
        }
        finally { Directory.Delete(folder, true); }
    }

    [TestMethod(DisplayName = "복잡한 아이콘도 태블릿의 크기 한도 안에서 보낸다")]
    public void IconLimit()
    {
        var dots = new byte[Icons.Side * Icons.Side * 4];
        Assert.AreEqual(Icons.Side, Dots(Icons.Encode(dots)).Wide);
        new Random(104).NextBytes(dots);
        Assert.IsTrue(Convert.ToBase64String(Png.Encode(dots, Icons.Side, Icons.Side)).Length > 45_000);
        var png = Icons.Encode(dots);
        Assert.IsTrue(Convert.ToBase64String(png).Length <= 45_000);
        var (w, h, _) = Dots(png);
        Assert.AreEqual((88, 88), (w, h));
    }

    [TestMethod(DisplayName = "설치 중에는 이름을 먼저 보내고 그림을 다시 읽는다. 지운 뒤 재설치하면 새 그림을 보낸다")]
    public void MenuChanges()
    {
        var root = Fresh(); var link = Path.Combine(root, "Vendor", "Note.lnk"); var reads = 0;
        try
        {
            Directory.CreateDirectory(Path.GetDirectoryName(link)!);
            using var apps = new Programs("시험", () => { })
            {
                Listing = () => File.Exists(link) ? [("노트", "app", @"C:\Vendor\Note.exe", "")] : [],
                Shown = _ => [], ReadIcon = (_, _) => Interlocked.Increment(ref reads) switch { 1 => null, 2 => [2], _ => [3] },
            };
            apps.WatchMenu(root);
            void Refresh()
            {
                Assert.IsTrue(SpinWait.SpinUntil(() => apps.MenuDue(Environment.TickCount64), Ample));
                Assert.IsFalse(apps.MenuDue(Environment.TickCount64));
                apps.Look(catalog: true);
            }
            File.WriteAllText(link, "1"); Refresh();
            Assert.IsTrue(SpinWait.SpinUntil(() => Volatile.Read(ref reads) == 1, Ample));
            var first = apps.List().Single();
            Assert.AreEqual("노트", first.Name); Assert.IsFalse(first.Icon); Assert.IsNull(first.Pack);
            // 셸이 뒤늦게 그림을 준비한 경우 파일 알림이 더 오지 않아도 한 번 더 시도한다.
            var now = Environment.TickCount64;
            Assert.IsFalse(apps.MenuDue(now + 1000));
            Assert.IsTrue(apps.MenuDue(now + 8000));
            Assert.IsFalse(apps.MenuDue(now + 20_000));
            apps.Look(catalog: true);
            Assert.IsTrue(SpinWait.SpinUntil(() => apps.Icon(first.Ref) == Convert.ToBase64String([2]), Ample));
            File.Delete(link); Refresh();
            Assert.IsTrue(SpinWait.SpinUntil(() => apps.List().Count == 0, Ample)); Assert.IsNull(apps.Icon(first.Ref));
            File.WriteAllText(link, "3"); Refresh();
            Assert.IsTrue(SpinWait.SpinUntil(() => apps.Icon(first.Ref) == Convert.ToBase64String([3]), Ample));
        }
        finally { Directory.Delete(root, true); }
    }

    [TestMethod(DisplayName = "재생 시간은 미디어의 시작 시각과 재생 속도를 따르고 일시 정지·길이 없음·지난 곡을 구분한다")]
    public void TrackTime()
    {
        Assert.AreEqual((18, 120), Sound.PlaybackTime(2, 122, 8, 8, 1.5));
        Assert.AreEqual((6, 120), Sound.PlaybackTime(2, 122, 8, 3000, 0));
        Assert.AreEqual((0, 120), Sound.PlaybackTime(0, 120, 0, 0, 1));
        Assert.IsNull(Sound.PlaybackTime(0, 0, 0, 0, 1).Elapsed);
        Assert.IsNull(Sound.PlaybackTime(0, 120, 119, 12, 1).Elapsed);
        Assert.IsNull(Sound.PlaybackTime(3, 120, 1, 0, 0).Elapsed);
        Assert.IsNull(Sound.PlaybackTime(0, 120, 11, -10, 1).Duration);
        Assert.IsNull(Sound.PlaybackTime(0, 120, 11, 1, double.NaN).Elapsed);
    }

    [TestMethod(DisplayName = "실행 중인 앱의 아이콘은 다른 앱의 셸 응답을 기다리지 않는다")]
    public void DockIconsFirst()
    {
        using var busy = new ManualResetEventSlim();
        using var release = new ManualResetEventSlim();
        using var apps = new Programs("시험", () => { })
        {
            Listing = () => [("Alpha", "alpha", @"C:\Tools\Alpha.exe", ""), ("Zoom", "zoom", @"C:\Zoom\Zoom.exe", "")],
            Shown = _ => [new Pc.Process(42, @"C:\Zoom\Zoom.exe", null, false)],
            ReadIcon = (_, path) => { if (path.EndsWith("Alpha.exe", StringComparison.OrdinalIgnoreCase)) { busy.Set(); release.Wait(Ample); } return [1]; },
        };
        apps.Look(catalog: true);
        try
        {
            Assert.IsTrue(busy.Wait(Ample));
            var list = apps.List();
            Assert.IsTrue(list.Single(a => a.Running).Icon);
            Assert.IsFalse(list.Single(a => !a.Running).Icon);
        }
        finally { release.Set(); }
        Assert.IsTrue(SpinWait.SpinUntil(() => apps.List().Count(x => x.Icon) == 2, Ample));
    }

    [TestMethod(DisplayName = "Store의 실행 도우미와 부속 앱을 구별하며 기존에 보관한 Spotify의 권한을 따른다")]
    public void StoreLauncher()
    {
        var id = Packs.Of("spotify")!.Match.Store!.Single();
        var widget = id[..id.IndexOf('!')] + "!Widget";
        Assert.IsNull(Packs.OfStore(widget));
        string salt = "시험";
        var saved = "windows:" + Proof.Encode(SHA256.HashData(Encoding.UTF8.GetBytes(salt + "\napp:" + id.ToLowerInvariant())))[..12];
        foreach (var previous in new[] { false, true })
        {
            using var apps = new Programs(salt, () => { })
            {
                Listing = () => [("Spotify", id, @"C:\Store\SpotifyMigrator.exe", ""), ("Widget", widget, @"C:\Store\SpotifyWidget.exe", "")],
                Shown = _ => [], ReadIcon = (_, _) => [1],
            };
            if (previous) apps.Remember([saved]);
            apps.Look(catalog: true);
            Assert.IsTrue(SpinWait.SpinUntil(() => apps.List().Count(x => x.Icon) == 2, Ample));
            var matched = apps.List().Single(x => x.Pack == "spotify");
            Assert.AreEqual(previous ? saved : "windows:spotify", matched.Ref);
            var player = apps.Of(new Pc.Process(42, @"C:\Store\Spotify.exe", id, false));
            Assert.AreEqual(matched.Ref, player.Ref);
            Assert.IsNull(apps.List().Single(x => x.Name == "Widget").Pack);
            var pc = new RunnerTests.Bare { Programs = apps.List() };
            var host = new Host(pc, "spki", new HostSaved(), _ => { });
            host.AppsChanged();
            Assert.IsTrue(host.SpotifyEnabled);
            host.SetApp(matched.Ref, "excluded");
            Assert.IsFalse(host.SpotifyEnabled);
            host.SetApp(matched.Ref, "active");
            Assert.IsTrue(host.SpotifyEnabled);
        }
    }

    [TestMethod(DisplayName = "독을 누르기 직전에 마지막 창이 닫혀도 앱을 다시 실행하지 않는다")]
    public void DockNeverLaunches()
    {
        // 목록을 보낸 시점에는 실행 중이다. 실제 창을 확인할 때에는 이 시험용 앱이 없다.
        string path = Path.Combine(Path.GetTempPath(), $"Tapnaru-test-{Guid.NewGuid():N}.exe");
        int launches = 0;
        using var apps = new Programs("시험", () => { })
        {
            Listing = () => [("창 전환", "tapnaru-test", path, "")],
            Shown = _ => [new Pc.Process(42, path, null, false)],
            ReadIcon = (_, _) => [1],
            Launch = _ => { Interlocked.Increment(ref launches); return false; },
        };
        apps.Look(catalog: true);
        Assert.IsTrue(SpinWait.SpinUntil(() => apps.List().Any(a => a.Running), Ample));
        var app = apps.List().Single(a => a.Running);
        using var completed = new ManualResetEventSlim();
        Done? result = null;
        apps.Focus(app.Ref, reply => { result = reply; completed.Set(); });
        Assert.IsTrue(completed.Wait(Ample));
        Assert.AreEqual(0, Volatile.Read(ref launches));
        Assert.AreEqual(new Done("cancelled", "app_closed"), result);
    }

    [TestMethod(DisplayName = "전용 배열이 추가되어도 기존 등록과 차단에 쓰는 앱 이름표를 유지한다")]
    public void MoreProfiles()
    {
        const string photo = @"C:\Art\Adobe\Photoshop.exe", meeting = @"D:\Apps\Zoom\Zoom.exe", clip = @"C:\Art\Adobe\Adobe Premiere Pro.exe";
        const string chat = "Vendor.Discord_0123456789abc!App";
        static string Before(string id) => "windows:" + Proof.Encode(SHA256.HashData(Encoding.UTF8.GetBytes("시험\n" + id)))[..12];
        var old = Before("exe:" + Programs.Plain(photo)); var previous = Before("app:" + chat.ToLowerInvariant());
        IReadOnlyList<Pc.Process> now = [];
        using var apps = new Programs("시험", () => { })
        {
            Listing = () => [("그림", "paint", photo, ""), ("영상", "video", clip, ""), ("회의", "zoom", meeting, ""), ("대화", chat, @"C:\Chat\PsfLauncher64.exe", "")],
            Shown = _ => Volatile.Read(ref now), ReadIcon = (_, _) => [1],
        };
        apps.Remember([old, previous]); apps.Look(catalog: true);
        Assert.IsTrue(SpinWait.SpinUntil(() => apps.List().Count(x => x.Icon) == 4, Ample));
        var drawn = apps.Of(new Pc.Process(40, photo, null, false));
        Assert.AreEqual((old, "photoshop"), (drawn.Ref, drawn.Pack));
        var video = apps.Of(new Pc.Process(41, clip, null, false));
        Assert.AreEqual(("windows:adobe premiere pro", "premiere"), (video.Ref, video.Pack));
        Assert.IsTrue(apps.List().Any(x => x.Ref == "windows:zoom" && x.Pack == "zoom"));
        Volatile.Write(ref now, [new Pc.Process(42, @"C:\Chat\Discord.exe", chat, false)]); apps.Look(catalog: false);
        Assert.IsTrue(SpinWait.SpinUntil(() => apps.List().Any(x => x.Ref == previous && x.Running && x.Pack == "discord"), Ample));
        Assert.HasCount(4, apps.List());
    }

    [TestMethod(DisplayName = "시작 메뉴와 도는 프로그램으로 앱 목록을 만든다. 스토어에서 받은 앱도 제 전용 배열을 쓴다")]
    public void Lists()
    {
        var own = Fresh(); File.WriteAllText(Path.Combine(own, "blender-launcher.exe"), ""); File.WriteAllText(Path.Combine(own, "blender.exe"), "");
        const string Drawing = "Vendor.Affinity_0123456789abc!Vendor.Affinity", Solid = "Vendor.Blender_0123456789abc!BLENDER", Line = "Vendor.Line_0123456789abc!LINE", Terminal = "Vendor.Terminal_0123456789abc!App", Chat = "Vendor.Chat_0123456789abc!App", Twin = "Vendor.Chat_0123456789abc!Twin", Paint = "Vendor.Krita_0123456789abc!Krita", Shell = "Vendor.Shell_0123456789abc!App";
        var store = Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles) + @"\WindowsApps\"; var program = Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles) + @"\";
        var inside = new Dictionary<string, string> { [Drawing] = store + @"Vendor.Affinity_3\App\Affinity.exe", [Terminal] = store + @"Vendor.Terminal_1\WindowsTerminal.exe", [Chat] = store + @"Vendor.Chat_1\app\Chat.exe", [Twin] = store + @"Vendor.Chat_1\app\Chat.exe", [Paint] = store + @"Vendor.Krita_1\PsfLauncher64.exe", [Solid] = Path.Combine(own, "blender-launcher.exe") };
        IReadOnlyList<Pc.Process> open = []; var opened = new List<string>(); var changes = 0;
        using var programs = new Programs("시험", () => Interlocked.Increment(ref changes))
        {
            Listing = () => [("그림", Drawing, "", ""), ("터미널", Terminal, "", ""), ("대화", Chat, "", ""), ("쌍둥이", Twin, "", ""), ("크리타", Paint, "", ""), ("껍데기", Shell, "", ""), ("입체", Solid, "", ""), ("LINE", Line, @"D:\앱\Line\LineLauncher.exe", ""), ("Google Chrome", "Chrome", program + @"Google\Chrome\Application\chrome.exe", ""), ("Chrome 앱", "Chrome._crx_a", program + @"Google\Chrome\Application\chrome.exe", "--app-id=a"), ("Chrome 제거", "x", program + @"Google\Chrome\unins000.exe", "")],
            Within = id => inside.GetValueOrDefault(id, ""), Shown = _ => Volatile.Read(ref open), Launch = what => { lock (opened) opened.Add(what); return false; },
        };
        IReadOnlyList<Seen> Look(bool catalog, params Pc.Process[] now)
        {
            Volatile.Write(ref open, now); programs.Look(catalog); using var done = new ManualResetEventSlim(); var t = Environment.TickCount64;
            for (; Environment.TickCount64 - t < 5000; Thread.Sleep(5)) if (programs.List() is { Count: > 0 } all && all.Count(a => a.Running) == now.Select(programs.Of).DistinctBy(a => a.Ref).Count()) { Thread.Sleep(60); return programs.List(); }
            Assert.Fail("목록이 바뀌지 않는다"); return [];
        }
        Seen One(IReadOnlyList<Seen> all, string name) => all.Single(a => a.Name == name); static Pc.Process Run(uint id, string path, string? package = null) => new(id, path, package, false);

        // 켜기 전에도 전용 배열이 있는 앱으로 보인다. 같은 파일을 쓰는 두 앱은 따로다.
        var first = Look(true); CollectionAssert.AreEquivalent(new[] { "그림", "터미널", "대화", "쌍둥이", "크리타", "껍데기", "입체", "LINE", "Google Chrome" }, first.Select(a => a.Name).ToArray());
        Assert.AreEqual(("windows:affinity", "affinity"), (One(first, "그림").Ref, One(first, "그림").Pack)); Assert.AreEqual(("windows:windowsterminal", "terminal"), (One(first, "터미널").Ref, One(first, "터미널").Pack)); Assert.AreEqual(("windows:chrome", "chrome"), (One(first, "Google Chrome").Ref, One(first, "Google Chrome").Pack));
        Assert.AreEqual(("windows:blender", "blender"), (One(first, "입체").Ref, One(first, "입체").Pack), "켜 주는 파일 옆에 있는 진짜 파일"); CollectionAssert.AreEqual(new[] { Path.Combine(own, "blender.exe") }, programs.Places("blender").ToArray());
        foreach (var name in new[] { "대화", "쌍둥이", "크리타", "껍데기", "LINE" }) Assert.IsNull(One(first, name).Pack, name); Assert.AreEqual(first.Count, first.Select(a => a.Ref).Distinct().Count());
        // 앞에 있을 때도 같은 앱이다. 한 패키지의 다른 창과, 이름표 없이 도는 같은 파일도 그 앱이다.
        foreach (var p in new[] { Run(11, inside[Drawing], Drawing), Run(12, store + @"Vendor.Affinity_3\App\Settings.exe", "Vendor.Affinity_0123456789abc!Settings"), Run(13, inside[Drawing]) }) Assert.AreEqual(("windows:affinity", "그림", "affinity"), (programs.Of(p).Ref, programs.Of(p).Name, programs.Of(p).Pack), $"{p}");
        Assert.AreEqual(One(first, "쌍둥이").Ref, programs.Of(Run(14, inside[Twin], Twin)).Ref); Assert.AreEqual(One(first, "LINE").Ref, programs.Of(Run(15, @"D:\앱\Line\current\LINE.exe")).Ref, "시작 메뉴가 파일을 알려 준 앱"); CollectionAssert.AreEqual(new[] { inside[Drawing] }, programs.Places("affinity").ToArray());

        // 설명서가 켜 주는 파일만 말하는 앱은 도는 것을 보고 안다. 끈 뒤에도 그대로고, 켜는 방법은 시작 메뉴의 것이다.
        var krita = Run(21, store + @"Vendor.Krita_1\bin\krita.exe", Paint);
        foreach (var all in new[] { Look(false, krita), Look(false) }) { Assert.HasCount(first.Count, all); Assert.AreEqual(("windows:krita", "krita"), (One(all, "크리타").Ref, One(all, "크리타").Pack)); }
        Assert.AreEqual("windows:krita", programs.Of(Run(22, inside[Paint])).Ref, "켜 주는 파일도 그 앱이다"); Assert.IsFalse(One(programs.List(), "크리타").Running); Done? said = null; programs.Open("windows:krita", d => said = d); for (var t = Environment.TickCount64; said is null && Environment.TickCount64 - t < 3000;) Thread.Sleep(5);
        Assert.AreEqual(new Done("failed", "app_refused"), said); lock (opened) CollectionAssert.AreEqual(new[] { @"shell:AppsFolder\" + Paint }, opened);
        // 다른 앱이 속에서 쓰는 크롬은 크롬이 아니다.
        var fake = Look(false, Run(31, store + @"Vendor.Shell_1\chrome.exe", Shell)); Assert.HasCount(first.Count, fake); Assert.IsTrue(One(fake, "껍데기").Running); Assert.IsNull(One(fake, "껍데기").Pack); Assert.IsFalse(One(fake, "Google Chrome").Running);
        // 시작 메뉴에 없는 앱은 켜져 있을 때만 보인다.
        var guest = Look(false, Run(41, @"D:\들고 다니는 것\OBS\bin\64bit\obs64.exe")); Assert.HasCount(first.Count + 1, guest); Assert.AreEqual("obs", guest.Single(a => a.Ref == "windows:obs64").Pack); Assert.HasCount(first.Count, Look(false));
        Directory.Delete(own, true);
    }

    // ── QR ──

    [TestMethod(DisplayName = "등록 QR이 기준 자료와 한 칸도 다르지 않다")]
    public void Codes()
    {
        foreach (var c in Read("qr")["cases"].Objects())
        {
            var (size, cells) = Qr.Encode(c.Text("text")); Assert.AreEqual(c.Int("size"), size);
            if (c["cells"] is JsonArray rows) Assert.AreEqual(string.Concat(rows.Select(r => (string)r!)), cells); else Assert.AreEqual(c.Text("sha256"), Convert.ToHexStringLower(SHA256.HashData(Encoding.ASCII.GetBytes(cells))));
        }
        Assert.ThrowsExactly<ArgumentException>(() => Qr.Encode(new string('a', 700)));
    }

    // ── 스레드 ──

    [TestMethod(DisplayName = "일이 끊임없이 밀려와도 쉬는 일을 거르지 않고, 오류가 나도 다음 일을 한다")]
    public void Loops()
    {
        int idle = 0, done = 0, bad = 0; var most = 0; var since = 0;
        var loop = new Loop("시험", ApartmentState.MTA) { Idle = () => { idle++; most = Math.Max(most, since); since = 0; return uint.MaxValue; }, Failed = _ => bad++ };
        using var end = new ManualResetEventSlim();
        for (var i = 0; i < 1000; i++) { var n = i; loop.Post(() => { done++; since++; if (n % 100 == 7) throw new InvalidOperationException(); }); }
        loop.Post(end.Set); loop.Start(); Assert.IsTrue(end.Wait(5000)); Assert.AreEqual(1000, done); Assert.AreEqual(10, bad); Assert.IsTrue(most <= 64, $"{most}"); Assert.IsTrue(idle >= 15, $"{idle}");
        Assert.IsFalse(loop.Here); var here = false; using var second = new ManualResetEventSlim(); loop.Post(() => { here = loop.Here; loop.Dispose(); second.Set(); }); Assert.IsTrue(second.Wait(5000), "제 스레드에서 끝내도 멈추지 않는다"); Assert.IsTrue(here); loop.Dispose();
        // 따로 정하지 않은 스레드에서 난 오류는 프로그램이 정해 둔 곳에 알리고 다음 일을 한다.
        var told = new List<string>(); Loop.Broke = e => { lock (told) told.Add(e.Message); };
        try { using var plain = new Loop("시험", ApartmentState.STA).Start(); using var third = new ManualResetEventSlim(); plain.Post(() => throw new InvalidOperationException("일부러")); plain.Post(third.Set); Assert.IsTrue(third.Wait(5000)); lock (told) CollectionAssert.Contains(told, "일부러"); }
        finally { Loop.Broke = null; }
    }

    // ── 작업판 ──

    [TestMethod(DisplayName = "작업의 시작과 끝은 곧바로, 진행은 모아서 알린다")]
    public async Task Boards()
    {
        var told = 0; var gate = new Lock(); Board board = null!; var ears = new Ears(work => { lock (gate) work(); }, () => { }, () => told++, () => { }, () => { });
        board = new Board(() => ears); static Job Job(string id, string state, int done) => new(id, "blender", "render", state, done, 100, "frame", 1000, 0);
        lock (gate)
        {
            board.Put(7, Job("a", "running", 0)); Assert.AreEqual(1, told); for (var i = 1; i < 50; i++) board.Put(7, Job("a", "running", i)); Assert.AreEqual(1, told, "진행은 모은다");
        }
        for (var i = 0; i < Vectors.Ample / 20 && told < 2; i++) await Task.Delay(20);
        lock (gate) { Assert.AreEqual(2, told); Assert.AreEqual(49, board.List[0].Done); board.Put(7, Job("a", "done", 100)); Assert.AreEqual(3, told); }
        await Task.Delay(40); lock (gate) { board.Put(8, Job("b", "running", 1), 0); Assert.AreEqual(4, told); Assert.AreEqual("b", board.List[0].Id); }
        // 오래전에 끝난 작업은 그만큼 나이를 먹었고, 보여 둘 시간이 지났으면 올리지 않는다.
        lock (gate) { board.Put(9, Job("c", "done", 100), 60_000); Assert.IsTrue(board.List.Single(j => j.Id == "c").AgeMs is >= 60_000 and < 61_000); Assert.AreEqual("c", board.List[^1].Id); board.Put(9, Job("c", "done", 100), Board.Keep); Assert.IsFalse(board.List.Any(j => j.Id == "c")); }
        // 줄이 끊긴 앱: 사라졌으면 실패, 살아 있으면 지운다, 다시 이어졌으면 그대로 둔다.
        var me = (uint)Environment.ProcessId; const uint Gone = 0x7FFFFFF0;
        lock (gate) { board.Put(Gone, Job("d", "running", 3)); board.Put(me, Job("e", "running", 3)); board.Lost(Gone, () => false); board.Lost(me, () => false); board.Lost(8, () => true); board.Lost(7, () => false); }
        // 다른 시험과 함께 돌면 뒤늦게 깨어나기도 한다. 곧바로 바뀌지 않는 것과 결국 바뀌는 것만 본다.
        bool Settled() { lock (gate) return board.List.Single(j => j.Id == "d").State == "failed" && board.List.All(j => j.Id != "e"); }
        await Task.Delay(1000); Assert.IsFalse(Settled()); for (var i = 0; i < 100 && !Settled(); i++) await Task.Delay(100);
        lock (gate) { Assert.AreEqual("failed", board.List.Single(j => j.Id == "d").State); Assert.IsFalse(board.List.Any(j => j.Id == "e")); Assert.AreEqual("running", board.List.Single(j => j.Id == "b").State); Assert.AreEqual("done", board.List.Single(j => j.Id == "a").State); }
    }
}
