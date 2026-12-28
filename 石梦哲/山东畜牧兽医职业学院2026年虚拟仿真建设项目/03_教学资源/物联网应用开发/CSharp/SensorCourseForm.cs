#if IOT_WINFORMS
using System.Drawing;
using System.Globalization;
using System.Text;
using System.Text.Json;
using System.Windows.Forms;

/// <summary>A small desktop exercise for collecting and reviewing simulated sensor readings.</summary>
internal sealed class SensorCourseForm : Form
{
    private readonly SensorDatabase.Samples samples;
    private readonly string outputDirectory;
    private readonly NumericUpDown sampleId = new() { Name = "sample-id", Minimum = 1, Maximum = 9999, Width = 130 };
    private readonly TextBox reading = new() { Name = "reading", Width = 130, MaxLength = 8 };
    private readonly ComboBox bands = new() { Name = "filter", DropDownStyle = ComboBoxStyle.DropDownList, Width = 190 };
    private readonly CheckBox showAudit = new() { Name = "show-audit", Text = "显示过程记录", AutoSize = true, Checked = true };
    private readonly DateTimePicker reportDate = new() { Name = "report-date", Format = DateTimePickerFormat.Short, Width = 130 };
    private readonly DataGridView grid = new()
    {
        Name = "samples", Dock = DockStyle.Fill, AutoSizeColumnsMode = DataGridViewAutoSizeColumnsMode.Fill,
        AllowUserToAddRows = false, AllowUserToDeleteRows = false, AllowUserToResizeRows = false,
        ReadOnly = true, MultiSelect = false, SelectionMode = DataGridViewSelectionMode.FullRowSelect,
        RowHeadersVisible = false, BackgroundColor = Color.White
    };
    private readonly ListBox audit = new() { Name = "audit", Dock = DockStyle.Fill, IntegralHeight = false };
    private readonly ToolStripStatusLabel status = new();
    private readonly ErrorProvider errors = new() { BlinkStyle = ErrorBlinkStyle.NeverBlink };
    private readonly Button add, load, change, remove, export;
    private string? lastExport;

    private SensorCourseForm(string directory)
    {
        outputDirectory = directory;
        samples = new SensorDatabase.Samples(directory);
        errors.ContainerControl = this;
        Text = "C# WinForms · 模拟温度登记实训";
        StartPosition = FormStartPosition.CenterScreen;
        ClientSize = new Size(860, 565);
        MinimumSize = new Size(760, 520);
        Font = new Font("Microsoft YaHei UI", 10F);
        AutoScaleMode = AutoScaleMode.Font;
        BackColor = Color.FromArgb(244, 247, 251);

        var main = new TableLayoutPanel { Dock = DockStyle.Fill, Padding = new Padding(16), ColumnCount = 2, RowCount = 2 };
        main.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 255));
        main.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        main.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        main.RowStyles.Add(new RowStyle(SizeType.Absolute, 108));

        var input = new FlowLayoutPanel
        {
            Dock = DockStyle.Fill, AutoScroll = true, FlowDirection = FlowDirection.TopDown,
            WrapContents = false, Padding = new Padding(6)
        };
        input.Controls.Add(new Label { Text = "采样操作", Font = new Font(Font, FontStyle.Bold), AutoSize = true });
        input.Controls.Add(new Label { Text = "样本编号", AutoSize = true });
        input.Controls.Add(sampleId);
        input.Controls.Add(new Label { Text = "模拟温度（°C）", AutoSize = true });
        input.Controls.Add(reading);
        reading.Text = "23";
        add = ActionButton("add", "新增", Insert);
        load = ActionButton("load", "查找", Find);
        change = ActionButton("change", "修改", UpdateSample);
        remove = ActionButton("remove", "删除", DeleteSample);
        var actions = new FlowLayoutPanel { AutoSize = true };
        actions.Controls.AddRange([add, load, change, remove]);
        input.Controls.Add(actions);
        input.Controls.Add(new Label { Text = "筛选采样", AutoSize = true });
        bands.Items.AddRange(["全部读数", "待复核（30 °C 及以上）"]);
        bands.SelectedIndex = 0;
        bands.SelectedIndexChanged += (_, _) => RefreshRows();
        input.Controls.Add(bands);
        input.Controls.Add(new Label { Text = "报告日期", AutoSize = true });
        input.Controls.Add(reportDate);
        export = ActionButton("export", "导出当前读数", Export);
        input.Controls.Add(export);
        showAudit.CheckedChanged += (_, _) => audit.Visible = showAudit.Checked;
        input.Controls.Add(showAudit);
        main.Controls.Add(input, 0, 0);
        main.SetRowSpan(input, 2);

        grid.Columns.Add("id", "样本编号");
        grid.Columns.Add("temperature", "模拟温度（°C）");
        grid.Columns.Add("result", "复核状态");
        grid.CellDoubleClick += (_, args) => FillFromRow(args.RowIndex);
        main.Controls.Add(grid, 1, 0);
        main.Controls.Add(audit, 1, 1);
        var footer = new StatusStrip();
        footer.Items.Add(status);
        Controls.Add(main);
        Controls.Add(footer);
        Notice("已打开独立课堂库 " + samples.FileName);
    }

    private Button ActionButton(string name, string label, Action action)
    {
        var button = new Button { Name = name, Text = label, AutoSize = true };
        button.Click += (_, _) =>
        {
            try
            {
                action();
            }
            catch (InvalidDataException error)
            {
                Notice("操作未完成 · " + error.Message);
            }
            catch (IOException error)
            {
                Notice("无法读写课堂文件 · " + error.Message);
            }
            catch (UnauthorizedAccessException error)
            {
                Notice("无法访问课堂工作目录 · " + error.Message);
            }
        };
        return button;
    }

    private IReadOnlyList<SensorDatabase.Sample> VisibleSamples()
    {
        var all = samples.ReadAll();
        return bands.SelectedIndex == 1 ? all.Where(item => item.Celsius >= 30).ToArray() : all;
    }

    private void RefreshRows()
    {
        grid.Rows.Clear();
        foreach (var item in VisibleSamples())
            grid.Rows.Add(item.Id, item.Celsius, item.Celsius >= 30 ? "待复核" : "课堂范围");
    }

    private void FillFromRow(int index)
    {
        if (index < 0) return;
        var cells = grid.Rows[index].Cells;
        sampleId.Value = (int)cells[0].Value;
        reading.Text = ((int)cells[1].Value).ToString(CultureInfo.InvariantCulture);
        errors.SetError(reading, "");
    }

    private void Notice(string message)
    {
        status.Text = message;
        if (audit.Items.Count == 200)
            audit.Items.RemoveAt(0);
        audit.Items.Add(message);
        audit.TopIndex = audit.Items.Count - 1;
    }

    private bool ParseReading(out int value)
    {
        bool valid = int.TryParse(reading.Text, NumberStyles.Integer, CultureInfo.InvariantCulture, out value)
            && value is >= -30 and <= 80;
        errors.SetError(reading, valid ? "" : "请输入 -30 至 80 的整数");
        if (!valid) Notice("读数不合法，数据库未改变");
        return valid;
    }

    private void Insert()
    {
        if (!ParseReading(out int value)) return;
        int id = (int)sampleId.Value;
        samples.Insert(id, value);
        RefreshRows();
        Notice($"新增样本 {id} · {value} °C");
    }

    private void Find()
    {
        int id = (int)sampleId.Value;
        if (samples.Find(id) is not int value)
        {
            Notice($"未找到样本 {id}");
            return;
        }
        reading.Text = value.ToString(CultureInfo.InvariantCulture);
        errors.SetError(reading, "");
        Notice($"找到样本 {id} · {value} °C");
    }

    private void UpdateSample()
    {
        if (!ParseReading(out int value)) return;
        int id = (int)sampleId.Value;
        if (samples.Find(id) is null)
        {
            Notice($"未找到样本 {id}");
            return;
        }
        samples.Update(id, value);
        RefreshRows();
        Notice($"更新样本 {id} · {value} °C");
    }

    private void DeleteSample()
    {
        int id = (int)sampleId.Value;
        if (samples.Find(id) is null)
        {
            Notice($"未找到样本 {id}");
            return;
        }
        samples.Delete(id);
        RefreshRows();
        Notice($"删除样本 {id}");
    }

    private void Export()
    {
        var date = reportDate.Value.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture);
        var name = $"course-readings-{date}-{Guid.NewGuid():N}.csv";
        using (var file = new StreamWriter(new FileStream(Path.Combine(outputDirectory, name), FileMode.CreateNew), new UTF8Encoding(true)))
        {
            file.WriteLine("date,id,celsius");
            foreach (var row in VisibleSamples())
                file.WriteLine(FormattableString.Invariant($"{date},{row.Id},{row.Celsius}"));
        }
        lastExport = name;
        Notice($"导出当前筛选结果 · {name}");
    }

    private async Task VerifyControls(string evidenceDirectory)
    {
        var result = new Dictionary<string, object?>();
        void Require(bool expected, string test)
        {
            if (!expected) throw new InvalidOperationException("控件复核失败 · " + test);
            result.Add(test, true);
        }

        await Task.Delay(200);
        reading.Text = "错误值";
        add.PerformClick();
        Require(grid.Rows.Count == 0 && errors.GetError(reading).Length > 0, "invalidInput");
        reading.Text = "23";
        add.PerformClick();
        Require(grid.Rows.Count == 1 && (int)grid.Rows[0].Cells[1].Value == 23, "insertGrid");
        add.PerformClick();
        Require(grid.Rows.Count == 1 && status.Text?.Contains("操作未完成") == true, "duplicateId");
        reading.Text = "11";
        load.PerformClick();
        Require(reading.Text == "23", "lookup");
        reading.Text = "33";
        change.PerformClick();
        Require(ReadDatabaseValue(1) == 33 && (int)grid.Rows[0].Cells[1].Value == 33, "updateGrid");
        sampleId.Value = 2;
        reading.Text = "25";
        add.PerformClick();
        Require(grid.Rows.Count == 2, "secondSample");
        bands.SelectedIndex = 1;
        Require(grid.Rows.Count == 1 && (int)grid.Rows[0].Cells[0].Value == 1, "filteredGrid");
        FillFromRow(0);
        Require(sampleId.Value == 1 && reading.Text == "33", "restoreGridSelection");
        showAudit.Checked = false;
        Require(!audit.Visible, "hideAudit");
        showAudit.Checked = true;
        Require(audit.Visible, "showAudit");
        reportDate.Value = new DateTime(2026, 12, 14);
        export.PerformClick();
        var lines = File.ReadAllLines(Path.Combine(outputDirectory, lastExport!));
        Require(lines.SequenceEqual(new[] { "date,id,celsius", "2026-12-14,1,33" }), "filteredReport");
        using (var image = new Bitmap(Width, Height))
        {
            DrawToBitmap(image, new Rectangle(0, 0, Width, Height));
            image.Save(Path.Combine(evidenceDirectory, "release-iot-winforms.png"));
        }
        sampleId.Value = 1;
        remove.PerformClick();
        Require(grid.Rows.Count == 0 && ReadDatabaseValue(1) is null, "deleteGrid");
        load.PerformClick();
        Require(status.Text?.Contains("未找到") == true && ReadDatabaseValue(2) == 25, "missingLookup");
        result.Add("runtime", Environment.Version.ToString());
        result.Add("formTitle", Text);
        result.Add("exportRows", lines);
        result.Add("lastStatus", status.Text);
        File.WriteAllText(Path.Combine(evidenceDirectory, "release-iot-winforms.json"),
            JsonSerializer.Serialize(result, new JsonSerializerOptions { WriteIndented = true }));
    }

    private int? ReadDatabaseValue(int id) => samples.Find(id);

    public static int Run(string directory, string? evidenceDirectory)
    {
        Exception? failure = null;
        var thread = new Thread(() =>
        {
            try
            {
                Application.SetHighDpiMode(HighDpiMode.SystemAware);
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                using var form = new SensorCourseForm(directory);
                if (evidenceDirectory is not null)
                {
                    form.ShowInTaskbar = false;
                    form.Shown += async (_, _) =>
                    {
                        try
                        {
                            await form.VerifyControls(evidenceDirectory);
                        }
                        catch (Exception error)
                        {
                            failure = error;
                        }
                        finally
                        {
                            form.Close();
                        }
                    };
                }
                Application.Run(form);
            }
            catch (Exception error)
            {
                failure = error;
            }
        });
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
        thread.Join();
        if (failure is null) return 0;
        Console.Error.WriteLine(failure);
        return 1;
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing)
        {
            errors.Dispose();
            samples.Dispose();
        }
        base.Dispose(disposing);
    }
}
#endif
