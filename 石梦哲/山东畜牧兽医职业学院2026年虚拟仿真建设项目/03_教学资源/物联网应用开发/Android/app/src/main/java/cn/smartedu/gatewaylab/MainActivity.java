package cn.smartedu.gatewaylab;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.text.InputType;
import android.text.method.PasswordTransformationMethod;
import android.view.Gravity;
import android.view.View;
import android.view.inputmethod.InputMethodManager;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class MainActivity extends Activity {
    private static final int TEMPLATE_REQUEST = 21;
    private static final int MAX_TEMPLATE_BYTES = 256 * 1024;
    private static final int INK = Color.rgb(23, 45, 48);
    private static final int ACCENT = Color.rgb(1, 99, 91);
    private static final int MUTED = Color.rgb(66, 91, 92);
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final List<Button> blockedWhileBusy = new ArrayList<>();
    private DeviceLog log;
    private PortalClient client;
    private String identity;
    private int portalPort = 8790;
    private volatile boolean disposed;
    private ProbeSocket probeSocket;
    private boolean registering;
    private boolean home;
    private boolean busy;
    private LinearLayout page;
    private ProgressBar progress;
    private TextView result;
    private WsnPanel wsn;
    private RfidEditor rfidEditor;
    private JSONObject template;
    private Button templateRun;
    private TopologyDiagram topologyDiagram;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        DisplayNames.initialize(this);
        log = new DeviceLog(this);
        getWindow().setStatusBarColor(ACCENT);
        getWindow().setNavigationBarColor(INK);
        showLogin("");
    }

    private void screen(String title, String detail) {
        screen(title, detail, "返回课程首页", this::showHome);
    }

    private void screen(String title, String detail, String back, Runnable backAction) {
        blockedWhileBusy.clear();
        wsn = null;
        if (rfidEditor != null) rfidEditor.clear();
        rfidEditor = null;
        templateRun = null;
        topologyDiagram = null;
        home = false;
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(Color.rgb(239, 247, 245));
        page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(20), dp(22), dp(20), dp(24));
        page.setFocusableInTouchMode(true);
        scroll.addView(page);
        setContentView(scroll);
        page.requestFocus();

        if ((client != null || registering) && backAction != null) button(back, false, backAction);
        TextView heading = text(title, 27, INK);
        heading.setTypeface(null, Typeface.BOLD);
        heading.setPadding(0, dp(10), 0, dp(5));
        add(page, heading, 2);
        add(page, text(detail, 14, MUTED), 16);
        progress = new ProgressBar(this);
        progress.setContentDescription("正在处理");
        LinearLayout.LayoutParams width = new LinearLayout.LayoutParams(dp(28), dp(28));
        width.gravity = Gravity.CENTER_HORIZONTAL;
        page.addView(progress, width);
        progress.setVisibility(View.GONE);
        result = null;
    }

    private void showLogin(String message) {
        registering = false;
        screen("物联网网关实训", "使用统一教学门户账号登录原生实训。");
        TextView connect = text("门户连接", 17, INK);
        connect.setTypeface(null, Typeface.BOLD);
        add(page, connect, 6);
        EditText port = field("门户端口", InputType.TYPE_CLASS_NUMBER);
        port.setText(String.valueOf(portalPort));
        EditText account = field("门户账号", InputType.TYPE_CLASS_TEXT);
        EditText password = field("门户密码", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        password.setTransformationMethod(PasswordTransformationMethod.getInstance());
        button("登录统一门户", true, () -> login(port, account, password));
        button("师生注册申请", false, () -> showRegistration(port));
        add(page, text("电脑运行门户后，通过 USB 或 Android 模拟器转发本机端口。", 13, MUTED), 10);
        result(message);
    }

    private void showRegistration(EditText port) {
        try {
            int value = Integer.parseInt(port.getText().toString().trim());
            if (value < 1 || value > 65535) throw new NumberFormatException();
            portalPort = value;
        } catch (NumberFormatException error) {
            port.setError("请输入 1 至 65535 的门户端口");
            return;
        }
        registering = true;
        screen("师生注册申请", "在本地教学环境申请演示身份。使用演示资料，提交后等待审核发放账号。", "返回登录", () -> showLogin(""));
        android.widget.Spinner role = new android.widget.Spinner(this);
        role.setContentDescription("申请身份");
        role.setAdapter(new android.widget.ArrayAdapter<>(this, android.R.layout.simple_spinner_dropdown_item,
            new String[]{"学生", "教师"}));
        add(page, role, 8);
        EditText account = field("申请账号", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        EditText name = field("显示姓名", InputType.TYPE_CLASS_TEXT);
        EditText group = field("所在班级或院系", InputType.TYPE_CLASS_TEXT);
        button("提交注册申请", true, () -> {
            String username = account.getText().toString().trim();
            String nickname = name.getText().toString().trim();
            String affiliation = group.getText().toString().trim();
            String kind = role.getSelectedItemPosition() == 1 ? "teacher" : "student";
            if (!username.matches("[a-zA-Z][a-zA-Z0-9_]{3,31}")) {
                account.setError("请用字母开头，输入 4–32 位英文字母、数字或下划线");
                return;
            }
            if (nickname.isEmpty()) {
                name.setError("请输入显示姓名");
                return;
            }
            if (affiliation.isEmpty()) {
                group.setError("请输入班级或院系");
                return;
            }
            setBusy(true);
            result.setText("正在提交注册申请…");
            worker.execute(() -> {
                try {
                    new PortalClient(portalPort).register(username, nickname, kind, affiliation);
                    runOnUiThread(() -> {
                        if (disposed) return;
                        setBusy(false);
                        showLogin("注册申请已提交，审核通过后请使用发放的账号密码登录。");
                    });
                } catch (IOException | JSONException error) {
                    runOnUiThread(() -> {
                        if (disposed) return;
                        setBusy(false);
                        result.setText(DisplayNames.error(error, "申请失败，请检查门户端口及本地注册设置。"));
                    });
                }
            });
        });
        result("");
    }

    private void login(EditText port, EditText account, EditText password) {
        final int number;
        try {
            number = Integer.parseInt(port.getText().toString().trim());
            if (number < 1 || number > 65535) throw new NumberFormatException();
        } catch (NumberFormatException error) {
            port.setError("请输入 1 至 65535 的门户端口");
            return;
        }
        String username = account.getText().toString().trim();
        String secret = password.getText().toString();
        if (username.isEmpty() || secret.isEmpty()) {
            result.setText("请输入门户账号和密码。");
            return;
        }
        InputMethodManager keyboard = getSystemService(InputMethodManager.class);
        if (keyboard != null) keyboard.hideSoftInputFromWindow(password.getWindowToken(), 0);
        password.setText("");
        portalPort = number;
        final PortalClient connection = new PortalClient(number);
        setBusy(true);
        result.setText("正在登录统一教学门户。");
        worker.execute(() -> {
            try {
                JSONObject user = connection.login(username, secret);
                if (disposed) {
                    revoke(connection);
                    return;
                }
                runOnUiThread(() -> {
                    if (isDestroyed()) return;
                    client = connection;
                    identity = user.optString("name", username);
                    busy = false;
                    showHome();
                });
            } catch (IOException | JSONException error) {
                runOnUiThread(() -> {
                    if (isDestroyed()) return;
                    setBusy(false);
                    result.setText(DisplayNames.error(error, "登录失败，请检查门户连接、账号和密码。"));
                });
            }
        });
    }

    private void showHome() {
        if (busy) {
            if (wsn != null) wsn.stop();
            if (busy) return;
        }
        screen("实训课程", "当前用户 · " + identity, null, null);
        home = true;
        button("RFID 标签实训", true, this::showRfid);
        button("WSN 与环境监控", true, this::showWsn);
        button("智能农业", true, this::showAgriculture);
        button("拓扑模板", true, this::showTopology);
        button("Android基础控件练习", false, () -> startActivity(new Intent(this, FundamentalsActivity.class)));
        button("设备巡检", true, this::showDevices);
        button("查看设备操作日志", false, this::showLog);
        button("退出登录", false, this::logout);
        result("");
    }

    private void showDevices() {
        screen("设备巡检", "门户教学仿真 · 每组由原生端组网，查看网关或读写器回传的状态。");
        String[] groups = {"四频段 · 五组读写器与标签", "Zigbee · 环境与姿态", "Zigbee · 工业测量",
            "Zigbee · 现场感知", "Zigbee · 执行与监测"};
        android.widget.Spinner group = new android.widget.Spinner(this);
        group.setContentDescription("选择设备组");
        group.setAdapter(new android.widget.ArrayAdapter<>(this, android.R.layout.simple_spinner_dropdown_item, groups));
        add(page, group, 8);
        add(page, text("教学输入 0–100。RFID 为 0 时移出标签，非零时放入。", 14, MUTED), 4);
        EditText signal = field("教学输入", InputType.TYPE_CLASS_NUMBER);
        signal.setText("70");
        TextView status = text("", 14, MUTED);
        CheckBox control = new CheckBox(this);
        control.setText("允许上位机调整本次模拟输入一次");
        control.setTextColor(INK);
        control.setChecked(false);
        control.setSaveEnabled(false);
        control.setVisibility(View.GONE);
        Button share = new Button(this);
        button("运行设备巡检", true, () -> {
            String value = signal.getText().toString().trim();
            if (!value.matches("[0-9]{1,3}") || Integer.parseInt(value) > 100) {
                signal.setError("请输入 0 至 100 的整数");
                return;
            }
            control.setVisibility(View.GONE);
            control.setChecked(false);
            share.setVisibility(View.GONE);
            status.setText("");
            int position = group.getSelectedItemPosition();
            runLab(groups[position], c -> c.probeGroup(position, Integer.parseInt(value)),
                response -> {
                    JSONObject snapshot = probeSnapshot(groups[position], response);
                    result.setText(snapshot.getString("summary"));
                    control.setVisibility(View.VISIBLE);
                    control.setOnCheckedChangeListener((box, checked) ->
                        share.setText(checked ? "通过 USB 允许单次操作" : "通过 USB 共享本次读数"));
                    share.setOnClickListener(v -> {
                        if (probeSocket != null) {
                            share.setEnabled(false);
                            stopSharing();
                            return;
                        }
                        group.setSelection(position);
                        signal.setText(snapshot.optString("input"));
                        group.setEnabled(false);
                        signal.setEnabled(false);
                        control.setEnabled(false);
                        PortalClient current = client;
                        ProbeSocket.Request request = control.isChecked()
                            ? input -> probeSnapshot(groups[position], current.probeGroup(position, input)) : null;
                        shareProbe(share, status, snapshot, request, () -> {
                            group.setEnabled(true);
                            signal.setEnabled(true);
                            control.setEnabled(true);
                            control.setChecked(false);
                            signal.setText(snapshot.optString("input"));
                            result.setText(snapshot.optString("summary"));
                        });
                    });
                    share.setVisibility(View.VISIBLE);
                });
        });
        result("选择设备组，改变输入后再次运行，对比先后回读。");
        share.setText("通过 USB 共享本次读数");
        share.setTextColor(ACCENT);
        share.setBackground(buttonShape(Color.WHITE, true));
        share.setMinHeight(dp(46));
        share.setVisibility(View.GONE);
        add(page, control, 2);
        add(page, share, 8);
        add(page, status, 6);
    }

    private void shareProbe(Button share, TextView status, JSONObject snapshot,
                            ProbeSocket.Request request, Runnable restore) {
        ProbeSocket session = new ProbeSocket();
        probeSocket = session;
        share.setText("关闭共享");
        status.setText("正在开启本机共享…");
        setBusy(true);
        share.setEnabled(true);
        worker.execute(() -> {
            String message;
            try {
                session.share(snapshot, request == null ? null : value -> {
                    JSONObject response = request.run(value);
                    runOnUiThread(() -> {
                        if (disposed || probeSocket != session) return;
                        try {
                            snapshot.put("input", value).put("summary", response.getString("summary"))
                                .put("devices", response.getJSONArray("devices"));
                            log.record("上位机模拟操作", response.getString("summary"));
                        } catch (JSONException error) {
                            log.record("上位机模拟操作", "回读数据不完整");
                        }
                    });
                    return response;
                }, () -> runOnUiThread(() -> {
                    if (probeSocket != session || disposed) return;
                    status.setText("USB 转发端口 " + ProbeSocket.PORT + " · 一次性口令 " + session.code
                        + (request == null ? "\n限读本次模拟结果，45 秒内连接。"
                            : "\n仅限上方设备组，45 秒内可调整一次模拟输入（0–100）。"));
                }));
                message = "已发送本次模拟结果，共享已关闭。";
            } catch (IOException | JSONException problem) {
                message = DisplayNames.error(problem, "共享未完成，连接已关闭。请检查端口及上位机连接。");
            }
            String outcome = message;
            runOnUiThread(() -> {
                if (disposed) return;
                String feedback = probeSocket == session ? outcome : "已停止本次共享。";
                probeSocket = null;
                share.setText("通过 USB 共享本次读数");
                status.setText(feedback);
                restore.run();
                log.record(request == null ? "上位机只读共享" : "上位机单次共享", feedback);
                setBusy(false);
            });
        });
    }

    private void stopSharing() {
        ProbeSocket active = probeSocket;
        if (active == null) return;
        probeSocket = null;
        active.stop();
    }

    private String reading(JSONObject row) throws JSONException {
        if (row.has("tags")) {
            if (!row.getBoolean("powered") || !row.getBoolean("serial")) return "检查电源与串口";
            return "检出 " + row.getJSONArray("tags").length() + " 张标签";
        }
        if (row.has("joined") && !row.getBoolean("joined")) return "未入网";
        if (row.has("display")) return row.getString("display");
        if (row.has("on")) return row.getBoolean("on") ? "吸合" : "断开";
        if (row.has("power_W")) return row.getString("power_W") + " W";
        if (row.has("pulses")) return row.getString("pulses") + " 脉冲";
        if (row.has("position_cm")) return row.getString("position_cm") + " cm";
        Object sample = row.get("sample");
        if (sample instanceof JSONObject) {
            JSONObject fields = (JSONObject) sample;
            return fields.getString("air_C") + " ℃ / 土壤 " + fields.getString("soil_moisture_pct") + "%";
        }
        if (sample instanceof Boolean) return (Boolean) sample ? "触发" : "未触发";
        return sample + " " + row.optString("unit", "教学刻度") + (row.optBoolean("alarm") ? " · 预警" : "");
    }

    private JSONObject probeSnapshot(String title, JSONObject response) throws JSONException {
        StringBuilder output = new StringBuilder(title).append(" · 输入 ").append(response.getInt("input"));
        JSONArray devices = response.getJSONArray("devices");
        for (int i = 0; i < devices.length(); i++) {
            JSONObject row = devices.getJSONObject(i);
            String id = row.getString("id");
            if (id.startsWith("reader") || id.startsWith("sensor")) {
                output.append("\n").append(row.getString("name")).append("　").append(reading(row));
            }
        }
        return new JSONObject().put("simulation", true).put("summary", output.toString())
            .put("input", response.getInt("input")).put("devices", devices);
    }


    private void showRfid() {
        screen("RFID 标签实训", "选择标签结构课，或验证 ISO/IEC 15693 模拟读写。");
        button("RFID 标签存储结构课", true, this::chooseRfidLesson);
        button("RFID 存储编辑器", true, this::showRfidEditor);
        EditText tag = field("ISO 15693 教学数据（1 至 8 个 UTF-8 字节）", InputType.TYPE_CLASS_TEXT);
        tag.setText("LAB15693");
        button("ISO 15693 教学读写", true, () -> {
            String data = tag.getText().toString().trim();
            if (data.isEmpty() || data.getBytes(StandardCharsets.UTF_8).length > 8) {
                tag.setError("请输入 1 至 8 个 UTF-8 字节");
                log.record("ISO 15693 教学读写", "拒绝 · 数据长度无效");
                return;
            }
            runLab("ISO 15693 教学读写", c -> c.readWrite15693(data), this::displayRfid);
        });
        result("练习结果将显示读回内容和五项操作。");
    }

    private void showRfidEditor() {
        screen("RFID 存储编辑器", "使用门户回读检查模拟数据块与操作权限。", "返回 RFID 标签实训", this::showRfid);
        rfidEditor = new RfidEditor(this, worker, log, this::portalLogin, this::setBusy, this::sessionExpired);
        page.addView(rfidEditor);
    }

    private void showWsn() {
        screen("WSN 与环境监控", "读取四路环境数据，或配置模拟传感器并通过趋势观察门户回读。");
        button("读取模拟环境数据", true, () -> runLab("读取模拟环境数据", PortalClient::monitor, this::displayEnvironment));
        result("");
        wsn = new WsnPanel(this, worker, log, this::portalLogin, this::setBusy, this::sessionExpired);
        page.addView(wsn);
    }

    private void showAgriculture() {
        screen("智能农业", "观察五类执行器的开启与复位，并比较喷灌前后的土壤湿度。");
        button("模拟农业执行器和喷灌", true, () -> runLab("模拟农业执行器和喷灌", PortalClient::agriculture, this::displayAgriculture));
        result("");
    }

    private void showTopology() {
        screen("拓扑模板", "导入课程 JSON，核对节点、连线和仿真回读。");
        button("从文件导入拓扑模板", true, this::chooseTemplate);
        templateRun = button("验证并运行导入拓扑", true, () -> {
            if (template != null) {
                topologyDiagram.setVisibility(View.GONE);
                runLab("验证并运行导入拓扑", c -> c.topology(template), this::displayTopology);
            }
        });
        templateRun.setEnabled(template != null);
        result(template == null ? "可使用课程提供的 WSN 采集联动模板。" : "已导入 · " + template.optString("title"));
        topologyDiagram = new TopologyDiagram(this);
        topologyDiagram.setVisibility(View.GONE);
        page.addView(topologyDiagram, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(168)));
    }

    private void logout() {
        PortalClient connection = client;
        setBusy(true);
        worker.execute(() -> {
            String message = "已退出登录";
            try {
                connection.logout();
            } catch (PortalClient.SessionExpiredException ignored) {
                // The old session is already invalid on the portal.
            } catch (IOException | JSONException error) {
                message = "本机已退出 · 门户暂未确认会话撤销";
            }
            String outcome = message;
            runOnUiThread(() -> { if (!isDestroyed()) resetSession(outcome); });
        });
    }

    void sessionExpired() {
        if (!isDestroyed()) resetSession("门户会话已失效，请重新登录");
    }

    private void resetSession(String message) {
        if (wsn != null) wsn.stop();
        client = null;
        identity = null;
        template = null;
        busy = false;
        showLogin(message);
    }

    private WsnPanel.PortalLogin portalLogin() {
        PortalClient current = client;
        if (current == null) throw new IllegalArgumentException("请先登录统一门户");
        return () -> current;
    }

    private void chooseTemplate() {
        Intent selection = new Intent(Intent.ACTION_OPEN_DOCUMENT)
            .addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
        startActivityForResult(selection, TEMPLATE_REQUEST);
    }

    @Override
    protected void onActivityResult(int request, int status, Intent data) {
        super.onActivityResult(request, status, data);
        if (request != TEMPLATE_REQUEST || status != RESULT_OK || data == null || data.getData() == null
            || client == null || templateRun == null) return;
        Uri uri = data.getData();
        setBusy(true);
        worker.execute(() -> {
            JSONObject imported = null;
            String message;
            try {
                imported = loadTemplate(uri);
                message = "已导入 · " + imported.getString("title");
            } catch (IOException | JSONException | SecurityException error) {
                message = DisplayNames.error(error, "模板导入失败，请检查文件内容和读取权限。");
            }
            JSONObject current = imported;
            String outcome = message;
            runOnUiThread(() -> {
                if (isDestroyed()) return;
                template = current;
                topologyDiagram.setVisibility(View.GONE);
                result.setOnClickListener(null);
                log.record("导入拓扑模板", current == null ? "拒绝 · 模板无效" : "成功");
                result.setText(outcome);
                setBusy(false);
            });
        });
    }

    private JSONObject loadTemplate(Uri uri) throws IOException, JSONException {
        try (InputStream stream = getContentResolver().openInputStream(uri);
             ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            if (stream == null) throw new IOException("无法打开所选文件");
            byte[] chunk = new byte[8192];
            int count;
            while ((count = stream.read(chunk)) != -1) {
                if (output.size() + count > MAX_TEMPLATE_BYTES) throw new IOException("模板超过 256 KiB");
                output.write(chunk, 0, count);
            }
            JSONObject document = new JSONObject(new String(output.toByteArray(), StandardCharsets.UTF_8));
            if (document.getString("title").trim().isEmpty() || document.getJSONArray("boards").length() == 0)
                throw new IOException("需要包含标题及至少一个实验桌面");
            return document;
        }
    }

    private void runLab(String label, LabRequest request, LabResult present) {
        PortalClient current = client;
        if (current == null) return;
        setBusy(true);
        result.setOnClickListener(null);
        result.setText("正在运行 · " + label);
        worker.execute(() -> {
            try {
                JSONObject response = request.execute(current);
                runOnUiThread(() -> {
                    if (isDestroyed()) return;
                    log.recordEvents(label, response);
                    try {
                        present.show(response);
                    } catch (JSONException error) {
                        result.setText("实验响应缺少所需数据");
                    }
                    setBusy(false);
                });
            } catch (PortalClient.SessionExpiredException expired) {
                runOnUiThread(this::sessionExpired);
            } catch (IOException | JSONException | IllegalArgumentException error) {
                runOnUiThread(() -> {
                    if (isDestroyed()) return;
                    log.record(label, "失败 · 门户或设备未确认操作");
                    result.setText(DisplayNames.error(error, "实验未完成，请检查连接或输入后重试。"));
                    setBusy(false);
                });
            }
        });
    }

    private void displayRfid(JSONObject data) throws JSONException {
        JSONArray events = data.getJSONArray("events");
        JSONObject reading = events.getJSONObject(3).getJSONObject("result");
        result.setText("读回数据 " + reading.getString("data") + "\n块 " + reading.getInt("block")
            + "\n" + events.length() + " 项已执行 · 打开、寻卡、写入、读回、关闭");
        details(data);
    }

    private void displayEnvironment(JSONObject data) throws JSONException {
        JSONArray readings = data.getJSONArray("readings");
        String[] names = {"温度", "相对湿度", "烟雾教学值", "二氧化碳浓度"};
        StringBuilder text = new StringBuilder("模拟环境读数");
        for (int index = 0; index < names.length; index++) {
            JSONObject reading = readings.getJSONObject(index);
            text.append("\n").append(names[index]).append("  ").append(reading.getInt("value"))
                .append(" ").append(reading.getString("unit"));
        }
        result.setText(text);
        details(data);
    }

    private void displayAgriculture(JSONObject data) throws JSONException {
        JSONArray states = data.getJSONArray("actuatorSnapshots");
        JSONArray events = data.getJSONArray("events");
        List<Integer> humidity = new ArrayList<>();
        for (int index = 0; index < events.length(); index++) {
            JSONObject event = events.getJSONObject(index);
            if ("sample".equals(event.getString("operation"))) {
                JSONObject sample = event.getJSONObject("result");
                humidity.add(sample.getInt("moisture_pct"));
            }
        }
        if (humidity.size() != 2) throw new JSONException("缺少喷灌前后读数");
        result.setText("执行器回读 " + states.length() + " 组 · 全关、全开、全关\n"
            + "土壤湿度 " + humidity.get(0) + "% → " + humidity.get(1)
            + "%\n遮阳帘、通风、天窗、水帘、喷灌");
        details(data);
    }

    private void displayTopology(JSONObject data) throws JSONException {
        JSONArray devices = data.getJSONArray("devices");
        JSONObject board = data.getJSONObject("project").getJSONArray("boards").getJSONObject(0);
        JSONArray links = board.getJSONArray("links");
        topologyDiagram.display(board);
        topologyDiagram.setVisibility(View.VISIBLE);
        StringBuilder text = new StringBuilder("拓扑运行完成 · ").append(devices.length()).append(" 个模拟节点");
        for (int index = 0; index < devices.length(); index++) {
            JSONObject device = devices.getJSONObject(index);
            text.append("\n").append(device.getString("name")).append("  ")
                .append(DisplayNames.term("iotValue", device.getString("state")));
        }
        result.setText(text);
        String payload = DisplayNames.topologySummary(devices, links);
        result.setOnClickListener(view -> showTextDialog("拓扑运行结果", payload));
        result.append("\n\n点按此处查看运行摘要");
    }

    private void details(JSONObject response) throws JSONException {
        String payload = DisplayNames.json("iot", response);
        result.setOnClickListener(view -> showTextDialog("门户响应", payload));
        result.append("\n\n点按此处查看门户响应");
    }

    private void chooseRfidLesson() {
        RfidLesson[] lessons = RfidLesson.values();
        String[] labels = new String[lessons.length];
        for (int index = 0; index < labels.length; index++) labels[index] = lessons[index].title;
        new AlertDialog.Builder(this).setTitle("选择教学标签")
            .setItems(labels, (dialog, index) -> {
                RfidLesson lesson = lessons[index];
                runLab("RFID 结构课 / " + lesson.title, c -> c.rfidLayout(lesson), response -> {
                    String[] lines = lesson.describe(response).toArray(new String[0]);
                    result.setText("已获取 " + lesson.title + " 教学响应。");
                    new AlertDialog.Builder(this).setTitle(lesson.title)
                        .setItems(lines, null).setPositiveButton("关闭", null).show();
                });
            }).setNegativeButton("取消", null).show();
    }

    private void showTextDialog(String title, String body) {
        TextView content = text(body, 14, INK);
        content.setTextIsSelectable(true);
        content.setPadding(dp(20), dp(12), dp(20), dp(12));
        ScrollView scroll = new ScrollView(this);
        scroll.addView(content);
        new AlertDialog.Builder(this).setTitle(title).setView(scroll).setPositiveButton("关闭", null).show();
    }

    private void showLog() {
        JSONArray entries = log.entries();
        String[] lines = new String[entries.length()];
        for (int index = 0; index < lines.length; index++) lines[index] = DisplayNames.logEntry(entries.optString(index));
        AlertDialog.Builder dialog = new AlertDialog.Builder(this)
            .setTitle("设备操作日志 · 本机最近 120 条").setPositiveButton("关闭", null);
        if (lines.length == 0) dialog.setMessage("暂无操作记录");
        else dialog.setItems(lines, null);
        dialog.show();
    }

    private void setBusy(boolean value) {
        busy = value;
        progress.setVisibility(value ? View.VISIBLE : View.GONE);
        for (Button button : blockedWhileBusy) button.setEnabled(!value);
        if (templateRun != null) templateRun.setEnabled(!value && template != null);
        if (wsn != null) wsn.setPortalBusy(value);
        if (rfidEditor != null) rfidEditor.setPortalBusy(value);
    }

    private EditText field(String hint, int type) {
        EditText field = new EditText(this);
        field.setHint(hint);
        field.setSingleLine(true);
        field.setInputType(type);
        field.setSaveEnabled(false);
        field.setTextColor(INK);
        add(page, field, 12);
        return field;
    }

    private Button button(String label, boolean primary, Runnable action) {
        Button button = new Button(this);
        button.setText(label);
        button.setAllCaps(false);
        button.setTextSize(15);
        button.setMinHeight(dp(50));
        button.setTextColor(primary ? Color.WHITE : ACCENT);
        android.graphics.drawable.StateListDrawable state = new android.graphics.drawable.StateListDrawable();
        state.addState(new int[]{-android.R.attr.state_enabled}, buttonShape(Color.rgb(174, 202, 198), false));
        state.addState(new int[]{android.R.attr.state_pressed}, buttonShape(primary ? INK : Color.rgb(209, 232, 225), !primary));
        state.addState(new int[]{}, buttonShape(primary ? ACCENT : Color.WHITE, !primary));
        button.setBackground(state);
        button.setOnClickListener(view -> action.run());
        blockedWhileBusy.add(button);
        add(page, button, 9);
        return button;
    }

    private GradientDrawable buttonShape(int color, boolean outlined) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(color);
        shape.setCornerRadius(dp(9));
        if (outlined) shape.setStroke(dp(1), Color.rgb(194, 220, 214));
        return shape;
    }

    private void result(String initial) {
        result = text(initial, 15, INK);
        result.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        add(page, result, 10);
    }

    private TextView text(String value, int size, int color) {
        TextView label = new TextView(this);
        label.setText(value);
        label.setTextSize(size);
        label.setTextColor(color);
        return label;
    }

    private void add(LinearLayout target, View item, int bottom) {
        LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        size.bottomMargin = dp(bottom);
        target.addView(item, size);
    }

    private int dp(int size) {
        return Math.round(size * getResources().getDisplayMetrics().density);
    }

    @Override
    public void onBackPressed() {
        stopSharing();
        if (wsn != null) wsn.stop();
        if (busy) return;
        if (rfidEditor != null) showRfid();
        else if (client != null && !home) showHome();
        else if (client != null) logout();
        else if (registering) showLogin("");
        else super.onBackPressed();
    }

    @Override
    protected void onStop() {
        stopSharing();
        if (wsn != null) wsn.stop();
        super.onStop();
    }

    @Override
    protected void onDestroy() {
        stopSharing();
        disposed = true;
        PortalClient active = client;
        if (active != null) worker.execute(() -> revoke(active));
        worker.shutdown();
        super.onDestroy();
    }

    private void revoke(PortalClient connection) {
        try {
            connection.logout();
        } catch (IOException | JSONException ignored) {
            // The app no longer owns the local session.
        }
    }

    @FunctionalInterface
    private interface LabRequest {
        JSONObject execute(PortalClient client) throws IOException, JSONException;
    }

    @FunctionalInterface
    private interface LabResult {
        void show(JSONObject result) throws JSONException;
    }
}
