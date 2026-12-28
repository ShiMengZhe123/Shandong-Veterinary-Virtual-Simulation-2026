using System.Globalization;
using System.Text.Json;
using System.Text.Json.Serialization;

// One process replays one student's submitted actions for one lab.
// No SQL, network or file inputs are accepted from this command.
internal sealed class BusinessCases
{
    record Request([property: JsonPropertyName("case")] string Case,
                   [property: JsonPropertyName("actions")] string[] Actions);
    record Command(string name, string[] fields, string example);
    record Result(string command, bool ok, string message);

    readonly Dictionary<string, string> state = new();
    readonly Dictionary<string, Command> commands = new();
    readonly Dictionary<string, Func<string[], string>> handlers = new();

    public static int Run()
    {
        CultureInfo.CurrentCulture = CultureInfo.InvariantCulture;
        try
        {
            var input = JsonSerializer.Deserialize<Request>(Console.In.ReadToEnd());
            if (input?.Actions is null || input.Actions.Length > 200)
                throw new ArgumentException("请提交最多 200 条实验动作。");
            var lab = new BusinessCases(input.Case);
            var events = input.Actions.Select(lab.Perform).ToList();
            var last = events.LastOrDefault();
            Console.WriteLine(JsonSerializer.Serialize(new
            {
                ok = last?.ok ?? true,
                message = last?.message ?? "请按流程开始教学模拟。",
                events,
                lab.state,
                commands = lab.commands.Values
            }));
            return 0;
        }
        catch (Exception ex) when (ex is JsonException or ArgumentException)
        {
            string message = ex is JsonException ? "实验数据格式有误。" : ex.Message;
            Console.WriteLine(JsonSerializer.Serialize(new { ok = false, message }));
            return 2;
        }
    }

    BusinessCases(string name)
    {
        state["数据来源"] = "课堂模拟";
        switch (name)
        {
            case "mall": Mall(); break;
            case "card": Campus(false); break;
            case "residence": Gate("小区门禁"); break;
            case "parking": Gate("停车场"); break;
            case "access": Gate("综合门禁"); break;
            case "staff": Staff(); break;
            case "vehicle": Vehicles(); break;
            case "campus": Campus(true); break;
            case "asset": Assets(); break;
            case "warehouse": Warehouse(); break;
            default: throw new ArgumentException("请选择已有开发案例。");
        }
    }

    void Add(string example, string fields, Func<string[], string> apply)
    {
        var args = example.Split(':');
        var labels = fields.Split('|', StringSplitOptions.RemoveEmptyEntries);
        if (args.Length != labels.Length + 1) throw new InvalidOperationException(example);
        commands.Add(args[0], new Command(args[0], labels, example));
        handlers.Add(args[0], apply);
    }

    Result Perform(string command)
    {
        try
        {
            if (string.IsNullOrWhiteSpace(command) || command.Length > 160 || command.Any(char.IsControl))
                return new Result("", false, "请输入 160 字内的单条操作。");
            string[] parts = command.Split(':', StringSplitOptions.TrimEntries);
            if (!commands.TryGetValue(parts[0], out var spec))
                throw new ArgumentException("本案例没有该项操作。");
            Require(parts.Length == spec.fields.Length + 1, "输入项数量有误，请检查英文冒号。");
            for (int i = 0; i < spec.fields.Length; ++i)
                Require(parts[i+1].Length is > 0 and <= 60, spec.fields[i] + "须为 1 至 60 字。");
            string message = handlers[parts[0]](parts[1..]);
            return new Result(command, true, message);
        }
        catch (ArgumentException ex)
        {
            return new Result(command, false, ex.Message);
        }
    }

    static void Require(bool condition, string message)
    {
        if (!condition) throw new ArgumentException(message);
    }

    static int Number(string text, int minimum = 1, int maximum = 9999)
    {
        Require(int.TryParse(text, NumberStyles.None, CultureInfo.InvariantCulture, out int n)
            && n >= minimum && n <= maximum, $"请输入 {minimum} 至 {maximum} 的整数。");
        return n;
    }

    static decimal DecimalInput(string text, decimal min, decimal max)
    {
        const NumberStyles style = NumberStyles.AllowDecimalPoint | NumberStyles.AllowLeadingSign;
        Require(decimal.TryParse(text, style, CultureInfo.InvariantCulture, out decimal number)
            && number >= min && number <= max && decimal.Round(number, 2) == number,
            $"请输入 {min} 至 {max} 的数字，最多两位小数。");
        return number;
    }

    static decimal Money(string text) => DecimalInput(text, 0.01m, 1000000);

    static T Find<T>(Dictionary<string,T> records, string key, string label) =>
        records.TryGetValue(key, out var record) ? record : throw new ArgumentException(label + "不存在，请先登记。");

    // Thresholds are entered by the learner for comparison only.
    void Alarm(string label, string unit, decimal min, decimal max, string example)
    {
        Add(example, $"读数（{unit}）|教学上限（{unit}）", a =>
        {
            var reading = DecimalInput(a[0], min, max);
            var limit = DecimalInput(a[1], min, max);
            string status = reading > limit ? "预警" : "正常";
            return state[label] = $"{reading} {unit}，上限 {limit} {unit}，{status}";
        });
    }

    sealed class Product(string title, decimal price)
    {
        public string Title { get; } = title;
        public decimal Price = price;
        public int Stock;
        public int Displayed;
        public string? Shelf;
    }

    void Mall()
    {
        var products = new Dictionary<string, Product>();
        var shelves = new HashSet<string>();
        var members = new Dictionary<string, decimal>();
        var cart = new Dictionary<string, int>();
        int visitors = 0;
        decimal revenue = 0;
        state["营业额"] = "0.00 元";
        state["购物车"] = "空";

        Product Item(string id) => Find(products, id, "商品");
        string Show(string id)
        {
            var item = Item(id);
            return state["商品 " + id] = $"{item.Title} · 单价 {item.Price:F2} 元 · 库房 {item.Stock} 件 · "
                + $"货架 {item.Shelf ?? "未分配"} · 在架 {item.Displayed} 件";
        }
        string Balance(string id) => state["会员 " + id] = $"余额 {members[id]:F2} 元";
        decimal Total() => cart.Sum(line => Item(line.Key).Price * line.Value);
        string Cart() => state["购物车"] = cart.Count == 0 ? "空" :
            string.Join("，", cart.Select(kv => $"{kv.Key} × {kv.Value}")) + $"，合计 {Total():F2} 元";

        Add("商品登记:SKU1:夹克:50", "商品编号|名称|单价（元）", a =>
        {
            var price = Money(a[2]);
            Require(products.TryAdd(a[0], new Product(a[1], price)), "商品编号重复。");
            return Show(a[0]);
        });
        Add("货架设置:A1", "货架编号", a =>
        {
            Require(shelves.Add(a[0]), "该货架已设置。");
            return state["货架清单"] = string.Join("、", shelves);
        });
        void Stock(string example, int direction)
        {
            Add(example, "商品编号|数量（件）", a =>
            {
                var item = Item(a[0]);
                int change = Number(a[1]) * direction;
                Require(item.Stock + change >= 0, "库房余量不足，出库失败。");
                item.Stock += change;
                return Show(a[0]);
            });
        }
        Stock("商品入库:SKU1:10", 1);
        Stock("商品出库:SKU1:1", -1);
        Add("上架补货:SKU1:A1:5", "商品编号|货架编号|数量（件）", a =>
        {
            var item = Item(a[0]);
            int quantity = Number(a[2]);
            Require(shelves.Contains(a[1]), "请先设置该货架。");
            Require(item.Shelf == a[1] || item.Displayed == 0, "请在原货架补货。");
            Require(item.Stock >= quantity, "库房余量不足。");
            item.Stock -= quantity;
            item.Displayed += quantity;
            item.Shelf = a[1];
            return Show(a[0]);
        });
        Add("发送价格:SKU1:45", "商品编号|新价（元）", a =>
        {
            var item = Item(a[0]);
            Require(item.Shelf != null, "请先上架再更新电子价签。");
            item.Price = Money(a[1]);
            Cart();
            return "价签及购物车已更新。" + Show(a[0]);
        });
        Add("人流量监控:6:2", "进入人数|离开人数", a =>
        {
            int count = visitors + Number(a[0], 0) - Number(a[1], 0);
            Require(count >= 0, "离场人数超过可离场人数。");
            visitors = count;
            return state["店内人数"] = $"{visitors} 人";
        });
        Add("购物车设置:SKU1:2", "商品编号|件数（0 移除）", a =>
        {
            var item = Item(a[0]);
            int quantity = Number(a[1], 0);
            Require(item.Displayed >= quantity, "在架数量不足。");
            if (quantity == 0) cart.Remove(a[0]);
            else cart[a[0]] = quantity;
            return Cart();
        });
        Add("广告推送:A1:新款试穿", "货架编号|广告内容", a =>
        {
            Require(shelves.Contains(a[0]), "该货架尚未配置。");
            return state["广告屏 " + a[0]] = a[1];
        });
        Add("购物引导:SKU1", "商品编号", a =>
        {
            var item = Item(a[0]);
            Require(item.Displayed > 0, "商品暂未上架或已售罄。");
            return state["购物引导"] = $"请到 {item.Shelf} 货架选购{item.Title}。";
        });
        Add("发会员卡:M01", "会员卡号", a =>
        {
            Require(members.TryAdd(a[0], 0), "会员卡号已存在。");
            return Balance(a[0]);
        });
        Add("会员卡充值:M01:100", "会员卡号|金额（元）", a =>
        {
            var balance = Find(members, a[0], "会员卡");
            members[a[0]] = balance + Money(a[1]);
            return Balance(a[0]);
        });
        Add("商品试穿:SKU1:M", "商品编号|试穿尺码", a =>
        {
            var item = Item(a[0]);
            Require(item.Displayed > 0, "请先补货，再将试穿标签送入感应区。");
            return state["试衣间识别"] = $"{a[0]} · {item.Title} · 尺码 {a[1]} · 归架位置 {item.Shelf}";
        });
        Add("结算:M01", "会员卡号", a =>
        {
            var balance = Find(members, a[0], "会员卡");
            Require(cart.Count > 0, "购物车为空。");
            decimal total = Total();
            Require(balance >= total, "余额不足，保留购物车及库存。");
            string receipt = $"会员 {a[0]}，{Cart()}";
            foreach (var line in cart)
            {
                Item(line.Key).Displayed -= line.Value;
                Show(line.Key);
            }
            members[a[0]] -= total;
            revenue += total;
            state["营业额"] = $"{revenue:F2} 元";
            state["结算小票"] = receipt;
            cart.Clear();
            Cart();
            return receipt + "，" + Balance(a[0]);
        });
        Alarm("温度", "°C", -20, 60, "温度预警:32:30");
        Alarm("湿度", "%RH", 0, 100, "湿度预警:60:70");
        Alarm("烟雾", "模拟 ppm", 0, 1000, "烟雾预警:80:60");
        Add("红外预警:1", "对射遮挡（0 否，1 是）", a =>
            state["红外对射"] = Number(a[0], 0, 1) == 1 ? "触发遮挡预警" : "通光正常");
        Alarm("震动", "mm/s", 0, 30, "震动预警:4:3");
    }

    sealed class CampusAccount
    {
        public decimal Balance;
        public string Status = "正常";
        public HashSet<string> Attendance = new();
    }

    void Campus(bool integrated)
    {
        var cards = new Dictionary<string, CampusAccount>();
        string Show(string id)
        {
            var account = cards[id];
            var attendance = integrated ? "" : $" · 考勤 {account.Attendance.Count} 次";
            return state["卡 " + id] = $"{account.Status} · 余额 {account.Balance:F2} 元{attendance}";
        }
        CampusAccount RequireStatus(string id, string expected = "正常")
        {
            var account = Find(cards, id, "校园卡");
            Require(account.Status == expected, $"要求卡片状态为{expected}，当前为{account.Status}。");
            return account;
        }
        Add("发卡:C01", "校园卡号", a =>
        {
            Require(cards.TryAdd(a[0], new CampusAccount()), "请使用新卡号。");
            return Show(a[0]);
        });
        Add("充值:C01:100", "校园卡号|金额（元）", a =>
        {
            var account = RequireStatus(a[0]);
            account.Balance += Money(a[1]);
            return Show(a[0]);
        });
        void Spend(string name, int amount)
        {
            decimal sales = 0;
            Add($"{name}:C01:{amount}", "校园卡号|金额（元）", a =>
            {
                var account = RequireStatus(a[0]);
                decimal charge = Money(a[1]);
                Require(account.Balance >= charge, "余额不足。");
                account.Balance -= charge;
                sales += charge;
                state[name + "累计"] = $"{sales:F2} 元";
                return $"已扣 {charge:F2} 元，" + Show(a[0]);
            });
        }
        if (integrated)
        {
            Spend("澡堂消费", 5);
            Spend("食堂消费", 12);
            Spend("商品消费", 20);
        }
        else
        {
            Spend("消费", 20);
            Add("考勤:C01:第一课", "校园卡号|课次", a =>
            {
                var account = RequireStatus(a[0]);
                Require(account.Attendance.Add(a[1]), "该课次已完成考勤。");
                return $"{a[1]} 考勤成功，" + Show(a[0]);
            });
        }
        Add("挂失:C01", "校园卡号", a =>
        {
            RequireStatus(a[0]).Status = "挂失";
            return Show(a[0]);
        });
        Add("取消挂失:C01", "校园卡号", a =>
        {
            RequireStatus(a[0], "挂失").Status = "正常";
            return Show(a[0]);
        });
        Add("退卡:C01", "校园卡号", a =>
        {
            var account = RequireStatus(a[0]);
            decimal refund = account.Balance;
            account.Status = "已退卡";
            account.Balance = 0;
            state["退款 " + a[0]] = $"{refund:F2} 元";
            return $"已退 {refund:F2} 元，" + Show(a[0]);
        });
    }

    sealed class Pass(string owner, bool authorized)
    {
        public string Owner = owner;
        public string Status = "启用";
        public bool Authorized = authorized;
        public bool Inside;
    }

    void Gate(string name)
    {
        bool isLot = name == "停车场";
        bool manageRights = name == "综合门禁";
        string barrier = isLot ? "道闸" : "门锁";
        string? holder = null;
        var cards = new Dictionary<string, Pass>();
        state[barrier] = "关闭";
        string Show(string id)
        {
            var card = cards[id];
            string location = isLot ? (card.Inside ? " · 在场" : " · 场外") : "";
            string right = card.Authorized ? "已授权" : "无权限";
            return state["通行卡 " + id] = $"{card.Owner} · {card.Status} · {right}{location}";
        }
        Pass Active(string id)
        {
            var card = Find(cards, id, "通行卡");
            Require(card.Status == "启用", "卡片" + card.Status);
            return card;
        }
        string Close()
        {
            holder = null;
            state[barrier] = "关闭";
            return $"{barrier}已关闭。";
        }
        Add(isLot ? "发卡:P01:教学车01" : "发卡:P01:住户甲", isLot ? "卡号|车牌" : "卡号|持有人", a =>
        {
            if (isLot)
                Require(!cards.Values.Any(p => p.Owner == a[1] && p.Status != "已销卡"), "同一车牌已有通行卡。");
            Require(cards.TryAdd(a[0], new Pass(a[1], !manageRights)), "通行卡号已存在。");
            return Show(a[0]);
        });
        if (manageRights)
        {
            Add("授权:P01", "卡号", a =>
            {
                Active(a[0]).Authorized = true;
                return Show(a[0]);
            });
        }
        Add("刷卡开门:P01", "卡号", a =>
        {
            var card = Active(a[0]);
            Require(card.Authorized, "该卡无通行权限。");
            Require(holder is null, $"请先关闭{barrier}。");
            holder = a[0];
            string direction = "";
            if (isLot)
            {
                card.Inside = !card.Inside;
                direction = card.Inside ? "入场" : "离场";
                state["场内车辆"] = $"{cards.Values.Count(p => p.Inside)} 辆";
            }
            state[barrier] = $"已开启 · {card.Owner} {direction}";
            return $"{barrier}已开启，" + Show(a[0]);
        });
        Add("关门", "", _ =>
        {
            Require(holder != null, $"{barrier}已经关闭。");
            return Close();
        });
        if (manageRights)
        {
            Add("撤权:P01", "卡号", a =>
            {
                Active(a[0]).Authorized = false;
                if (holder == a[0]) Close();
                return Show(a[0]);
            });
        }
        Add("停用:P01", "卡号", a =>
        {
            Active(a[0]).Status = "已停用";
            if (holder == a[0]) Close();
            return Show(a[0]);
        });
        Add("恢复:P01", "卡号", a =>
        {
            var card = Find(cards, a[0], "通行卡");
            Require(card.Status == "已停用", "仅允许恢复已停用卡。");
            card.Status = "启用";
            return Show(a[0]);
        });
        Add("销卡:P01", "卡号", a =>
        {
            var card = Find(cards, a[0], "通行卡");
            Require(card.Status != "已销卡", "卡片已注销。");
            Require(!card.Inside, "车辆仍在场，请先刷卡离场。");
            if (holder == a[0]) Close();
            card.Authorized = false;
            card.Status = "已销卡";
            return Show(a[0]);
        });
    }

    void Staff()
    {
        var staff = new Dictionary<string, string>();
        var sessions = new Dictionary<string, HashSet<string>>();
        var present = new Dictionary<string, string>();
        Add("刷卡登记:S01:学员甲", "工卡号|姓名", a =>
        {
            Require(staff.TryAdd(a[0], a[1]), "该工卡已经登记。");
            return state["工卡 " + a[0]] = a[1] + " · 已登记";
        });
        Add("会议登记:例会一", "会议名称", a =>
        {
            Require(sessions.TryAdd(a[0], new()), "该会议已经登记。");
            return state["会议 " + a[0]] = "已登记，等待签到";
        });
        string Summary(string meeting)
        {
            return state["会议 " + meeting] =
                $"签到 {sessions[meeting].Count} 人，在场 {present.Values.Count(v => v == meeting)} 人";
        }
        Add("刷卡签到:S01:例会一", "工卡号|会议名称", a =>
        {
            string person = Find(staff, a[0], "工卡");
            var meeting = Find(sessions, a[1], "会议");
            Require(!present.ContainsKey(a[0]), "请先签退。");
            Require(meeting.Add(a[0]), "同一会议不可重复签到。");
            present.Add(a[0], a[1]);
            state["工卡 " + a[0]] = $"{person} · {a[1]} 已签到";
            return Summary(a[1]);
        });
        Add("签退:S01", "工卡号", a =>
        {
            string person = Find(staff, a[0], "工卡");
            Require(present.Remove(a[0], out string? meeting), "请先签到。");
            state["工卡 " + a[0]] = $"{person} · {meeting} 已签退";
            return Summary(meeting!);
        });
    }

    sealed class Vehicle(string plate)
    {
        public string Plate = plate;
        public int Entries;
        public int Exits;
        public bool Inside => Entries > Exits;
    }

    void Vehicles()
    {
        var fleet = new Dictionary<string, Vehicle>();
        string Report()
        {
            int count = fleet.Values.Count(v => v.Inside);
            return state["监控统计"] = $"累计入 {fleet.Values.Sum(v => v.Entries)} · 累计出 {fleet.Values.Sum(v => v.Exits)} · 在场 {count} 辆";
        }
        string Show(string id)
        {
            var vehicle = Find(fleet, id, "车卡");
            return state["车卡 " + id] =
                $"{vehicle.Plate} · 入 {vehicle.Entries} 次 · 出 {vehicle.Exits} 次 · {(vehicle.Inside ? "在场" : "场外")}";
        }
        Add("发卡:V01:教学车01", "车卡号|车牌", a =>
        {
            Require(!fleet.Values.Any(v => v.Plate == a[1]), "同一车牌只能注册一次。");
            Require(fleet.TryAdd(a[0], new Vehicle(a[1])), "卡号已占用。");
            return Show(a[0]);
        });
        Add("入场:V01", "车卡号", a =>
        {
            var vehicle = Find(fleet, a[0], "车卡");
            Require(!vehicle.Inside, "车辆已入场。");
            vehicle.Entries++;
            return Show(a[0]) + "，" + Report();
        });
        Add("出场:V01", "车卡号", a =>
        {
            var vehicle = Find(fleet, a[0], "车卡");
            Require(vehicle.Inside, "没有入场记录。");
            vehicle.Exits++;
            return Show(a[0]) + "，" + Report();
        });
        Add("监控统计", "", _ => Report());
        Add("信息查询:V01", "车卡号", a => Show(a[0]));
    }

    void Assets()
    {
        var assets = new Dictionary<string, string>();
        var retired = new HashSet<string>();
        Add("标签登记:T01:传感器", "标签编号|资产名称", a =>
        {
            Require(assets.TryAdd(a[0], a[1]), "该标签已登记或已注销。");
            return state["资产 " + a[0]] = a[1] + " · 已登记";
        });
        Add("标签检测:T01", "读到的标签编号", a =>
        {
            string asset = Find(assets, a[0], "资产标签");
            Require(!retired.Contains(a[0]), "该标签已注销。");
            return state["资产 " + a[0]] = asset + " · 检测匹配";
        });
        Add("标签注销:T01", "标签编号", a =>
        {
            string asset = Find(assets, a[0], "资产标签");
            Require(retired.Add(a[0]), "该标签已注销。");
            return state["资产 " + a[0]] = asset + " · 已注销";
        });
    }

    void Warehouse()
    {
        var warehouses = new Dictionary<string, Dictionary<string, int>>();
        var products = new Dictionary<string, string>();
        Add("货仓设置:一号库", "货仓名称", a =>
        {
            Require(warehouses.TryAdd(a[0], new()), "货仓已经登记。");
            return state["货仓 " + a[0]] = "空仓";
        });
        Add("商品登记:WD1:温度计", "商品编号|名称", a =>
        {
            Require(products.TryAdd(a[0], a[1]), "商品已经登记。");
            return state["商品 " + a[0]] = a[1] + " · 已登记";
        });
        string Monitor(string warehouse)
        {
            var stock = Find(warehouses, warehouse, "货仓");
            return state["货仓 " + warehouse] = stock.Count == 0 ? "空仓" :
                string.Join("，", stock.Select(kv => $"{kv.Key} {products[kv.Key]} {kv.Value} 件"));
        }
        void Transfer(string example, int direction)
        {
            Add(example, "货仓名称|商品编号|数量（件）", a =>
            {
                var stock = Find(warehouses, a[0], "货仓");
                Find(products, a[1], "商品");
                int before = stock.GetValueOrDefault(a[1]);
                int after = before + Number(a[2]) * direction;
                Require(after >= 0, "当前货仓库存不足。");
                stock[a[1]] = after;
                Monitor(a[0]);
                return $"{a[0]} · {a[1]} 原库存 {before}，现库存 {after} 件。";
            });
        }
        Transfer("商品入库:一号库:WD1:10", 1);
        Transfer("商品出库:一号库:WD1:3", -1);
        Add("商品监控:一号库", "货仓名称", a => Monitor(a[0]));
        void Sensor(string label, string sample, string unit, decimal min, decimal max)
        {
            Add($"{label}:一号库:{sample}", $"货仓名称|实训读数（{unit}）", a =>
            {
                Find(warehouses, a[0], "货仓");
                decimal value = DecimalInput(a[1], min, max);
                return state[label + " " + a[0]] = $"{value} {unit}";
            });
        }
        Sensor("震动检测", "2.4", "mm/s", 0, 30);
        Sensor("温度检测", "23", "°C", -20, 60);
    }
}
