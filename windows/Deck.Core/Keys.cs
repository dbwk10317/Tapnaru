using System.Text.Json;

namespace Deck;

public sealed class Os
{
    public static readonly Os Windows = new("windows", ["Ctrl", "Alt", "Shift"]);
    public static readonly Os Macos = new("macos", ["Ctrl", "Opt", "Shift", "Cmd"]);

    public string Id { get; }
    public string[] Modifiers { get; }
    private Os(string id, string[] modifiers) { Id = id; Modifiers = modifiers; }
    public static Os Of(string id) => id == Macos.Id ? Macos : Windows;
}

/// <summary>단축키 하나. 표기 규칙은 contract/pack.ts와 같고 contract/vectors/chords.json으로 확인한다.</summary>
public sealed class Chord
{
    public string[] Mods { get; }
    public string Key { get; }
    public Os Os { get; }
    private Chord(string[] mods, string key, Os os) { Mods = mods; Key = key; Os = os; }

    private static readonly string[] Moving = ["Enter", "Backspace", "Delete", "Up", "Down", "Left", "Right", "Home", "End", "PageUp", "PageDown"];
    /// <summary>Ctrl과 함께 눌렀을 때 맥의 글자 칸이 스스로 쓰는 키. 줄 편집과 탭, 줄바꿈이다.</summary>
    private static readonly HashSet<string> Editing = [.. "ABDEFHIJKLMNOPTUVWY".Select(c => c.ToString()), .. Moving];
    /// <summary>Opt까지 누르면 낱말을 건너는 B와 F만 남는다.</summary>
    private static readonly HashSet<string> Words = ["B", "F", .. Moving];
    /// <summary>글자를 입력하는 칸에서 문서를 바꾸거나 커서를 옮길 수 있다.</summary>
    public bool Typing
    {
        get
        {
            var command = Os == Os.Windows ? Mods.Contains("Ctrl") || Mods.Contains("Alt") || Key == "Insert" && Mods.Contains("Shift") : Mods.Contains("Cmd") || Mods.Contains("Ctrl") && !(Mods.Contains("Opt") ? Words : Editing).Contains(Key);
            return !command && Key != "Esc" && !(Key.Length > 1 && Key[0] == 'F' && Key.AsSpan(1).IndexOfAnyExceptInRange('0', '9') < 0);
        }
    }
    /// <summary>한글 입력 상태에서 입력기가 가로챈다.</summary>
    public bool Composing => Typing && Key.Length == 1 && Key[0] is >= 'A' and <= 'Z';
    /// <summary>운영체제가 쓰거나 되돌릴 수 없어 보내지 않는 조합</summary>
    public bool Blocked => Keys.Blocked(this);
    public IEnumerable<string> Legend => Mods.Select(m => Keys.Label(m, Os)).Append(Keys.Label(Key, Os));
    public string Text => string.Join('+', Mods.Append(Key));

    public static Chord? Parse(string text, Os os)
    {
        var parts = text.Split('+');
        var last = -1;
        foreach (var m in parts.AsSpan(..^1))
        {
            var at = Array.IndexOf(os.Modifiers, m);
            if (at <= last) return null;
            last = at;
        }
        return Keys.Exists(parts[^1], os) ? new Chord(parts[..^1], parts[^1], os) : null;
    }
}

/// <summary>contract/keys.json</summary>
public static class Keys
{
    /// <summary>Windows가 보내는 키. 스캔 코드는 세트 1</summary>
    public readonly record struct Code(ushort Vk, ushort Scan, bool Extended);
    private sealed record Key(Code Code, bool Mac, string Windows, string Macos);

    private static readonly Dictionary<string, Key> Table = [];
    private static readonly Dictionary<string, Code> Mods = [];
    private static readonly Dictionary<(Os, string), string> ModLabels = [];
    private static readonly HashSet<string> BlockedKeys;
    private static readonly Dictionary<Os, HashSet<string>> BlockedChords = [];

    static Keys()
    {
        using var doc = JsonDocument.Parse(Contract.Bytes("keys.json"));
        var o = doc.RootElement;
        if (o.GetProperty("format").GetInt32() != 1) throw new InvalidOperationException("keys.json");
        foreach (var k in o.GetProperty("keys").EnumerateObject())
        {
            var v = k.Value;
            Table[k.Name] = new Key(Read(v), v[3].ValueKind == JsonValueKind.Number, v[4].GetString()!, v[5].GetString()!);
        }
        foreach (var os in new[] { Os.Windows, Os.Macos })
        {
            foreach (var m in o.GetProperty("modifiers").GetProperty(os.Id).EnumerateObject())
            {
                ModLabels[(os, m.Name)] = m.Value[m.Value.GetArrayLength() - 1].GetString()!;
                if (os == Os.Windows) Mods[m.Name] = Read(m.Value);
            }
            BlockedChords[os] = [.. o.GetProperty("blocked").GetProperty(os.Id).EnumerateArray().Select(x => x.GetString()!)];
        }
        BlockedKeys = [.. o.GetProperty("blocked").GetProperty("keys").EnumerateArray().Select(x => x.GetString()!)];
    }
    private static Code Read(JsonElement v) => new(v[0].GetUInt16(), v[1].GetUInt16(), v[2].GetInt32() == 1);

    public static bool Blocked(Chord c) => BlockedKeys.Contains(c.Key) || BlockedChords[c.Os].Contains(c.Text);
    public static bool Exists(string key, Os os) => Table.TryGetValue(key, out var k) && (os == Os.Windows || k.Mac);
    /// <summary>모르는 이름이면 그대로</summary>
    public static string Label(string key, Os os) => ModLabels.TryGetValue((os, key), out var m) ? m : !Table.TryGetValue(key, out var k) ? key : os == Os.Windows || !k.Mac ? k.Windows : k.Macos;
    public static Code Of(string key) => Mods.TryGetValue(key, out var m) ? m : Table[key].Code;
    /// <summary>실제 키보드에서 온 가상 키와 확장 여부 → 이름. 모르는 키면 null</summary>
    public static string? Name(ushort vk, bool extended) => Names.GetValueOrDefault((vk, extended)) ?? Names.GetValueOrDefault((vk, !extended));
    private static readonly Lazy<Dictionary<(ushort, bool), string>> NameTable = new(() => Table.GroupBy(k => (k.Value.Code.Vk, k.Value.Code.Extended)).ToDictionary(g => g.Key, g => g.First().Key));
    private static Dictionary<(ushort, bool), string> Names => NameTable.Value;
}
