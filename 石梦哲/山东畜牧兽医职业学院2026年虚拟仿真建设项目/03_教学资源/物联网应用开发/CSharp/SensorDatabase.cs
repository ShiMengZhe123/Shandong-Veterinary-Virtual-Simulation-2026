using System.Runtime.InteropServices;
using System.Text.Json;

/// <summary>Windows SQLite CRUD on a new database created for each exercise.</summary>
internal static class SensorDatabase
{
    private const string Library = "winsqlite3.dll";
    private const int Ok = 0;
    private const int Row = 100;
    private const int Done = 101;
    private const int ReadWriteCreate = 0x0002 | 0x0004;

    public static int Run(string directory)
    {
        using var samples = new Samples(directory);
        samples.Insert(1, 23);
        int inserted = samples.Find(1) ?? throw new InvalidDataException("新增的教学样本不存在");
        samples.Update(1, 26);
        int changed = samples.Find(1) ?? throw new InvalidDataException("更新的教学样本不存在");
        samples.Delete(1);
        bool deleted = samples.Find(1) is null;
        if (inserted != 23 || changed != 26 || !deleted)
            throw new InvalidDataException("SQLite 教学增删改查回读与预期值不一致");
        Console.WriteLine(JsonSerializer.Serialize(new { database = samples.FileName, inserted, changed, deleted }));
        return 0;
    }

    internal sealed class Samples : IDisposable
    {
        private IntPtr database;
        public string FileName { get; } = $"course-sensor-{Guid.NewGuid():N}.sqlite";

        public Samples(string directory)
        {
            if (!Directory.Exists(directory))
                throw new DirectoryNotFoundException("请选择已经存在的课程工作目录。");
            string path = Path.Combine(Path.GetFullPath(directory), FileName);
            try
            {
                Check(Open(path, out database, ReadWriteCreate, IntPtr.Zero), database);
                Execute(database, "CREATE TABLE samples(id INTEGER PRIMARY KEY, temperature INTEGER NOT NULL CHECK(temperature BETWEEN -30 AND 80))");
            }
            catch
            {
                Dispose();
                throw;
            }
        }

        public void Insert(int id, int temperature) => Execute(database, "INSERT INTO samples(id,temperature) VALUES(?,?)", id, temperature);
        public void Update(int id, int temperature) => Execute(database, "UPDATE samples SET temperature=? WHERE id=?", temperature, id);
        public void Delete(int id) => Execute(database, "DELETE FROM samples WHERE id=?", id);
        public int? Find(int id) => ReadTemperature(database, id);

        public IReadOnlyList<Sample> ReadAll()
        {
            var rows = new List<Sample>();
            var statement = Statement(database, "SELECT id,temperature FROM samples ORDER BY id", []);
            try
            {
                int status;
                while ((status = Step(statement)) == Row)
                    rows.Add(new Sample(ColumnInt(statement, 0), ColumnInt(statement, 1)));
                if (status != Done) Check(status, database);
                return rows;
            }
            finally
            {
                FinalizeStatement(statement);
            }
        }

        public void Dispose()
        {
            if (database == IntPtr.Zero) return;
            Close(database);
            database = IntPtr.Zero;
        }
    }

    internal sealed record Sample(int Id, int Celsius);

    private static void Check(int status, IntPtr db)
    {
        if (status == Ok) return;
        var error = db == IntPtr.Zero ? null : Marshal.PtrToStringUTF8(ErrorMessage(db));
        var message = error switch
        {
            string text when text.Contains("UNIQUE constraint failed", StringComparison.OrdinalIgnoreCase) => "样本编号已经存在，请使用其他编号。",
            string text when text.Contains("CHECK constraint failed", StringComparison.OrdinalIgnoreCase) => "样本读数超出课程允许范围。",
            string text when text.Contains("database is locked", StringComparison.OrdinalIgnoreCase) => "课堂数据库正在使用，请稍后重试。",
            string text when text.Contains("readonly", StringComparison.OrdinalIgnoreCase) => "课堂数据库当前为只读状态。",
            _ => $"课堂数据库操作未完成，SQLite 状态码 {status}。"
        };
        throw new InvalidDataException(message);
    }

    private static IntPtr Statement(IntPtr db, string sql, int[] values)
    {
        Check(Prepare(db, sql, -1, out IntPtr statement, IntPtr.Zero), db);
        try
        {
            for (int index = 0; index < values.Length; index++)
                Check(BindInt(statement, index + 1, values[index]), db);
            return statement;
        }
        catch
        {
            FinalizeStatement(statement);
            throw;
        }
    }

    private static void Execute(IntPtr db, string sql, params int[] values)
    {
        var statement = Statement(db, sql, values);
        try
        {
            var status = Step(statement);
            if (status != Done) Check(status, db);
        }
        finally
        {
            FinalizeStatement(statement);
        }
    }

    private static int? ReadTemperature(IntPtr db, int id)
    {
        var statement = Statement(db, "SELECT temperature FROM samples WHERE id=?", [id]);
        try
        {
            var status = Step(statement);
            if (status == Done) return null;
            if (status != Row) Check(status, db);
            return ColumnInt(statement, 0);
        }
        finally
        {
            FinalizeStatement(statement);
        }
    }

    [DllImport(Library, EntryPoint = "sqlite3_open_v2", CallingConvention = CallingConvention.Cdecl)]
    private static extern int Open([MarshalAs(UnmanagedType.LPUTF8Str)] string path, out IntPtr db, int flags, IntPtr vfs);
    [DllImport(Library, EntryPoint = "sqlite3_close", CallingConvention = CallingConvention.Cdecl)]
    private static extern int Close(IntPtr db);
    [DllImport(Library, EntryPoint = "sqlite3_prepare_v2", CallingConvention = CallingConvention.Cdecl)]
    private static extern int Prepare(IntPtr db, [MarshalAs(UnmanagedType.LPUTF8Str)] string sql, int size, out IntPtr statement, IntPtr tail);
    [DllImport(Library, EntryPoint = "sqlite3_bind_int", CallingConvention = CallingConvention.Cdecl)]
    private static extern int BindInt(IntPtr statement, int index, int value);
    [DllImport(Library, EntryPoint = "sqlite3_step", CallingConvention = CallingConvention.Cdecl)]
    private static extern int Step(IntPtr statement);
    [DllImport(Library, EntryPoint = "sqlite3_column_int", CallingConvention = CallingConvention.Cdecl)]
    private static extern int ColumnInt(IntPtr statement, int column);
    [DllImport(Library, EntryPoint = "sqlite3_finalize", CallingConvention = CallingConvention.Cdecl)]
    private static extern int FinalizeStatement(IntPtr statement);
    [DllImport(Library, EntryPoint = "sqlite3_errmsg", CallingConvention = CallingConvention.Cdecl)]
    private static extern IntPtr ErrorMessage(IntPtr db);
}
