
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Text.Json;
using System.Xml.Linq;

static object Action(string operation, object? value = null) => new { op = operation, value };

if (Console.IsInputRedirected) Console.InputEncoding = Encoding.UTF8;
if (Console.IsOutputRedirected) Console.OutputEncoding = Encoding.UTF8;

if (args is ["uhf-power", var setpoint, var threshold])
    return UhfPower(setpoint, threshold);
if (args is ["business"])
    return BusinessCases.Run();

#if IOT_WINFORMS
if (args is ["winforms", _] ||
    args.Length == 3 && args[0] == "winforms-check")
    return SensorCourseForm.Run(args[1], args.Length == 3 ? args[2] : null);
#endif
if (args is ["fundamentals", var workDirectory])
    return await Fundamentals(workDirectory);
if (args is ["database", var databaseDirectory])
    return SensorDatabase.Run(databaseDirectory);

var cases = new Dictionary<string, (string Lab, object[] Steps)>
{
    ["14443-serial"] = ("e02-08", [Action("open"), Action("inventory"), Action("close")]),
    ["14443-quiet"] = ("e02-16", [Action("sleep"), Action("inventory"), Action("wake"), Action("inventory")]),
    ["14443-auth"] = ("e02-10", [Action("authorize", "invalid"), Action("authorize", "demo")]),
    ["14443-data"] = ("e02-11", [Action("authorize", "demo"), Action("write", "Card23"), Action("read")]),
    ["15693-channels"] = ("e03-05", [Action("channel", 2), Action("inventory"), Action("channel", 1), Action("inventory")]),
    ["15693-lock"] = ("e03-10", [Action("open"), Action("write", "LAB"), Action("lock"), Action("write", "TEST"), Action("security"), Action("close")]),
    ["15693-info"] = ("e03-13", [Action("open"), Action("inventory"), Action("system_info"), Action("close")]),
    ["15693-blocks"] = ("e03-16", [Action("open"), Action("lock"), Action("security_range", 4),
        new { op = "security_range", block = 7, value = 2 }, Action("close")]),
    ["15693-all"] = ("e03-07", [Action("open"), Action("inventory"), Action("close")]),
    ["infrared"] = ("e06-05", [Action("connect"), Action("sample")]),
    ["beam"] = ("e06-08", [Action("connect"), Action("sample")]),
    ["vibration"] = ("e06-04", [Action("connect"), Action("sample")]),
    ["scan"] = ("e02-09", [new { op = "open" }, new { op = "inventory" }]),
    ["wallet"] = ("e02-12", [new { op = "issue" }, new { op = "credit", value = 12 }, new { op = "debit", value = 5 }]),
    ["flags"] = ("e02-13", [new { op = "authorize", value = "demo" }, new { op = "flag" }]),
    ["15693-serial"] = ("e03-09", [Action("open"), Action("inventory"), Action("write", "CSharp"), Action("read"), Action("close")]),
    ["15693-afi"] = ("e03-14", [Action("open"), Action("afi", 34), Action("lock_afi"), Action("afi", 35), Action("system_info"), Action("close")]),
    ["15693-dsfid"] = ("e03-15", [Action("open"), Action("dsfid", 4), Action("lock_dsfid"), Action("dsfid", 5), Action("system_info"), Action("close")]),
    ["15693-security"] = ("e03-22", [Action("lock"), Action("security"), Action("security_range", 3)]),
    ["lf-serial"] = ("e01-05", [Action("open"), Action("inventory"), Action("close")]),
    ["uhf-serial"] = ("e04-11", [Action("open"), Action("inventory"), Action("select", "TRAINING-01"), Action("write", "UHF"), Action("read"), Action("close")]),
    ["active-serial"] = ("e05-04", [Action("open"), Action("inventory"), Action("close")]),
    ["active-data"] = ("e05-02", [Action("write", "ACTIVE"), Action("read")]),
    ["gateway"] = ("e06-09", [Action("connect"), Action("ping")]),
    ["relay"] = ("e06-07", [Action("connect"), Action("relay")]),
    ["display"] = ("e06-06", [Action("connect"), Action("display", "26.4")]),
    ["environment"] = ("e06-11", [Action("connect"), Action("read_sensor", "temperature_C"), Action("read_sensor", "humidity_pct"),
        Action("read_sensor", "smoke_demo_ppm"), Action("read_sensor", "co2_ppm")]),
    ["access"] = ("e01-01", [Action("present_card"), Action("grant_card"), Action("present_card"), Action("relock_door")]),
    ["parking"] = ("e04-01", [Action("gate_entry"), Action("gate_entry"), Action("gate_exit"), Action("gate_report")]),
    ["attendance"] = ("e05-01", [Action("register_badge"), Action("record_checkin"), Action("record_checkin"), Action("record_checkout"), Action("attendance_report")]),
};
if (args.Length < 3 || !int.TryParse(args[0], out int port) || port is < 1 or > 65535 ||
    (args[2] is not ("access-lifecycle" or "parking-lifecycle" or "asset-lifecycle" or "warehouse" or "sensor-array") &&
        (args.Length != 3 || !cases.ContainsKey(args[2]))))
{
    Console.Error.WriteLine("用法：IoTLab <本机端口> <用户名> <" + string.Join("|", cases.Keys) + ">");
    Console.Error.WriteLine("       IoTLab <本机端口> <用户名> access-lifecycle [门禁操作命令 ...]");
    Console.Error.WriteLine("       IoTLab <本机端口> <用户名> parking-lifecycle [停车操作命令 ...]");
    Console.Error.WriteLine("       IoTLab <本机端口> <用户名> asset-lifecycle [资产操作命令 ...]");
    Console.Error.WriteLine("       IoTLab <本机端口> <用户名> sensor-array");
    Console.Error.WriteLine("       IoTLab <本机端口> <用户名> warehouse [仓储操作命令 ...]");
    Console.Error.WriteLine("       IoTLab uhf-power <教学功率百分比> <标签响应阈值百分比>");
    Console.Error.WriteLine("       IoTLab business（从标准输入读取应用案例 JSON）");
    Console.Error.WriteLine("       IoTLab fundamentals <已有课程工作目录>");
    Console.Error.WriteLine("       IoTLab database <已有课程工作目录>");
#if IOT_WINFORMS
    Console.Error.WriteLine("       IoTLab winforms <已有课程工作目录>");
#endif
    return 2;
}
var password = Console.ReadLine();
if (string.IsNullOrEmpty(password))
{
    Console.Error.WriteLine("请从标准输入提供门户密码。");
    return 2;
}
using var handler = new HttpClientHandler { UseProxy = false, CookieContainer = new CookieContainer(), AllowAutoRedirect = false };
using var client = new HttpClient(handler) { BaseAddress = new Uri($"http://127.0.0.1:{port}"), Timeout = TimeSpan.FromSeconds(10) };
using var login = await Post("/api/teaching/login", new { username = args[1], password });
login.EnsureSuccessStatusCode();
if (args[2] == "access-lifecycle")
    return await AccessLifecycle(args[3..], Post);
if (args[2] == "parking-lifecycle")
    return await ParkingLifecycle(args[3..], Post);
if (args[2] == "asset-lifecycle")
    return await AssetLifecycle(args[3..], Post);
if (args[2] == "warehouse")
    return await WarehouseCourse(args[3..], Post);
if (args[2] == "sensor-array")
    return await SensorArray(Post);
var exercise = cases[args[2]];
using var reply = await Post("/api/iot/run", new { lab = exercise.Lab, actions = exercise.Steps });
if (!reply.IsSuccessStatusCode) { Console.Error.WriteLine(await reply.Content.ReadAsStringAsync()); return 1; }
var text = await reply.Content.ReadAsStringAsync();
Console.WriteLine(text);
using var result = JsonDocument.Parse(text);
return result.RootElement.GetProperty("complete").GetBoolean() ? 0 : 1;


async Task<HttpResponseMessage> Post(string route, object payload)
{
    using var body = new StringContent(JsonSerializer.Serialize(payload), Encoding.UTF8, "application/json");
    return await client.PostAsync(route, body);
}

// The course uses relative power and an adjustable response threshold. Neither
// is a calibrated dBm reading or a command to a physical reader.
static int UhfPower(string setpoint, string threshold)
{
    if (!int.TryParse(setpoint, out int power) || power is < 0 or > 100
        || !int.TryParse(threshold, out int minimum) || minimum is < 1 or > 100)
    {
        Console.Error.WriteLine("请设置 0 至 100 的教学功率和 1 至 100 的响应阈值，均为整数百分比。");
        return 2;
    }
    string[] tags = power >= minimum ? ["TRAINING-01"] : [];
    Console.WriteLine(JsonSerializer.Serialize(new
    {
        simulated = true, reader = "ISO18000-6C", relativePowerPercent = power, minimumPercent = minimum, tags
    }));
    return 0;
}

static async Task<int> SensorArray(Func<string, object, Task<HttpResponseMessage>> post)
{
    // Feed all Zigbee devices from the same virtual radio port. 
    var sensors = new Dictionary<string, string>
    {
        ["d07-01"] = "PM2.5", ["d07-03"] = "烟雾", ["d07-05"] = "震动",
        ["d07-06"] = "红外热感", ["d07-07"] = "大气压力", ["d07-08"] = "角度",
        ["d07-09"] = "位移", ["d07-10"] = "扭矩", ["d07-11"] = "拉力压力",
        ["d07-12"] = "超声波液位", ["d07-13"] = "转速", ["d07-15"] = "热偶温度",
        ["d07-27"] = "红外对射", ["d07-29"] = "智能插座"
    };
    var nodes = new List<object> { new { id = "gw", device = "d07-34", name = "网关", x = 35, y = 310 } };
    var links = new List<object>();
    foreach (var (device, name) in sensors)
    {
        int index = links.Count;
        nodes.Add(new { id = device, device, name, x = 230 + 190 * (index % 4), y = 45 + 130 * (index / 4) });
        links.Add(new { a = new[] { "gw", "radio" }, b = new[] { device, "radio" } });
    }
    var board = new { id = "sensors", name = "传感器与插座", width = 1100, height = 640, color = "#ffffff", nodes, links };
    var project = new { title = "C# · 多通道采集与控制", boards = new[] { board } };
    foreach (int value in new[] { 0, 25 })
    {
        using var response = await post("/api/iot/topology-run", new { project, board = board.id, value });
        response.EnsureSuccessStatusCode();
        using var report = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        var devices = report.RootElement.GetProperty("devices").EnumerateArray()
            .ToDictionary(item => item.GetProperty("id").GetString()!);
        foreach (string id in sensors.Keys)
        {
            var row = devices[id];
            if (!row.GetProperty("joined").GetBoolean())
                throw new InvalidDataException("探测器未加入网关：" + id);
            if (id == "d07-29")
            {
                if (row.GetProperty("energized").GetBoolean() != (value > 0))
                    throw new InvalidDataException("智能插座开关回执不一致。");
            }
            else if (row.GetProperty("sample").ValueKind == JsonValueKind.Null)
                throw new InvalidDataException("传感器未返回读数：" + id);
        }
        Console.WriteLine(JsonSerializer.Serialize(new { value, devices = report.RootElement.GetProperty("devices") }));
    }
    return 0;
}

static async Task<int> AccessLifecycle(string[] commands, Func<string, object, Task<HttpResponseMessage>> post)
{
    const string card = "TRAINING-01";
    const string lab = "e01-01";
    var status = "unissued";
    var authorized = false;
    var unlocked = false;
    var history = new List<object>();
    var interactive = commands.Length == 0;
    var failed = false;
    var labels = new Dictionary<string, string>
    {
        ["status"] = "已查询当前卡片和门锁状态",
        ["issued"] = "已发卡",
        ["granted"] = "已授权",
        ["revoked"] = "已撤权",
        ["suspended"] = "已停用",
        ["resumed"] = "已恢复",
        ["cancelled"] = "已销卡",
        ["unlocked"] = "刷卡成功，门锁已开启",
        ["locked"] = "门锁已闭锁",
        ["card_not_issued"] = "卡片尚未发放",
        ["card_exists"] = "该教学卡已发放",
        ["card_cancelled"] = "该教学卡已销卡",
        ["card_suspended"] = "该教学卡已停用",
        ["card_not_suspended"] = "只有停用的卡片可以恢复",
        ["no_permission"] = "该教学卡尚未获得门禁权限",
        ["unknown_command"] = "未识别的操作",
        ["controller_error"] = "门禁控制器回执失败，已保留当前状态"
    };
    if (interactive)
    {
        Console.Error.WriteLine("小区门禁管理 | 教学模拟 | " + card);
        Console.Error.WriteLine("issue 发卡 / grant 授权 / revoke 撤权 / swipe 刷卡 / close 闭锁");
        Console.Error.WriteLine("suspend 停用 / resume 恢复 / cancel 销卡 / status 查询 / exit 结束");
    }

    IEnumerable<string> Inputs()
    {
        if (!interactive)
        {
            foreach (var command in commands) yield return command;
            yield break;
        }
        while (Console.ReadLine() is { } command && command.Trim() != "exit")
            yield return command;
    }

    foreach (var input in Inputs())
    {
        var command = input.Trim().ToLowerInvariant();
        var nextStatus = status;
        var nextAuthorized = authorized;
        var nextUnlocked = unlocked;
        string outcome;
        switch (command)
        {
            case "status":
                outcome = "status";
                break;
            case "swipe":
                outcome = status switch
                {
                    "unissued" => "card_not_issued",
                    "cancelled" => "card_cancelled",
                    "suspended" => "card_suspended",
                    _ => authorized ? "unlocked" : "no_permission"
                };
                nextUnlocked = outcome == "unlocked";
                break;
            case "close":
                outcome = "locked";
                nextUnlocked = false;
                break;
            case "issue" or "grant" or "revoke" or "suspend" or "resume" or "cancel":
                (outcome, nextStatus, nextAuthorized, nextUnlocked) = (command, status) switch
                {
                    ("issue", "unissued") => ("issued", "active", false, false),
                    (_, "unissued") => ("card_not_issued", status, authorized, unlocked),
                    (_, "cancelled") => ("card_cancelled", status, authorized, unlocked),
                    ("issue", _) => ("card_exists", status, authorized, unlocked),
                    ("cancel", _) => ("cancelled", "cancelled", false, false),
                    ("resume", "suspended") => ("resumed", "active", authorized, false),
                    ("resume", _) => ("card_not_suspended", status, authorized, unlocked),
                    (_, "suspended") => ("card_suspended", status, authorized, unlocked),
                    ("grant", _) => ("granted", status, true, unlocked),
                    ("revoke", _) => ("revoked", status, false, false),
                    ("suspend", _) => ("suspended", "suspended", authorized, false),
            _ => throw new InvalidOperationException("当前教学卡状态不支持此操作。")
                };
                break;
            default:
                outcome = "unknown_command";
                break;
        }

        var accepted = outcome is "status" or "issued" or "granted" or "revoked"
            or "suspended" or "resumed" or "cancelled" or "unlocked" or "locked";
        JsonElement? controller = null;
        string? controllerError = null;
        if (command == "swipe" || command == "close" || (unlocked && !nextUnlocked))
        {
            // The API replays each request from a fresh controller. Project the current
            // C# card permission into that request and confirm the returned door state.
            var operations = new List<object>();
            var simulateAuthorized = command == "swipe" ? nextUnlocked : unlocked;
            if (simulateAuthorized) operations.Add(Action("grant_card", card));
            operations.Add(Action("present_card", card));
            var closesDoor = command != "swipe";
            if (closesDoor) operations.Add(Action("relock_door"));
            try
            {
                using var reply = await post("/api/iot/run", new { lab, actions = operations });
                var response = await reply.Content.ReadAsStringAsync();
                reply.EnsureSuccessStatusCode();
                using var responseJson = JsonDocument.Parse(response);
                controller = responseJson.RootElement.Clone();
                var events = controller.Value.GetProperty("events");
                if (events.GetArrayLength() != operations.Count || events.EnumerateArray().Any(item => !item.GetProperty("ok").GetBoolean()))
                throw new InvalidDataException("门禁控制器拒绝了本次教学操作。");
                var last = events[events.GetArrayLength() - 1].GetProperty("result");
                if (last.GetProperty("reader").GetString() != card ||
                    last.GetProperty("authorized").GetBoolean() != simulateAuthorized ||
                    last.GetProperty("decision").GetString() != (simulateAuthorized ? "accepted" : "denied") ||
                    last.GetProperty("unlocked").GetBoolean() != nextUnlocked)
                throw new InvalidDataException("控制器回读与请求的门锁状态不一致。");
            }
            catch (Exception error) when (error is HttpRequestException or TaskCanceledException or
                                           JsonException or InvalidDataException or KeyNotFoundException or InvalidOperationException)
            {
                controllerError = error.Message;
                outcome = "controller_error";
                accepted = false;
                failed = true;
            }
        }

        if (outcome != "controller_error")
            (status, authorized, unlocked) = (nextStatus, nextAuthorized, nextUnlocked);
        history.Add(new { operation = command, accepted, outcome, status, authorized, unlocked, controller, controllerError });
        if (interactive)
            Console.Error.WriteLine($"{labels[outcome]} | 门锁{(unlocked ? "开启" : "闭锁")}");
    }

    Console.WriteLine(JsonSerializer.Serialize(new
    {
        mode = "teaching-simulation", card, lab, status, authorized, unlocked, history
    }));
    return failed ? 1 : 0;
}

static async Task<int> ParkingLifecycle(string[] commands, Func<string, object, Task<HttpResponseMessage>> post)
{
    const string vehicle = "TRAINING-01";
    const string lab = "e04-01";
    var status = "unissued";
    var parked = false;
    var bills = new List<JsonElement>();
    var history = new List<object>();
    var failed = false;
    var interactive = commands.Length == 0;
    var labels = new Dictionary<string, string>
    {
        ["issued"] = "教学车卡已发放", ["suspended"] = "教学车卡已停用",
        ["resumed"] = "教学车卡已恢复", ["cancelled"] = "教学车卡已销卡",
        ["entered"] = "模拟入口已放行", ["exited"] = "模拟出口已结算放行",
        ["report"] = "已查询车辆与结算记录", ["status"] = "已查询当前状态",
        ["not_issued"] = "车卡尚未发放", ["duplicate_card"] = "已发放该教学车卡",
        ["card_suspended"] = "车卡已停用", ["card_cancelled"] = "车卡已销卡",
        ["not_suspended"] = "车卡当前处于启用状态", ["vehicle_in_lot"] = "车仍在场内，请先办理出口",
        ["already_parked"] = "该车辆已入场", ["not_parked"] = "该车辆无有效入场记录",
        ["invalid_minutes"] = "模拟时长应为 1 至 1440 分钟",
        ["unknown_command"] = "未识别操作", ["controller_error"] = "闸机回执失败，车辆状态保留"
    };
    if (interactive)
    {
        Console.Error.WriteLine("停车场管理 | 教学模拟 | " + vehicle);
        Console.Error.WriteLine("issue 发卡 / suspend 停用 / resume 恢复 / cancel 销卡");
        Console.Error.WriteLine("entry 入场 / exit:31 停留31分钟并出场 / report 报表 / status 查询 / quit 结束");
    }

    IEnumerable<string> Inputs()
    {
        if (!interactive)
        {
            foreach (var command in commands) yield return command;
            yield break;
        }
        while (Console.ReadLine() is { } command && command.Trim() != "quit")
            yield return command;
    }

    foreach (var input in Inputs())
    {
        string command = input.Trim().ToLowerInvariant();
        int minutes = 0;
        string outcome = command switch
        {
            "status" => "status",
            "report" => "report",
            "issue" => status switch { "unissued" => "issued", "cancelled" => "card_cancelled", _ => "duplicate_card" },
            "entry" => status switch
            {
                "unissued" => "not_issued", "cancelled" => "card_cancelled", "suspended" => "card_suspended",
                _ => parked ? "already_parked" : "entered"
            },
            "suspend" or "resume" or "cancel" => (status, command) switch
            {
                ("unissued", _) => "not_issued",
                ("cancelled", _) => "card_cancelled",
                ("active", "resume") => "not_suspended",
                (_, "suspend" or "cancel") when parked => "vehicle_in_lot",
                ("suspended", "suspend") => "card_suspended",
                (_, "suspend") => "suspended",
                (_, "resume") => "resumed",
                _ => "cancelled"
            },
            _ when command.StartsWith("exit:", StringComparison.Ordinal) =>
                !int.TryParse(command[5..], out minutes) || minutes is < 1 or > 1440
                    ? "invalid_minutes" : parked ? "exited" : "not_parked",
            _ => "unknown_command"
        };
        JsonElement? controller = null;
        string? controllerError = null;
        if (outcome is "entered" or "exited" or "report")
        {
            // Each replay starts with a fresh gate. Reconstruct only the current visit.
            var operations = new List<object>();
            if (parked || outcome == "entered") operations.Add(Action("gate_entry"));
            if (outcome == "exited") operations.Add(Action("gate_exit", minutes));
            operations.Add(Action("gate_report"));
            try
            {
                using var reply = await post("/api/iot/run", new { lab, actions = operations });
                reply.EnsureSuccessStatusCode();
                using var payload = JsonDocument.Parse(await reply.Content.ReadAsStringAsync());
                controller = payload.RootElement.Clone();
                var events = controller.Value.GetProperty("events");
                if (events.GetArrayLength() != operations.Count || events.EnumerateArray().Any(item => !item.GetProperty("ok").GetBoolean()))
                throw new InvalidDataException("停车控制器拒绝了本次教学操作。");
                var result = events[events.GetArrayLength() - 1].GetProperty("result");
                var expectedParking = outcome == "entered" || (parked && outcome == "report");
                if (result.GetProperty("vehicle").GetString() != vehicle ||
                    result.GetProperty("in_lot").GetBoolean() != expectedParking)
                throw new InvalidDataException("停车控制器回读的车辆或占用状态不一致。");
                if (outcome == "exited")
                {
                    var currentBills = result.GetProperty("bills");
                    if (currentBills.GetArrayLength() != 1 ||
                        currentBills[0].GetProperty("minutes").GetInt32() != minutes)
                throw new InvalidDataException("停车结算回读与本次进出场记录不一致。");
                    bills.Add(currentBills[0].Clone());
                }
                parked = expectedParking;
            }
            catch (Exception error) when (error is HttpRequestException or TaskCanceledException or
                                           JsonException or InvalidDataException or KeyNotFoundException or InvalidOperationException)
            {
                controllerError = error.Message;
                outcome = "controller_error";
                failed = true;
            }
        }
        status = outcome switch
        {
            "issued" or "resumed" => "active", "suspended" => "suspended", "cancelled" => "cancelled", _ => status
        };
        var accepted = outcome is "issued" or "suspended" or "resumed" or "cancelled" or "entered" or "exited" or "report" or "status";
        history.Add(new { operation = command, accepted, outcome, status, parked, billCount = bills.Count, controller, controllerError });
        if (interactive)
            Console.Error.WriteLine($"{labels[outcome]} | {(parked ? "在场" : "不在场")} | 结算 {bills.Count} 次");
    }

    Console.WriteLine(JsonSerializer.Serialize(new { mode = "teaching-simulation", vehicle, lab, status, parked, bills, history }));
    return failed ? 1 : 0;
}

static async Task<int> AssetLifecycle(string[] commands, Func<string, object, Task<HttpResponseMessage>> post)
{
    const string tag = "TRAINING-01";
    const string lab = "e04-12";
    string? asset = null;
    bool retired = false;
    bool failed = false;
    bool interactive = commands.Length == 0;
    var history = new List<object>();
    var labels = new Dictionary<string, string>
    {
        ["registered"] = "教学资产已与标签绑定", ["detected"] = "读写器已检测到资产标签",
        ["not_detected"] = "读写器未检测到已注销标签", ["retired"] = "标签已注销并确认不可读",
        ["status"] = "已查询资产状态", ["duplicate"] = "该标签已登记资产",
        ["missing_asset"] = "尚未登记该标签", ["missing_label"] = "资产名称需要 1 至 60 字符",
        ["already_retired"] = "该标签已注销", ["unknown_command"] = "未识别操作",
        ["controller_error"] = "读写器回执不一致，已保留原状态"
    };
    if (interactive)
    {
        Console.Error.WriteLine("资产管理 | UHF 教学读取器 | " + tag);
        Console.Error.WriteLine("register:资产名称 登记 / detect 检测 / retire 注销 / status 查询 / quit 结束");
    }

    IEnumerable<string> Inputs()
    {
        if (!interactive)
        {
            foreach (var command in commands) yield return command;
            yield break;
        }
        while (Console.ReadLine() is { } command && command.Trim() != "quit")
            yield return command;
    }

    foreach (var input in Inputs())
    {
        var fields = input.Trim().Split(':', 2);
        var command = fields[0].Trim().ToLowerInvariant();
        var label = fields.Length == 2 ? fields[1].Trim() : "";
        var outcome = command switch
        {
            "status" => "status",
            "register" when label.Length is < 1 or > 60 || label.Any(char.IsControl) => "missing_label",
            "register" => retired ? "already_retired" : asset is null ? "registered" : "duplicate",
            "detect" => asset is null ? "missing_asset" : retired ? "not_detected" : "detected",
            "retire" => asset is null ? "missing_asset" : retired ? "already_retired" : "retired",
            _ => "unknown_command"
        };
        JsonElement? controller = null;
        string? errorDetail = null;
        if (outcome is "registered" or "detected" or "not_detected" or "retired")
        {
            var operations = new List<object> { Action("open"), Action("inventory") };
            bool simulateRetired = retired || outcome == "retired";
            if (simulateRetired)
                operations.AddRange([Action("retire_tag", "arm"), Action("confirm_retire"), Action("read"), Action("inventory")]);
            operations.Add(Action("close"));
            try
            {
                using var reply = await post("/api/iot/run", new { lab, actions = operations });
                reply.EnsureSuccessStatusCode();
                using var response = JsonDocument.Parse(await reply.Content.ReadAsStringAsync());
                controller = response.RootElement.Clone();
                var events = controller.Value.GetProperty("events");
                if (events.GetArrayLength() != operations.Count ||
                    !events[1].GetProperty("result").GetProperty("tags").EnumerateArray().Any(item => item.GetString() == tag) ||
                    events.EnumerateArray().Where((_, index) => !simulateRetired || index != 4)
                          .Any(item => !item.GetProperty("ok").GetBoolean()))
                throw new InvalidDataException("读取器未确认预期的教学标签。");
                if (simulateRetired &&
                    (!events[3].GetProperty("result").GetProperty("retired").GetBoolean() ||
                     events[4].GetProperty("ok").GetBoolean() ||
                     events[4].GetProperty("result").GetProperty("code").GetString() != "retired_tag" ||
                     events[5].GetProperty("result").GetProperty("tags").EnumerateArray().Any(item => item.GetString() == tag)))
                throw new InvalidDataException("已注销的教学标签仍返回响应，请复核状态。");
                if (outcome == "registered") asset = label;
                if (outcome == "retired") retired = true;
            }
            catch (Exception error) when (error is HttpRequestException or TaskCanceledException or
                                           JsonException or InvalidDataException or KeyNotFoundException or InvalidOperationException)
            {
                outcome = "controller_error";
                errorDetail = error.Message;
                failed = true;
            }
        }
        history.Add(new { operation = command, outcome, asset, retired, controller, errorDetail });
        if (interactive) Console.Error.WriteLine(labels[outcome]);
    }
    Console.WriteLine(JsonSerializer.Serialize(new { mode = "teaching-simulation", tag, lab, asset, retired, history }));
    return failed ? 1 : 0;
}

static async Task<int> WarehouseCourse(string[] commands, Func<string, object, Task<HttpResponseMessage>> post)
{
    var warehouses = new Dictionary<string, Dictionary<string, int>>(StringComparer.OrdinalIgnoreCase);
    var products = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
    var history = new List<object>();
    var interactive = commands.Length == 0;
    bool failed = false;

    IEnumerable<string> Inputs()
    {
        if (!interactive)
        {
            foreach (var command in commands) yield return command;
            yield break;
        }
        while (Console.ReadLine() is { } command && command.Trim() != "quit")
            yield return command;
    }
    if (interactive)
    {
        Console.Error.WriteLine("智能仓储 | 教学模拟");
        Console.Error.WriteLine("warehouse:库区 / register:编号:品名 / in:库区:编号:数量 / out:库区:编号:数量");
        Console.Error.WriteLine("stock:库区 / monitor:库区 / quit");
    }

    async Task<JsonElement> Sensor(string lab, string measurement)
    {
        using var response = await post("/api/iot/run", new { lab, actions = new[] { Action("connect"), Action("sample") } });
        response.EnsureSuccessStatusCode();
        using var json = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
        var events = json.RootElement.GetProperty("events");
        if (events.GetArrayLength() != 2 || events.EnumerateArray().Any(record => !record.GetProperty("ok").GetBoolean()))
            throw new InvalidDataException("网关未确认采样");
        if (!events[1].GetProperty("result").GetProperty(measurement).TryGetDouble(out double trueReading) || !double.IsFinite(trueReading))
            throw new InvalidDataException("网关返回无效采样值");
        return json.RootElement.Clone();
    }

    foreach (string input in Inputs())
    {
        var values = input.Trim().Split(':', StringSplitOptions.TrimEntries);
        string command = values[0].ToLowerInvariant();
        string target = values.Length > 1 ? values[1] : "";
        string product = values.Length > 2 ? values[2] : "";
        string outcome;
        object? result = null;
        switch (command)
        {
            case "warehouse" when values.Length == 2 && target.Length is > 0 and <= 60:
                outcome = warehouses.TryAdd(target, new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase))
                    ? "warehouse_added" : "warehouse_exists";
                break;
            case "register" when values.Length == 3 && target.Length is > 0 and <= 30 && product.Length is > 0 and <= 60:
                outcome = products.TryAdd(target, product) ? "registered" : "product_exists";
                break;
            case "in" or "out" when values.Length == 4:
                if (!warehouses.TryGetValue(target, out var warehouse)) outcome = "warehouse_missing";
                else if (!products.ContainsKey(product)) outcome = "product_missing";
                else if (!int.TryParse(values[3], out var units) || units is < 1 or > 100000) outcome = "invalid_quantity";
                else
                {
                    int current = warehouse.GetValueOrDefault(product);
                    long next = (long)current + (command == "in" ? units : -units);
                    if (next < 0) outcome = "insufficient_stock";
                    else if (next > int.MaxValue) outcome = "quantity_overflow";
                    else
                    {
                        warehouse[product] = (int)next;
                        outcome = command == "in" ? "received" : "dispatched";
                        result = new { product, units, before = current, after = (int)next };
                    }
                }
                break;
            case "stock" or "monitor" when values.Length == 2:
                if (!warehouses.TryGetValue(target, out var inventory))
                {
                    outcome = "warehouse_missing";
                    break;
                }
                var stock = inventory.OrderBy(pair => pair.Key).Select(pair => new {
                    code = pair.Key, name = products[pair.Key], quantity = pair.Value
                }).ToArray();
                outcome = "stock";
                result = stock;
                if (command == "monitor")
                {
                    try
                    {
                        var temperature = await Sensor("e06-02", "temperature_C");
                        var vibration = await Sensor("e06-04", "vibration_demo_mm_s");
                        outcome = "monitored";
                        result = new { stock, temperature, vibration };
                    }
                    catch (Exception error) when (error is HttpRequestException or TaskCanceledException or
                                                   JsonException or InvalidDataException or KeyNotFoundException or InvalidOperationException)
                    {
                        outcome = "controller_error";
                        result = new { stock, error = error.Message };
                        failed = true;
                    }
                }
                break;
            default:
                outcome = "invalid_command";
                break;
        }
        history.Add(new { command, target, outcome, result });
        if (interactive) Console.Error.WriteLine(JsonSerializer.Serialize(new { command, target, outcome, result },
            new JsonSerializerOptions { Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping }));
    }
    Console.WriteLine(JsonSerializer.Serialize(new { mode = "teaching-simulation", warehouses, products, history }));
    return failed ? 1 : 0;
}

static async Task<int> Fundamentals(string directory)
{
    if (!Directory.Exists(directory))
        throw new DirectoryNotFoundException("请选择已经存在的课程工作目录。");
    // Create an individual record to keep past student outputs available.
    var file = Path.Combine(directory, $"temperature-{Guid.NewGuid():N}.xml");
    var readings = new[] { 23, 25, 27 };
    var document = new XDocument(new XElement("samples",
        readings.Select((value, index) => new XElement("sample", new XAttribute("index", index), value))));
    await using (var stream = File.Open(file, FileMode.CreateNew))
        await document.SaveAsync(stream, SaveOptions.None, CancellationToken.None);
    var loaded = XDocument.Load(file).Root!.Elements("sample").Select(node => (int)node).ToArray();
    if (!loaded.SequenceEqual(readings)) throw new InvalidDataException("回读值与已登记的采样值不一致。");

    using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(5));
    var listener = new TcpListener(IPAddress.Loopback, 0);
    listener.Start();
    try
    {
        var serverTask = Task.Run(async () =>
        {
            using var peer = await listener.AcceptTcpClientAsync(timeout.Token);
            using var received = new StreamReader(peer.GetStream(), Encoding.UTF8, leaveOpen: true);
            using var sent = new StreamWriter(peer.GetStream(), new UTF8Encoding(false), leaveOpen: true) { AutoFlush = true };
            var line = await received.ReadLineAsync(timeout.Token);
                if (line != "AVERAGE") throw new InvalidDataException("教学命令未登记。");
            await sent.WriteLineAsync(loaded.Average().ToString(System.Globalization.CultureInfo.InvariantCulture));
        }, timeout.Token);
        using var session = new TcpClient();
        await session.ConnectAsync(IPAddress.Loopback, ((IPEndPoint)listener.LocalEndpoint).Port, timeout.Token);
        using var output = new StreamWriter(session.GetStream(), new UTF8Encoding(false), leaveOpen: true) { AutoFlush = true };
        using var input = new StreamReader(session.GetStream(), Encoding.UTF8, leaveOpen: true);
        await output.WriteLineAsync("AVERAGE");
        var average = await input.ReadLineAsync(timeout.Token);
        await serverTask;
    if (average != "25") throw new InvalidDataException("TCP 教学回读与预期结果不一致。");
        Console.WriteLine(JsonSerializer.Serialize(new { loaded, command = "AVERAGE", average, transport = "TCP loopback", file = Path.GetFileName(file) }));
        return 0;
    }
    finally
    {
        listener.Stop();
    }
}
