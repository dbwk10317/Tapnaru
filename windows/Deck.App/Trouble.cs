namespace Deck.Pc;

/// <summary>프로그램이 스스로 넘어진 까닭. 이 컴퓨터에만 남고 아무 데도 보내지 않는다.</summary>
internal static class Trouble
{
    private const long Most = 128 * 1024;
    private static readonly Lock Gate = new();
    public static void Note(string folder, Exception e)
    {
        try
        {
            lock (Gate)
            {
                Directory.CreateDirectory(folder); var path = Path.Combine(folder, "errors.txt");
                if (File.Exists(path) && new FileInfo(path).Length > Most) File.Move(path, path + ".old", true);
                File.AppendAllText(path, $"{DateTime.Now:yyyy-MM-dd HH:mm:ss} {App.Version}\r\n{e}\r\n\r\n");
            }
        }
        catch (Exception x) when (x is IOException or UnauthorizedAccessException) { }
    }
}
