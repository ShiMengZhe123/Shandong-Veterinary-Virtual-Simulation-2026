
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.CookieManager;
import java.net.InetSocketAddress;
import java.net.Proxy;
import java.net.ProxySelector;
import java.net.SocketAddress;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import java.util.regex.Pattern;

public final class GatewayLab {
    record Action(String operation, Object value) {
        Action(String operation) { this(operation, null); }
        String json() {
            String argument = value instanceof String text ? quote(text) : String.valueOf(value);
            return "{\"op\":" + quote(operation) + ",\"value\":" + argument + "}";
        }
    }

    record Exercise(String lab, List<Action> actions) {
        Exercise(String lab, Action... actions) { this(lab, List.of(actions)); }
        String json() {
            return "{\"lab\":" + quote(lab) + ",\"actions\":[" +
                    String.join(",", actions.stream().map(Action::json).toList()) + "]}";
        }
    }

    static final Map<String, Exercise> CASES = Map.ofEntries(
        Map.entry("15693-channels", new Exercise("e03-05", new Action("channel", 2), new Action("inventory"),
            new Action("channel", 1), new Action("inventory"))),
        Map.entry("15693-block-lock", new Exercise("e03-10", new Action("open"), new Action("write", "LAB"),
            new Action("lock"), new Action("write", "TEST"), new Action("security"), new Action("close"))),
        Map.entry("15693-dsfid", new Exercise("e03-15", new Action("open"), new Action("dsfid", 4),
            new Action("lock_dsfid"), new Action("dsfid", 5), new Action("system_info"), new Action("close"))),
        Map.entry("15693-info", new Exercise("e03-13", new Action("open"), new Action("inventory"),
            new Action("system_info"), new Action("close"))),
        Map.entry("15693-blocks", new Exercise("e03-22", new Action("lock"), new Action("security"),
            new Action("security_range", 4))),
        Map.entry("15693-all", new Exercise("e03-07", new Action("open"), new Action("inventory"), new Action("close"))),
        Map.entry("14443-serial", new Exercise("e02-08", new Action("open"), new Action("inventory"), new Action("close"))),
        Map.entry("14443-quiet", new Exercise("e02-16", new Action("sleep"), new Action("inventory"),
            new Action("wake"), new Action("inventory"))),
        Map.entry("14443-auth", new Exercise("e02-10", new Action("authorize", "invalid"), new Action("authorize", "demo"))),
        Map.entry("14443-data", new Exercise("e02-11", new Action("authorize", "demo"), new Action("write", "Card23"), new Action("read"))),
        Map.entry("active-serial", new Exercise("e05-04", new Action("open"), new Action("inventory"), new Action("close"))),
        Map.entry("infrared", new Exercise("e06-05", new Action("connect"), new Action("sample"))),
        Map.entry("vibration", new Exercise("e06-04", new Action("connect"), new Action("sample"))),
        Map.entry("beam", new Exercise("e06-08", new Action("connect"), new Action("sample"))),
        Map.entry("agriculture", new Exercise("e06-18", new Action("connect"), new Action("sample"), new Action("irrigate"), new Action("sample"))),
        Map.entry("agriculture-manual", new Exercise("e06-18", new Action("connect"), new Action("sample"),
            new Action("read_actuators"), new Action("set_actuator", "ventilation=on"), new Action("irrigate"), new Action("sample"),
            new Action("read_actuators"), new Action("set_actuator", "ventilation=off"), new Action("set_actuator", "irrigation=off"),
            new Action("read_actuators"))),
        Map.entry("15693-serial", new Exercise("e03-09", new Action("open"), new Action("inventory"),
            new Action("write", "JAVA"), new Action("read"), new Action("close"))),
        Map.entry("15693-lock", new Exercise("e03-14", new Action("open"), new Action("afi", 34),
            new Action("lock_afi"), new Action("afi", 35), new Action("system_info"), new Action("close"))),
        Map.entry("lf-serial", new Exercise("e01-05", new Action("open"), new Action("inventory"), new Action("close"))),
        Map.entry("hf-wallet", new Exercise("e02-12", new Action("issue"), new Action("credit", 12), new Action("debit", 5))),
        Map.entry("uhf-serial", new Exercise("e04-11", new Action("open"), new Action("inventory"), new Action("select", "TRAINING-01"),
            new Action("write", "UHF"), new Action("read"), new Action("close"))),
        Map.entry("active-data", new Exercise("e05-02", new Action("write", "ACTIVE"), new Action("read"))),
        Map.entry("gateway", new Exercise("e06-09", new Action("connect"), new Action("ping"))),
        Map.entry("relay", new Exercise("e06-07", new Action("connect"), new Action("relay"))),
        Map.entry("display", new Exercise("e06-06", new Action("connect"), new Action("display", "26.4"))),
        Map.entry("environment", new Exercise("e06-11", new Action("connect"), new Action("read_sensor", "temperature_C"),
            new Action("read_sensor", "humidity_pct"), new Action("read_sensor", "smoke_demo_ppm"), new Action("read_sensor", "co2_ppm")))
    );
    private static String quote(String text) {
        StringBuilder json = new StringBuilder("\"");
        for (int i = 0; i < text.length(); i++) {
            char c = text.charAt(i);
            if (c == '"' || c == '\\') json.append('\\').append(c);
            else if (c < 32) json.append(String.format("\\u%04x", (int)c));
            else json.append(c);
        }
        return json.append('"').toString();
    }

    private static String post(HttpClient client, String endpoint, String path, String json) throws Exception {
        var request = HttpRequest.newBuilder(URI.create(endpoint + path)).timeout(Duration.ofSeconds(10))
                .header("Content-Type", "application/json")
                .POST(HttpRequest.BodyPublishers.ofString(json)).build();
        var reply = client.send(request, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
        if (reply.statusCode() != 200) throw new IllegalStateException("HTTP " + reply.statusCode());
        return reply.body();
    }

    // The teaching endpoint returns a flat numeric sample object and a separate quoted frame.
    private static final Pattern SAMPLE = Pattern.compile(
            "\"operation\"\\s*:\\s*\"sample\"\\s*,\\s*\"ok\"\\s*:\\s*true\\s*,\\s*\"result\"\\s*:\\s*\\{([^{}]+)\\}");
    private static final Pattern MOISTURE = Pattern.compile("\"moisture_pct\"\\s*:\\s*(\\d+)\\s*(?:,|$)");

    private static int moisture(String sample) {
        var reading = MOISTURE.matcher(sample);
        if (!reading.find()) throw new IllegalStateException("网关没有返回土壤湿度");
        int percent = Integer.parseInt(reading.group(1));
        if (percent > 100) throw new IllegalStateException("网关湿度超出 0 至 100%");
        return percent;
    }

    private static String automaticIrrigation(HttpClient client, String base, int threshold) throws Exception {
        Action connect = new Action("connect");
        Action sample = new Action("sample");
        Action actuatorStatus = new Action("read_actuators");
        String firstReply = post(client, base, "/api/iot/run", new Exercise("e06-18", connect, sample).json());
        var observed = SAMPLE.matcher(firstReply);
        if (!observed.find()) throw new IllegalStateException("无法读取网关的初始采样");
        int initial = moisture(observed.group(1));
        boolean water = initial < threshold;
        // The simulator replays each request from its initial state. Revalidate the input
        // from that replay before publishing the policy outcome.
        Exercise run = water
                ? new Exercise("e06-18", connect, sample, new Action("irrigate"), actuatorStatus,
                               sample, new Action("set_actuator", "irrigation=off"), actuatorStatus)
                : new Exercise("e06-18", connect, sample, actuatorStatus, sample);
        String reply = post(client, base, "/api/iot/run", run.json());
        var samples = SAMPLE.matcher(reply);
        if (!samples.find() || moisture(samples.group(1)) != initial || !samples.find())
            throw new IllegalStateException("模拟回放的湿度输入不一致");
        int finalMoisture = moisture(samples.group(1));
        int expected = water ? Math.min(100, initial + 5) : initial;
        var actuatorFeedback = Pattern.compile("\"actuators\"\\s*:\\s*\\{[^{}]*\"irrigation\"\\s*:\\s*(true|false)")
                .matcher(reply).results().map(match -> match.group(1)).toList();
        if (finalMoisture != expected || !actuatorFeedback.equals(water ? List.of("true", "false") : List.of("false")))
            throw new IllegalStateException("模拟喷灌状态或湿度回读不一致");
        return "{\"threshold_pct\":" + threshold + ",\"before_pct\":" + initial + ",\"after_pct\":" + finalMoisture
                + ",\"irrigated\":" + water + ",\"irrigation_off\":true,\"portal\":" + reply + "}";
    }

    public static void main(String[] args) throws Exception {
        if (args.length == 3 && args[0].equals("uhf-power")) {
            int power = Integer.parseInt(args[1]);
            int threshold = Integer.parseInt(args[2]);
            if (power < 0 || power > 100 || threshold < 1 || threshold > 100)
                throw new IllegalArgumentException("课堂相对功率为 0 至 100%，标签响应阈值为 1 至 100%");
            String tags = power >= threshold ? "[\"TRAINING-01\"]" : "[]";
            System.out.println("{\"simulated\":true,\"relativePowerPercent\":" + power
                    + ",\"minimumPercent\":" + threshold + ",\"tags\":" + tags + "}");
            return;
        }
        if (args.length < 2 || args.length > 4)
            throw new IllegalArgumentException("用法：GatewayLab <本机端口> <用户名> [教学案例] [土壤湿度阈值]");
        String name = args.length >= 3 ? args[2] : "agriculture";
        boolean automatic = name.equals("agriculture-auto");
        var exercise = CASES.get(name);
        if (!automatic && (exercise == null || args.length == 4))
            throw new IllegalArgumentException("教学案例不存在或阈值参数不适用，请查看课程使用说明");
        int threshold = 35;
        if (args.length == 4) {
            try {
                threshold = Integer.parseInt(args[3]);
            } catch (NumberFormatException error) {
                threshold = 0;
            }
            if (threshold < 1 || threshold > 100) {
                System.err.write(("教学阈值必须在 1 至 100%" + System.lineSeparator()).getBytes(StandardCharsets.UTF_8));
                System.exit(2);
                return;
            }
        }
        int port = Integer.parseInt(args[0]);
        if (port < 1 || port > 65535) throw new IllegalArgumentException("端口必须在 1 至 65535 之间");
        String password = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8)).readLine();
        if (password == null || password.isEmpty()) throw new IllegalArgumentException("请从标准输入提供门户密码");
        var localOnly = new ProxySelector() {
            public List<Proxy> select(URI address) { return List.of(Proxy.NO_PROXY); }
            public void connectFailed(URI address, SocketAddress proxy, java.io.IOException error) { }
        };
        var client = HttpClient.newBuilder().cookieHandler(new CookieManager()).proxy(localOnly)
                .connectTimeout(Duration.ofSeconds(4)).build();
        String base = "http://127.0.0.1:" + port;
        post(client, base, "/api/teaching/login",
                "{\"username\":" + quote(args[1]) + ",\"password\":" + quote(password) + "}");
        if (automatic) {
            String record = automaticIrrigation(client, base, threshold);
            System.out.write((record + System.lineSeparator()).getBytes(StandardCharsets.UTF_8));
            return;
        }
        String result = post(client, base, "/api/iot/run", exercise.json());
        System.out.write((result + System.lineSeparator()).getBytes(StandardCharsets.UTF_8));
        if (!result.matches("(?s).*\"complete\"\\s*:\\s*true.*")) System.exit(1);
    }
}

