package cn.smartedu.gatewaylab;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.Proxy;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;

final class PortalClient {
    private static final String[] SENSORS = {
        "temperature_C", "humidity_pct", "smoke_demo_ppm", "co2_ppm"
    };
    private static final String[] ACTUATORS = {
        "shade", "ventilation", "skylight", "cooling_pad", "irrigation"
    };

    private final String baseUrl;
    private String session;

    PortalClient(int port) {
        if (port < 1 || port > 65535) {
            throw new IllegalArgumentException("请输入 1 至 65535 的门户端口");
        }
        baseUrl = "http://127.0.0.1:" + port;
    }

    JSONObject login(String username, String password) throws IOException, JSONException {
        session = null;
        JSONObject result = post("/api/teaching/login", new JSONObject()
            .put("username", username)
            .put("password", password));
        if (session == null) {
            throw new IOException("门户未返回登录会话");
        }
        return result.getJSONObject("user");
    }

    void logout() throws IOException, JSONException {
        try {
            post("/api/teaching/logout", new JSONObject());
        } finally {
            session = null;
        }
    }

    JSONObject rfidReplay(String experiment, JSONArray actions) throws IOException, JSONException {
        return post("/api/iot/run", new JSONObject().put("lab", experiment).put("actions", actions));
    }

    static final class SessionExpiredException extends IOException {
        SessionExpiredException() {
            super("门户会话已失效，请重新登录");
        }
    }

    void register(String username, String name, String role, String group) throws IOException, JSONException {
        JSONObject response = post("/api/iot/register", new JSONObject()
            .put("username", username).put("name", name).put("role", role).put("class_name", group));
        if (!response.optBoolean("pending")) throw new IOException("门户尚未确认收到注册申请");
    }

    private static JSONObject node(String key, String model, String label, int x, int y) throws JSONException {
        return new JSONObject().put("id", key).put("device", model)
            .put("name", label).put("x", x).put("y", y);
    }

    private static JSONObject wire(String a, String portA, String b, String portB) throws JSONException {
        return new JSONObject().put("a", new JSONArray().put(a).put(portA))
            .put("b", new JSONArray().put(b).put(portB));
    }

    JSONObject probeGroup(int group, int input) throws JSONException, IOException {
        if (input < 0 || input > 100) throw new IllegalArgumentException("教学输入须在 0–100 内");
        JSONArray nodes = new JSONArray();
        JSONArray links = new JSONArray();
        if (group == 0) {
            String[][] readers = {
                {"125 kHz", "d05-01", "d05-04"},
                {"ISO 14443", "d02-01", "d02-02"},
                {"ISO 15693", "d04-01", "d04-04"},
                {"18000-6C", "d03-01", "d03-02"},
                {"2.4 GHz", "d06-01", "d06-02"}
            };
            for (int i = 0; i < readers.length; i++) {
                String[] pair = readers[i];
                int y = 40 + 110 * i;
                nodes.put(node("power"+i, "d01-01", "电源", 24, y));
                nodes.put(node("pc"+i, "d01-02", "上位机", 204, y));
                nodes.put(node("reader"+i, pair[1], pair[0] + " 读写器", 414, y));
                nodes.put(node("tag"+i, pair[2], pair[0] + " 标签", 680, y));
                links.put(wire("power"+i, "out", "reader"+i, "power"));
                links.put(wire("pc"+i, "serial", "reader"+i, "host"));
                if (input > 0) links.put(wire("reader"+i, "field", "tag"+i, "field"));
            }
        } else {
            // 目录中 d07-02、d07-23 是额外设备，未计入第 32 页要求的 29 种。
            String[][] names = {
                {"PM2.5", "PM10", "烟雾", "空气温湿度", "震动", "红外热感", "大气压力", "角度"},
                {"位移", "扭矩", "拉力压力", "超声波液位", "转速", "激光测距", "热偶", "火焰"},
                {"液化石油气", "声音", "光敏电阻", "红外反射开关", "电感式接近", "电容式接近", "应急按钮", "农业采集器"},
                {"继电器", "数码管", "红外对射光栅", "电动窗帘", "智能插座", "门磁报警器", "光电旋转编码器"}
            };
            nodes.put(node("pc", "d01-02", "上位机", 24, 248));
            nodes.put(node("gateway", "d07-34", "协调器", 240, 248));
            links.put(wire("pc", "network", "gateway", "network"));
            String[] labels = names[group - 1];
            for (int i = 0; i < labels.length; i++) {
                int number = (group-1) * 8 + i + 1;
                if (number == 2 || number == 23) continue;
                String model = String.format(java.util.Locale.ROOT, "d07-%02d", number);
                nodes.put(node("sensor"+i, model, labels[i], 520, 12 + 72*i));
                links.put(wire("gateway", "radio", "sensor"+i, "radio"));
            }
        }
        JSONObject board = new JSONObject().put("id", "probe").put("name", "设备巡检")
            .put("width", 960).put("height", 640).put("color", "#ffffff")
            .put("nodes", nodes).put("links", links);
        JSONObject project = new JSONObject().put("title", "设备巡检").put("boards", new JSONArray().put(board));
        JSONObject response = post("/api/iot/topology-run", new JSONObject().put("project", project)
            .put("board", "probe").put("value", input));
        if (response.getJSONArray("devices").length() != nodes.length()) throw new IOException("设备回读数量不完整");
        return response.put("input", input);
    }


    JSONObject monitor() throws IOException, JSONException {
        JSONArray actions = new JSONArray().put(action("connect", null));
        for (String sensor : SENSORS) {
            actions.put(action("read_sensor", sensor));
        }
        JSONObject result = run("e06-11", actions);
        JSONArray readings = new JSONArray();
        JSONArray events = result.getJSONArray("events");
        for (int index = 1; index < events.length(); index++) {
            JSONObject reading = events.getJSONObject(index).getJSONObject("result");
            if (index > SENSORS.length || !SENSORS[index - 1].equals(reading.getString("sensor"))) {
                throw new IOException("环境监控通道与请求不一致");
            }
            readings.put(reading);
        }
        if (readings.length() != SENSORS.length) {
            throw new IOException("环境监控通道未读齐");
        }
        return result.put("readings", readings);
    }

    JSONArray sensorChannels() throws IOException, JSONException {
        JSONObject result = run("e06-10", new JSONArray().put(action("connect", null))
            .put(action("discover", null)));
        return result.getJSONArray("events").getJSONObject(1).getJSONObject("result")
            .getJSONArray("sensors");
    }

    JSONObject sampleSensor(String sensor, int value) throws IOException, JSONException {
        JSONObject result = run("e06-12", new JSONArray().put(action("connect", null))
            .put(action("set_sensor", sensor + "=" + value)).put(action("verify_sensor", sensor)));
        JSONObject event = result.getJSONArray("events").getJSONObject(2);
        JSONObject reading = event.getJSONObject("result");
        if (!event.getBoolean("ok") || !"verify_sensor".equals(event.getString("operation"))
            || !sensor.equals(reading.getString("sensor")) || value != reading.getInt("value")
            || !reading.getBoolean("simulated")) {
            throw new IOException("模拟传感器回读与设值不一致");
        }
        return reading;
    }

    JSONObject agriculture() throws IOException, JSONException {
        JSONArray actions = new JSONArray()
            .put(action("connect", null))
            .put(action("sample", null))
            .put(action("read_actuators", null));
        for (int index = 0; index < ACTUATORS.length - 1; index++) {
            actions.put(action("set_actuator", ACTUATORS[index] + "=on"));
        }
        actions.put(action("irrigate", null))
            .put(action("read_actuators", null))
            .put(action("sample", null));
        for (String actuator : ACTUATORS) {
            actions.put(action("set_actuator", actuator + "=off"));
        }
        actions.put(action("read_actuators", null));
        JSONObject result = run("e06-18", actions);
        JSONArray snapshots = new JSONArray();
        JSONArray events = result.getJSONArray("events");
        for (int index = 0; index < events.length(); index++) {
            JSONObject event = events.getJSONObject(index);
            if ("read_actuators".equals(event.getString("operation"))) {
                JSONObject states = event.getJSONObject("result").getJSONObject("actuators");
                for (String actuator : ACTUATORS) {
                    if (states.getBoolean(actuator) != (snapshots.length() == 1)) {
                        throw new IOException("执行器回读状态与操作不一致");
                    }
                }
                snapshots.put(states);
            }
        }
        if (snapshots.length() != 3) {
            throw new IOException("执行器状态回读不完整");
        }
        return result.put("actuatorSnapshots", snapshots);
    }

    JSONObject readWrite15693(String text) throws IOException, JSONException {
        if (text.trim().isEmpty() || text.getBytes(StandardCharsets.UTF_8).length > 8)
            throw new IllegalArgumentException("请输入 1 至 8 个 UTF-8 字节的课堂数据");
        JSONObject result = run("e03-09", new JSONArray().put(action("open", null))
            .put(action("inventory", null)).put(action("write", text))
            .put(action("read", null)).put(action("close", null)));
        JSONObject read = result.getJSONArray("events").getJSONObject(3);
        if (!read.getBoolean("ok") || !text.equals(read.getJSONObject("result").getString("data")))
            throw new IOException("模拟读回失败");
        return result;
    }

    JSONObject rfidLayout(RfidLesson lesson) throws IOException, JSONException {
        return switch (lesson) {
            case LF -> new JSONObject().put("layout", run("e01-02", new JSONArray()
                .put(action("layout", null)).put(action("read", null))
                .put(action("write", "DENIED"))));
            case HF_A -> new JSONObject().put("layout", run("e02-02", new JSONArray()
                .put(action("layout", null)))).put("practice", run("e02-03", new JSONArray()
                .put(action("read", null).put("block", 1))
                .put(action("inventory", null)).put(action("authorize", "demo"))
                .put(action("write", "LAB14443").put("block", 1))
                .put(action("read", null).put("block", 1))));
            case HF_V -> new JSONObject().put("layout", run("e03-13", new JSONArray()
                .put(action("open", null)).put(action("inventory", null))
                .put(action("system_info", null)).put(action("close", null))))
                .put("practice", run("e03-10", new JSONArray()
                    .put(action("open", null)).put(action("write", "LAB15693").put("block", 1))
                    .put(action("lock", null).put("block", 1))
                    .put(action("write", "DENIED").put("block", 1))
                    .put(action("security", null).put("block", 1)).put(action("close", null))));
            case UHF -> new JSONObject().put("layout", run("e04-02", new JSONArray()
                .put(action("layout", null)))).put("practice", run("e04-05", new JSONArray()
                .put(action("inventory", null)).put(action("select", "TRAINING-01"))
                .put(action("write", "LABUHF").put("block", 1))
                .put(action("read", null).put("block", 1))));
            case ACTIVE -> new JSONObject().put("layout", run("e05-06", new JSONArray()
                .put(action("read_tag_config", null)).put(action("set_tag_config", "1250"))
                .put(action("read_tag_config", null))));
        };
    }

    JSONObject topology(JSONObject project) throws IOException, JSONException {
        String board = project.getJSONArray("boards").getJSONObject(0).getString("id");
        return post("/api/iot/topology-run", new JSONObject().put("project", project)
            .put("board", board).put("return_project", true).put("value", 70));
    }

    private JSONObject run(String lab, JSONArray actions) throws IOException, JSONException {
        if (session == null) {
            throw new IOException("请先登录门户");
        }
        JSONObject result = rfidReplay(lab, actions);
        if (!result.getBoolean("complete")) {
            throw new IOException("模拟实验未完成");
        }
        return result;
    }

    private JSONObject action(String operation, String value) throws JSONException {
        return new JSONObject().put("op", operation)
            .put("value", value == null ? JSONObject.NULL : value);
    }

    private JSONObject post(String path, JSONObject payload) throws IOException, JSONException {
        HttpURLConnection connection = (HttpURLConnection) new URL(baseUrl + path)
            .openConnection(Proxy.NO_PROXY);
        try {
            connection.setInstanceFollowRedirects(false);
            connection.setConnectTimeout(7000);
            connection.setReadTimeout(10000);
            connection.setRequestMethod("POST");
            connection.setDoOutput(true);
            connection.setRequestProperty("Content-Type", "application/json; charset=UTF-8");
            if (session != null) {
                connection.setRequestProperty("Cookie", session);
            }
            byte[] data = payload.toString().getBytes(StandardCharsets.UTF_8);
            connection.setFixedLengthStreamingMode(data.length);
            try (OutputStream output = connection.getOutputStream()) {
                output.write(data);
            }
            int status = connection.getResponseCode();
            if (status != 200) {
                if ("/api/iot/register".equals(path)) {
                    if (status == 409) throw new IOException("该账号已存在或正在审核，请核对账号。");
                    if (status == 400) throw new IOException("请核对账号、显示姓名和班级或院系名称。");
                    throw new IOException("当前环境未能受理申请，请联系本地教学管理员（HTTP " + status + "）");
                }
                if (status == 401 && !"/api/teaching/login".equals(path)) throw new SessionExpiredException();
                throw new IOException(status == 401 ? "账号或密码有误" : "门户请求失败（HTTP " + status + "）");
            }
            if ("/api/teaching/login".equals(path)) {
                readSession(connection.getHeaderFields());
            }
            try (InputStream input = connection.getInputStream();
                 BufferedReader reader = new BufferedReader(new InputStreamReader(input, StandardCharsets.UTF_8))) {
                StringBuilder body = new StringBuilder();
                char[] buffer = new char[4096];
                int count;
                while ((count = reader.read(buffer)) != -1) {
                    body.append(buffer, 0, count);
                }
                return new JSONObject(body.toString());
            }
        } finally {
            connection.disconnect();
        }
    }

    private void readSession(Map<String, List<String>> headers) {
        for (Map.Entry<String, List<String>> header : headers.entrySet()) {
            if (!"Set-Cookie".equalsIgnoreCase(header.getKey())) {
                continue;
            }
            for (String candidate : header.getValue()) {
                String cookie = candidate.split(";", 2)[0];
                if (cookie.startsWith("smartedu_demo_session=") || cookie.startsWith("smartedu_session=")) {
                    session = cookie;
                    return;
                }
            }
        }
    }
}
