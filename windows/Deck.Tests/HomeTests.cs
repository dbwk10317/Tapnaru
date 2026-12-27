using System.Diagnostics;
using Deck.Pc;
using Microsoft.Win32;

namespace Deck.Tests;

/// <summary>설치, 업데이트, 제거. 임시 폴더와 임시 레지스트리 자리만 쓴다.</summary>
[TestClass]
public sealed class HomeTests
{
    private sealed class Room : IDisposable
    {
        public readonly string Folder = Directory.CreateTempSubdirectory("deck & 집%i ").FullName, Root = @"Software\deck-lab-" + Guid.NewGuid().ToString("N");
        public readonly Home Home; public string Programs => Path.Combine(Folder, "Programs", Pc.App.Id); public string Menu => Path.Combine(Folder, "메뉴"); public string Link => Path.Combine(Menu, Pc.App.Name + ".lnk");
        public Room() { Home = new Home(Programs, Menu, Root); using var _ = Registry.CurrentUser.CreateSubKey(Root + @"\Explorer\StartupApproved\Run"); }
        public string Make(string name, int size) { var path = Path.Combine(Folder, name); var bytes = new byte[size]; new Random(size).NextBytes(bytes); File.WriteAllBytes(path, bytes); File.WriteAllText(path + ":Zone.Identifier", "[ZoneTransfer]\r\nZoneId=3\r\n"); return path; }
        public object? Value(string key, string name) { using var k = Registry.CurrentUser.OpenSubKey(Root + @"\" + key); return k?.GetValue(name); }
        public void Dispose() { Registry.CurrentUser.DeleteSubKeyTree(Root, false); Directory.Delete(Folder, true); }
    }
    private static bool Until(int ms, Func<bool> ok) { var t = Stopwatch.StartNew(); while (!ok()) { if (t.ElapsedMilliseconds > ms) return false; Thread.Sleep(20); } return true; }

    [TestMethod(DisplayName = "처음 설치하면 파일, 바로 가기, 앱 목록, 자동 시작이 생긴다")]
    public void Installs()
    {
        using var room = new Room(); var h = room.Home; var file = room.Make("내려받은 것.exe", 300_000); Assert.IsNull(h.Version);
        h.Install(file); Assert.AreEqual(Pc.App.Version, h.Version); CollectionAssert.AreEqual(File.ReadAllBytes(file), File.ReadAllBytes(h.Exe)); Assert.IsFalse(File.Exists(h.Exe + ":Zone.Identifier"), "인터넷에서 받았다는 표시는 옮기지 않는다"); Assert.IsTrue(File.Exists(file), "받은 파일은 그대로 둔다");
        Assert.AreEqual((h.Exe, Pc.App.Id), Home.Read(room.Link)); Assert.IsTrue(h.Startup.On); Assert.AreEqual($"\"{h.Exe}\" --background", room.Value("Run", Pc.App.Id));
        var Entry = @"Uninstall\" + Pc.App.Id; Assert.AreEqual(Pc.App.Name, room.Value(Entry, "DisplayName")); Assert.AreEqual($"\"{h.Exe}\" --uninstall", room.Value(Entry, "UninstallString")); Assert.AreEqual(292, room.Value(Entry, "EstimatedSize")); Assert.AreEqual(1, room.Value(Entry, "NoModify"));
        Assert.HasCount(1, Directory.GetFiles(room.Programs)); Assert.IsTrue(h.Same(file)); Assert.IsFalse(h.Same(room.Make("다른 것.exe", 300_001))); Assert.IsFalse(h.Here);
        using (var edited = File.OpenWrite(file)) edited.Write("DECK"u8);
        Assert.IsFalse(h.Same(file), "같은 버전과 크기로 다시 만든 파일도 내용이 다르면 교체한다");
    }

    [TestMethod(DisplayName = "켜져 있어도 업데이트하고, 꺼 둔 자동 시작은 다시 켜지 않는다")]
    public void Updates()
    {
        using var room = new Room(); var h = room.Home; var ping = Path.Combine(Environment.SystemDirectory, "ping.exe"); h.Install(ping); h.Startup.On = false; Assert.IsFalse(h.Startup.On);
        // 제품의 이름이 바뀌었던 것처럼 옛 바로 가기를 남긴다.
        var old = Path.Combine(room.Menu, "옛 이름.lnk"); File.Move(room.Link, old); using (var k = Registry.CurrentUser.OpenSubKey(room.Root + @"\Uninstall\" + Pc.App.Id, true)!) k.SetValue("Shortcut", old);
        using var running = System.Diagnostics.Process.Start(new ProcessStartInfo(h.Exe, "-n 60 127.0.0.1") { CreateNoWindow = true, UseShellExecute = false })!;
        try
        {
            var next = room.Make("새것.exe", 120_000); h.Install(next); CollectionAssert.AreEqual(File.ReadAllBytes(next), File.ReadAllBytes(h.Exe)); Assert.IsFalse(running.HasExited); Assert.IsFalse(h.Startup.On, "사용자가 꺼 둔 것이다");
            Assert.IsFalse(File.Exists(old)); Assert.IsTrue(File.Exists(room.Link)); Assert.HasCount(2, Directory.GetFiles(room.Programs), "돌고 있는 옛 파일은 아직 남는다");
        }
        finally { running.Kill(); running.WaitForExit(); }
        Assert.IsTrue(Until(3000, () => { h.Sweep(); return Directory.GetFiles(room.Programs).Length == 1; }), "다음에 켤 때 치운다");
        // 바꾸다가 막히면 쓰던 것을 그대로 둔다.
        var before = File.ReadAllBytes(h.Exe); using (File.Open(h.Exe, FileMode.Open, FileAccess.Read, FileShare.Read)) Assert.Throws<IOException>(() => h.Install(ping));
        CollectionAssert.AreEqual(before, File.ReadAllBytes(h.Exe)); Assert.AreEqual(Pc.App.Version, h.Version); h.Install(ping); CollectionAssert.AreEqual(File.ReadAllBytes(ping), File.ReadAllBytes(h.Exe));
    }

    [TestMethod(DisplayName = "제거하면 만든 것만 지운다")]
    public void Uninstalls()
    {
        using var room = new Room(); var h = room.Home; h.Install(Path.Combine(Environment.SystemDirectory, "ping.exe"));
        // 자기를 지우는 때처럼 파일이 아직 돌고 있다가 끝난다.
        using (var running = System.Diagnostics.Process.Start(new ProcessStartInfo(h.Exe, "-n 3 127.0.0.1") { CreateNoWindow = true, UseShellExecute = false })!)
        {
            // 등록부터 지우고 묻는 창을 띄운다. 파일은 그 창을 닫고 나서 지운다.
            h.Unlist(); Assert.IsNull(room.Value(@"Uninstall\" + Pc.App.Id, "DisplayName")); Assert.IsNull(room.Value("Run", Pc.App.Id)); Assert.IsFalse(File.Exists(room.Link)); Assert.IsFalse(running.HasExited); Assert.IsTrue(File.Exists(h.Exe)); h.Erase();
            Assert.IsTrue(Until(12000, () => !Directory.Exists(room.Programs)), "끝난 뒤 폴더까지 지운다"); Assert.IsNull(h.Version);
        }
        // 사용자가 둔 파일은 남긴다. 다시 설치할 수도 있다.
        h.Install(room.Make("a.exe", 5000)); Assert.IsTrue(h.Startup.On); var mine = Path.Combine(room.Programs, "내 메모.txt");
        string[] keep = [mine, h.Exe + ".config", h.Exe + ".backup", h.Exe + " 복사본"];
        foreach (var file in keep) File.WriteAllText(file, "x");
        h.Install(room.Make("b.exe", 5100)); h.Unlist(); h.Erase();
        Assert.IsTrue(Until(8000, () => !File.Exists(h.Exe))); Thread.Sleep(300);
        foreach (var file in keep) { Assert.AreEqual("x", File.ReadAllText(file)); File.Delete(file); }
        // 설치되지 않은 곳에서 불러도 넘어지지 않는다.
        Directory.Delete(room.Programs); h.Unlist(); h.Erase();
    }

    [TestMethod(DisplayName = "이름이 같은 다른 프로그램의 바로 가기는 그대로 둔다")]
    public void Shares()
    {
        using var room = new Room(); var h = room.Home; var ping = Path.Combine(Environment.SystemDirectory, "ping.exe"); var second = Path.Combine(room.Menu, Pc.App.Name + " 2.lnk"); Directory.CreateDirectory(room.Menu);
        dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell")!)!; var other = shell.CreateShortcut(room.Link); other.TargetPath = ping; other.Save(); var theirs = File.ReadAllBytes(room.Link);
        h.Install(room.Make("a.exe", 5000)); CollectionAssert.AreEqual(theirs, File.ReadAllBytes(room.Link)); Assert.AreEqual((h.Exe, Pc.App.Id), Home.Read(second));
        h.Install(room.Make("b.exe", 6000)); CollectionAssert.AreEqual(theirs, File.ReadAllBytes(room.Link)); Assert.HasCount(2, Directory.GetFiles(room.Menu), "다시 설치해도 하나다"); Assert.IsTrue(File.Exists(second), "같은 이름을 이어서 쓴다");
        File.Delete(room.Link); h.Install(room.Make("c.exe", 7000)); Assert.AreEqual((h.Exe, Pc.App.Id), Home.Read(room.Link)); Assert.IsFalse(File.Exists(second), "제 이름으로 돌아온다");
        // 그 뒤에 다른 프로그램이 같은 이름으로 덮어썼다. 읽을 수 없는 것도 남의 것이다.
        File.WriteAllBytes(room.Link, theirs); h.Unlist(); Assert.IsTrue(File.Exists(room.Link)); File.WriteAllText(room.Link, "바로 가기가 아니다"); h.Install(room.Make("d.exe", 8000)); Assert.AreEqual("바로 가기가 아니다", File.ReadAllText(room.Link)); Assert.IsTrue(File.Exists(second));
    }

    [TestMethod(DisplayName = "설치된 판에 맞는 말로 묻는다")]
    public void Asks()
    {
        foreach (var (was, now, want) in new[] { (null, "1.0.0", "install"), ("1.0.0", "1.0.1", "update"), ("1.9.0", "1.10.0", "update"), ("1.0.0", "1.0.0", "again"), ("1.10.0", "1.9.0", "older"), ("2.0.0", "1.99.9", "older"), ("이상한 값", "1.0.0", "update") })
        {
            var (title, what, go, doing) = Home.Words(was, now); Assert.AreEqual((want + "Title", want + "What", want + "Do"), (title, what, go), $"{was} → {now}"); Assert.AreEqual(want == "update" ? "updating" : "installing", doing);
            foreach (var id in new[] { title, what, go, doing }) { var t = Pc.App.Say(id); Assert.IsTrue(t.Ko.Length > 0 && t.En.Length > 0, id); }
        }
    }

    [TestMethod(DisplayName = "설정을 남기겠다고 하면 임시 자료만 지운다")]
    public void Forgets()
    {
        var data = Directory.CreateTempSubdirectory("deck-").FullName; var key = "deck-lab-" + Guid.NewGuid().ToString("N"); Directory.CreateDirectory(Path.Combine(data, "view", "a")); File.WriteAllText(Path.Combine(data, "view", "a", "b"), "x"); File.WriteAllText(Path.Combine(data, "settings.json"), "{}");
        string first; using (var i = new Identity(key)) first = i.Spki;
        Home.Forget(data, key, false); Assert.IsFalse(Directory.Exists(Path.Combine(data, "view"))); Assert.IsTrue(File.Exists(Path.Combine(data, "settings.json"))); using (var i = new Identity(key)) Assert.AreEqual(first, i.Spki, "신원도 그대로다");
        // 다른 프로그램이 잠깐 붙들고 있어도 기다렸다가 지운다.
        var held = File.Open(Path.Combine(data, "settings.json"), FileMode.Open, FileAccess.Read, FileShare.None); _ = Task.Delay(700).ContinueWith(_ => held.Dispose(), TaskScheduler.Default);
        Home.Forget(data, key, true); Assert.IsFalse(Directory.Exists(data)); using (var i = new Identity(key)) Assert.AreNotEqual(first, i.Spki, "신원까지 지웠다"); Identity.Forget(key); Home.Forget(data, key, true);
    }
}
