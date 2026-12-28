import java.awt.BorderLayout;
import java.util.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import javax.swing.JButton;
import javax.swing.JFrame;
import javax.swing.JLabel;
import javax.swing.JPanel;
import javax.swing.JTextField;
import javax.swing.SwingUtilities;
import javax.swing.WindowConstants;

/** Basic classes, files and a producer/consumer experiment. */
public final class JavaBasics {
    interface Sensor {
        String id();
        double reading();
    }

    record Temperature(String id, double celsius) implements Sensor {
        @Override public double reading() { return celsius; }
    }

    static String classify(double celsius) {
        if (!Double.isFinite(celsius) || celsius < -30 || celsius > 80)
            throw new IllegalArgumentException("示例读数不在界限内");
        return celsius >= 30 ? "需要复核" : "课堂范围";
    }

    static List<Sensor> collect() throws Exception {
        var readings = new ArrayBlockingQueue<Sensor>(2);
        var pool = Executors.newFixedThreadPool(2);
        try {
            var send = pool.submit(() -> {
                for (Sensor sample : List.of(new Temperature("A", 26), new Temperature("B", 23),
                        new Temperature("C", 31))) {
                    if (!readings.offer(sample, 2, TimeUnit.SECONDS))
                        throw new IllegalStateException("发送超时");
                }
                return null;
            });
            var receive = pool.submit(() -> {
                List<Sensor> received = new ArrayList<>();
                for (int index = 0; index < 3; index++) {
                    Sensor sample = readings.poll(2, TimeUnit.SECONDS);
                    if (sample == null) throw new IllegalStateException("采集超时");
                    received.add(sample);
                }
                received.sort(Comparator.comparingDouble(Sensor::reading));
                return received;
            });
            send.get(4, TimeUnit.SECONDS);
            return receive.get(4, TimeUnit.SECONDS);
        } finally {
            pool.shutdownNow();
        }
    }

    static void files(Path directory) throws Exception {
        if (!Files.isDirectory(directory)) throw new IllegalArgumentException("请使用已有的课程练习目录");
        Path report = Files.createTempFile(directory, "java-samples-", ".csv");
        var observed = collect();
        var timestamp = Instant.now().atZone(ZoneId.of("Asia/Shanghai"));
        var rows = new ArrayList<String>();
        rows.add("sample,temperature_C,status");
        for (Sensor sample : observed) rows.add(String.format(Locale.ROOT, "%s,%.1f,%s",
                sample.id(), sample.reading(), classify(sample.reading())));
        Files.write(report, rows, StandardCharsets.UTF_8);
        if (!Files.readAllLines(report, StandardCharsets.UTF_8).equals(rows) || Files.size(report) == 0)
            throw new IllegalStateException("回读报告不一致");
        System.out.println("file=" + report.getFileName() + " / time=" + timestamp);
        for (String row : rows) System.out.println(row);
    }

    static void showWindow() {
        var frame = new JFrame("Java 教学传感器检查");
        var panel = new JPanel();
        var entry = new JTextField("26", 7);
        var output = new JLabel("请输入模拟温度（°C）");
        var check = new JButton("检查");
        check.addActionListener(event -> {
            try {
                output.setText(classify(Double.parseDouble(entry.getText())));
            } catch (IllegalArgumentException error) {
                output.setText("请输入 -30 到 80 的模拟温度");
            }
        });
        panel.add(entry);
        panel.add(check);
        frame.add(panel, BorderLayout.NORTH);
        frame.add(output, BorderLayout.SOUTH);
        frame.pack();
        frame.setDefaultCloseOperation(WindowConstants.DISPOSE_ON_CLOSE);
        frame.setVisible(true);
    }


    static void language(int minimum) {
        // A matrix contains values from two instruments at the same instants.
        final short[][] samples = { { 19, 21, 25 }, { 16, 22, 33 } };
        byte accepted = 0;
        long sum = 0;
        char label = 'A';
        boolean hasAlarm = false;
        for (short[] row : samples) {
            int column = 0;
            while (column < row.length) {
                int current = row[column++];
                if (current < minimum) continue;
                if (current >= 30) {
                    if (classify(current).equals("需要复核")) hasAlarm = true;
                }
                accepted++;
                sum += current;
            }
            System.out.println("通道 " + label++ + " 累计接受 " + accepted + " 项");
        }
        if (accepted == 0) throw new IllegalArgumentException("下限过高，无有效采样");
        float average = (float) sum / accepted;
        Integer boxed = (int) accepted;
        String warning = switch (boxed) {
            case 1 -> "单次";
            case 2, 3 -> "少量";
            default -> "多次";
        };
        var summary = new StringBuffer("采样：").append(warning).append("，均值 ").append(average);
        if (hasAlarm && average >= minimum) summary.append("，有待复核读数");
        System.out.println(summary);
    }

    static void fileStreams(Path directory) throws IOException {
        if (!Files.isDirectory(directory)) throw new IOException("请指定已有课堂目录");
        Path sample = Files.createTempFile(directory, "sensor-", ".txt");
        try (var output = new FileOutputStream(sample.toFile())) {
            output.write("温度,23\n".getBytes(StandardCharsets.UTF_8));
        }
        try (var input = new FileInputStream(sample.toFile())) {
            System.out.print(new String(input.readAllBytes(), StandardCharsets.UTF_8));
        }
        try (var writer = new BufferedWriter(new FileWriter(sample.toFile(), StandardCharsets.UTF_8, true))) {
            writer.write("温度,26");
            writer.newLine();
        }
        try (var reader = new BufferedReader(new FileReader(sample.toFile(), StandardCharsets.UTF_8))) {
            var rows = reader.lines().toList();
            if (!rows.equals(List.of("温度,23", "温度,26"))) throw new IOException("字符流回读失败");
            System.out.println(rows);
        }
        try (var files = Files.list(directory)) {
            System.out.println("课堂目录项目数 " + files.count());
        }
        var info = Files.readAttributes(sample, java.nio.file.attribute.BasicFileAttributes.class);
        System.out.println(sample.getFileName() + " 字节数 " + info.size() + " 修改时间 " + info.lastModifiedTime());
        // Only this process's in-memory measurements are deserialized.
        var bytes = new ByteArrayOutputStream();
        try (var archive = new ObjectOutputStream(bytes)) {
            archive.writeObject(new int[] {23, 26});
        }
        try (var archive = new ObjectInputStream(new ByteArrayInputStream(bytes.toByteArray()))) {
            int[] recovered = (int[]) archive.readObject();
            System.out.println("序列化回读 " + Arrays.toString(recovered));
        } catch (ClassNotFoundException e) {
            throw new IOException(e);
        }
    }

    static void collections() {
        var samples = new HashMap<String,Integer>();
        samples.put("通道甲", 25);
        samples.put("通道乙", 21);
        samples.put("通道丙", 33);
        var legacy = new Hashtable<>(samples);
        // HashMap can represent a disconnected channel with null. Hashtable rejects it.
        samples.put("断开", null);
        try {
            legacy.put("断开", null);
        } catch (NullPointerException rejected) {
            System.out.println("Hashtable 不接受空值");
        }
        var byValue = legacy.entrySet().stream().sorted(Map.Entry.comparingByValue()).toList();
        System.out.println("数值顺序 " + byValue);
        var ids = new Vector<>(legacy.keySet());
        var copy = new ArrayList<>(ids);
        ids.clear();
        Collections.sort(copy);
        for (var iterator = copy.iterator(); iterator.hasNext();) {
            String id = iterator.next();
            System.out.println(id + "=" + samples.get(id));
        }
        int[] values = legacy.values().stream().mapToInt(Integer::intValue).toArray();
        Arrays.sort(values);
        int index = Arrays.binarySearch(values, 25);
        System.out.println("25 的索引 " + index + " 极差 " + Math.abs(values[0] - values[values.length - 1]));
        // A weak reference lets the VM reclaim a sample once no strong reference remains.
        var cached = new java.lang.ref.WeakReference<>(ids);
        ids = null;
        System.out.println("缓存可用 " + (cached.get() != null) + "，独立副本长度 " + copy.size());
    }

    static void calendar() {
        Calendar clock = Calendar.getInstance(TimeZone.getTimeZone("Asia/Shanghai"));
        clock.clear();
        clock.set(2026, Calendar.DECEMBER, 24, 9, 30);
        java.util.Date instant = clock.getTime();
        var format = java.text.DateFormat.getDateTimeInstance(
                java.text.DateFormat.SHORT, java.text.DateFormat.MEDIUM, Locale.CHINA);
        for (String zone : List.of("Asia/Shanghai", "UTC")) {
            format.setTimeZone(TimeZone.getTimeZone(zone));
            System.out.println(zone + " " + format.format(instant));
        }
        var localDate = instant.toInstant().atZone(ZoneId.of("Asia/Shanghai")).toLocalDate();
        System.out.println("SQL 日期 " + java.sql.Date.valueOf(localDate));
    }

    // The factory chooses a compatible probe and unit. Conversion is a factory
    // method, while the final template controls measurement order.
    abstract static class Measurement {
        private final String id;
        protected Measurement(String id) { this.id = id; }
        abstract Sensor probe(double raw);
        abstract String unit();
        final String name() { return id; }
        final String measure(double raw) {
            Sensor sample = probe(raw);
            if (!Double.isFinite(sample.reading())) throw new IllegalArgumentException("非有限读数");
            return sample.id() + "=" + sample.reading() + unit();
        }
    }
    static final class Thermometer extends Measurement {
        Thermometer(String id) { super(id); }
        Sensor probe(double raw) { return new Temperature(name(), raw); }
        String unit() { return "°C"; }
    }
    static final class HumidityMeter extends Measurement {
        HumidityMeter(String id) { super(id); }
        Sensor probe(double raw) {
            return new Sensor() {
                public String id() { return name(); }
                public double reading() { return raw; }
            };
        }
        String unit() { return "%RH"; }
    }
    interface InstrumentFactory {
        Measurement temperature(String id);
        Measurement humidity(String id);
    }
    enum Classroom implements InstrumentFactory {
        INSTANCE;
        public Measurement temperature(String id) { return new Thermometer(id); }
        public Measurement humidity(String id) { return new HumidityMeter(id); }
    }
    record Channel(String id, int limit) {
        Channel duplicate(String otherId) { return new Channel(otherId, limit); }
        static class Builder {
            private String id;
            private int limit = 30;
            Builder name(String id) { this.id = id; return this; }
            Builder threshold(int value) { limit = value; return this; }
            Channel build() {
                if (id == null || id.isBlank()) throw new IllegalArgumentException("缺少通道名");
                return new Channel(id, limit);
            }
        }
    }
    interface Operation { void execute(); }
    static class Panel {
        private final List<java.util.function.Consumer<String>> observers = new ArrayList<>();
        void subscribe(java.util.function.Consumer<String> observer) { observers.add(observer); }
        class Read implements Operation {
            final Sensor sensor;
            Read(Sensor sensor) { this.sensor = sensor; }
            public void execute() {
                String value = sensor.id() + " " + sensor.reading();
                for (var consumer : observers) consumer.accept(value);
            }
        }
    }
    record ValidatedSensor(Sensor delegate) implements Sensor {
        public String id() { return delegate.id(); }
        public double reading() {
            double raw = delegate.reading();
            classify(raw);
            return raw;
        }
    }
    static void patterns() {
        Channel one = new Channel.Builder().name("一号温度").threshold(31).build();
        Channel two = one.duplicate("二号温度");
        InstrumentFactory instruments = Classroom.INSTANCE;
        Measurement thermometer = instruments.temperature(one.id());
        System.out.println(thermometer.measure(26));
        System.out.println(instruments.humidity("湿度").measure(38));
        var panel = new Panel();
        panel.subscribe(value -> System.out.println("仪表 " + value));
        panel.subscribe(value -> System.out.println("记录 " + value));
        Sensor original = thermometer.probe(25);
        if (original instanceof Temperature temperature)
            System.out.println("初始值 " + temperature.celsius());
        var queue = new ArrayDeque<Operation>();
        queue.add(panel.new Read(new ValidatedSensor(original)));
        queue.add(panel.new Read(new ValidatedSensor(new Temperature(two.id(), two.limit()))));
        while (!queue.isEmpty()) queue.remove().execute();
        try {
            new ValidatedSensor(new Temperature("异常", 500)).reading();
        } catch (IllegalArgumentException expected) {
            System.out.println("代理拦截 " + expected.getMessage());
        }
    }

    static void jdbc() throws java.sql.SQLException {
        // CachedRowSet is the disconnected part of JDBC. It demonstrates a
        // result set without installing a database or using the school database.
        var schema = new javax.sql.rowset.RowSetMetaDataImpl();
        schema.setColumnCount(2);
        schema.setColumnName(1, "channel");
        schema.setColumnType(1, java.sql.Types.VARCHAR);
        schema.setColumnName(2, "reading");
        schema.setColumnType(2, java.sql.Types.INTEGER);
        try (var rows = javax.sql.rowset.RowSetProvider.newFactory().createCachedRowSet()) {
            rows.setMetaData(schema);
            rows.moveToInsertRow();
            rows.updateString(1, "A");
            rows.updateInt(2, 25);
            rows.insertRow();
            rows.moveToCurrentRow();
            rows.beforeFirst();
            if (!rows.next()) throw new java.sql.SQLException("未找到课堂读数");
            System.out.println("新增 " + rows.getString(1) + "=" + rows.getInt(2));
            rows.updateInt(2, 29);
            rows.updateRow();
            System.out.println("修改 " + rows.getInt(2));
            rows.deleteRow();
            rows.beforeFirst();
            if (rows.next()) throw new java.sql.SQLException("删除后仍有可见记录");
            System.out.println("删除后无可见行");
        }
    }

    public static void main(String[] args) throws Exception {
        if (args.length == 2 && args[0].equals("--streams")) {
            fileStreams(Path.of(args[1]));
            return;
        }
        if (args.length == 2 && args[0].equals("--language")) {
            language(Integer.parseInt(args[1]));
            return;
        }
        if (args.length == 1) {
            switch (args[0]) {
                case "--collections" -> { collections(); return; }
                case "--patterns" -> { patterns(); return; }
                case "--calendar" -> { calendar(); return; }
                case "--jdbc" -> { jdbc(); return; }
            }
        }
        if (args.length == 1 && "--gui".equals(args[0])) {
            SwingUtilities.invokeLater(JavaBasics::showWindow);
            return;
        }
        if (args.length == 2 && "--files".equals(args[0])) {
            files(Path.of(args[1]));
            return;
        }
        if (args.length == 2 && "--check".equals(args[0])) {
            System.out.println(classify(Double.parseDouble(args[1])));
            return;
        }
        throw new IllegalArgumentException("用法：JavaBasics --files <课程练习目录>，--check <读数>，或 --gui");
    }
}
