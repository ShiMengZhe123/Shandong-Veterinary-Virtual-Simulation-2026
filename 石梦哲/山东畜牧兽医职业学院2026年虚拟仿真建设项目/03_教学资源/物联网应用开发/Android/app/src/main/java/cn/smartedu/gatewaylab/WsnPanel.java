package cn.smartedu.gatewaylab;

import android.app.Activity;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.widget.AdapterView;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.Spinner;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.Executor;
import java.util.concurrent.ThreadLocalRandom;
import java.util.function.Consumer;
import java.util.function.Supplier;

final class WsnPanel extends LinearLayout {
    interface PortalLogin {
        PortalClient connect() throws JSONException, IOException;
    }

    private static final String[] MODES = {"定值", "随机", "循环"};
    private static final int SAMPLE_DELAY_MS = 900;
    private final Activity owner;
    private final Executor worker;
    private final DeviceLog log;
    private final Supplier<PortalLogin> login;
    private final Consumer<Boolean> busy;
    private final Runnable sessionExpired;
    private final Handler timer = new Handler(Looper.getMainLooper());
    private final List<Channel> channels = new ArrayList<>();
    private final Spinner sensor;
    private final Spinner mode;
    private final EditText values;
    private final TextView status;
    private final TextView recent;
    private final Button discover;
    private final Button start;
    private final Button stop;
    private final Trend chart;
    private boolean portalBusy;
    private boolean requested;
    private boolean inFlight;
    private boolean active;
    private int generation;
    private int samples;

    WsnPanel(Activity owner, Executor worker, DeviceLog log, Supplier<PortalLogin> login,
             Consumer<Boolean> busy, Runnable sessionExpired) {
        super(owner);
        this.owner = owner;
        this.worker = worker;
        this.log = log;
        this.login = login;
        this.busy = busy;
        this.sessionExpired = sessionExpired;
        setOrientation(VERTICAL);

        label("WSN 教学模拟 · 图表使用门户回读值");
        discover = button("查询 WSN 通道", this::discover);
        sensor = spinner("传感器通道", new String[]{"请先查询通道"});
        mode = spinner("传感器测试模式", MODES);
        values = new EditText(owner);
        values.setSingleLine(true);
        values.setHint("测试数据，例如 62");
        addView(values);
        mode.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override
            public void onItemSelected(AdapterView<?> parent, View row, int position, long id) {
                values.setHint(new String[]{"整数，例如 62", "下限,上限，例如 30,65",
                    "循环序列，例如 48,50,52"}[position]);
            }

            @Override
            public void onNothingSelected(AdapterView<?> parent) {}
        });
        start = button("开始 WSN 采样", this::start);
        stop = button("停止 WSN 采样", this::stop);
        status = label("输入门户账号后查询可用通道。");
        chart = new Trend();
        addView(chart, new LayoutParams(LayoutParams.MATCH_PARENT, dp(164)));
        recent = label("暂无回读值");
        updateControls();
    }

    private TextView label(String text) {
        TextView label = new TextView(owner);
        label.setText(text);
        addView(label);
        return label;
    }

    private Button button(String text, Runnable action) {
        Button button = new Button(owner);
        button.setText(text);
        button.setOnClickListener(view -> action.run());
        addView(button);
        return button;
    }

    private Spinner spinner(String description, String[] items) {
        Spinner spinner = new Spinner(owner, Spinner.MODE_DROPDOWN);
        spinner.setContentDescription(description);
        setItems(spinner, items);
        addView(spinner);
        return spinner;
    }

    private void setItems(Spinner spinner, String[] items) {
        ArrayAdapter<String> adapter = new ArrayAdapter<>(owner, android.R.layout.simple_spinner_item, items);
        adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        spinner.setAdapter(adapter);
    }

    void setPortalBusy(boolean running) {
        portalBusy = running;
        updateControls();
    }

    private void updateControls() {
        discover.setEnabled(!portalBusy);
        sensor.setEnabled(!portalBusy && !channels.isEmpty());
        mode.setEnabled(!portalBusy);
        values.setEnabled(!portalBusy);
        start.setEnabled(!portalBusy && !channels.isEmpty());
        stop.setEnabled(active || requested);
    }

    private void discover() {
        PortalLogin connect;
        try {
            connect = login.get();
        } catch (IllegalArgumentException error) {
            reject("查询 WSN 通道", error.getMessage());
            return;
        }
        channels.clear();
        setItems(sensor, new String[]{"正在查询"});
        busy.accept(true);
        status.setText("正在读取门户的通道、单位及设值范围。");
        worker.execute(() -> {
            List<Channel> discovered = new ArrayList<>();
            try {
                JSONArray reply = connect.connect().sensorChannels();
                for (int index = 0; index < reply.length(); index++) {
                    JSONObject item = reply.getJSONObject(index);
                    discovered.add(new Channel(item.getString("id"), item.getString("label"),
                        item.getString("unit"), item.getInt("minimum"), item.getInt("maximum")));
                }
            } catch (PortalClient.SessionExpiredException expired) {
                owner.runOnUiThread(sessionExpired);
                return;
            } catch (IOException | JSONException error) {
                discovered.clear();
            }
            owner.runOnUiThread(() -> showChannels(discovered));
        });
    }

    private void showChannels(List<Channel> discovered) {
        if (owner.isDestroyed()) return;
        channels.addAll(discovered);
        if (channels.isEmpty()) {
            setItems(sensor, new String[]{"未取得通道"});
            reject("查询 WSN 通道", "请检查门户连接和账号后重试");
        } else {
            String[] labels = new String[channels.size()];
            for (int index = 0; index < labels.length; index++) labels[index] = channels.get(index).display();
            setItems(sensor, labels);
            status.setText("请选择通道和测试模式。");
            log.record("查询 WSN 通道", "成功 · " + channels.size() + " 个通道");
        }
        busy.accept(false);
    }

    private void start() {
        Channel channel = channels.get(sensor.getSelectedItemPosition());
        int selectedMode = mode.getSelectedItemPosition();
        int[] input;
        PortalLogin connect;
        try {
            input = readValues(channel, selectedMode);
            connect = login.get();
        } catch (IllegalArgumentException error) {
            reject("启动 WSN " + MODES[selectedMode], error.getMessage());
            return;
        }
        int run = ++generation;
        samples = 0;
        chart.reset(channel);
        recent.setText("暂无回读值");
        requested = true;
        busy.accept(true);
        status.setText("正在连接 WSN 教学网关。");
        worker.execute(() -> {
            PortalClient client = null;
            try {
                client = connect.connect();
            } catch (IOException | JSONException ignored) {}
            PortalClient connected = client;
            owner.runOnUiThread(() -> {
                if (owner.isDestroyed()) return;
                requested = false;
                if (generation != run || connected == null) {
                    if (generation == run) reject("启动 WSN " + MODES[selectedMode], "门户登录失败，请检查连接和账号");
                    busy.accept(false);
                    return;
                }
                active = true;
                updateControls();
                log.record("启动 WSN " + MODES[selectedMode], "成功 · " + channel.label);
                sample(connected, channel, selectedMode, input, run);
            });
        });
    }

    private int[] readValues(Channel channel, int selectedMode) {
        String[] entries = values.getText().toString().trim().split("[,，]", -1);
        if ((selectedMode == 0 && entries.length != 1) || (selectedMode == 1 && entries.length != 2)
            || (selectedMode == 2 && (entries.length < 2 || entries.length > 24))) {
            throw new IllegalArgumentException("定值需 1 个数，随机需 2 个数，循环需 2 至 24 个数");
        }
        int[] verified = new int[entries.length];
        for (int index = 0; index < entries.length; index++) {
            try {
                verified[index] = Integer.parseInt(entries[index].trim());
            } catch (NumberFormatException error) {
                throw new IllegalArgumentException("请输入逗号分隔的整数");
            }
            if (verified[index] < channel.min || verified[index] > channel.max) {
                throw new IllegalArgumentException("允许范围 " + channel.display());
            }
        }
        if (selectedMode == 1 && verified[0] >= verified[1]) {
            throw new IllegalArgumentException("随机下限必须小于上限");
        }
        return verified;
    }

    private void sample(PortalClient client, Channel channel, int mode, int[] input, int run) {
        if (!active || generation != run) return;
        int sent = mode == 1 ? ThreadLocalRandom.current().nextInt(input[0], input[1] + 1)
            : input[samples % input.length];
        inFlight = true;
        worker.execute(() -> {
            Integer returned = null;
            try {
                JSONObject reply = client.sampleSensor(channel.id, sent);
                if (channel.unit.equals(reply.getString("unit"))) returned = reply.getInt("value");
            } catch (PortalClient.SessionExpiredException expired) {
                owner.runOnUiThread(sessionExpired);
                return;
            } catch (IOException | JSONException ignored) {}
            Integer confirmed = returned;
            owner.runOnUiThread(() -> {
                if (owner.isDestroyed()) return;
                inFlight = false;
                if (generation != run) {
                    busy.accept(false);
                    return;
                }
                if (confirmed == null) {
                    active = false;
                    reject("WSN " + MODES[mode] + " 回读", "门户未确认采样，已停止");
                    busy.accept(false);
                    return;
                }
                samples++;
                chart.add(confirmed);
                status.setText("采样中 · " + MODES[mode] + " · " + samples + " 条");
                recent.setText("门户回读（" + channel.unit + "） " + chart.recent());
                log.record("WSN " + MODES[mode] + " 回读", "成功 · " + channel.label + " " + confirmed + " " + channel.unit);
                timer.postDelayed(() -> sample(client, channel, mode, input, run), SAMPLE_DELAY_MS);
            });
        });
    }

    private void reject(String operation, String reason) {
        status.setText("拒绝 · " + reason);
        log.record(operation, "拒绝 · " + reason);
    }

    void stop() {
        if (!active && !requested) return;
        generation++;
        active = false;
        timer.removeCallbacksAndMessages(null);
        status.setText("已停止 · " + samples + " 条");
        log.record("停止 WSN 采样", "成功 · " + samples + " 条");
        boolean waiting = requested || inFlight;
        requested = false;
        busy.accept(waiting);
    }

    private int dp(int size) {
        return Math.round(size * getResources().getDisplayMetrics().density);
    }

    private static final class Channel {
        final String id, label, unit;
        final int min, max;

        Channel(String id, String label, String unit, int min, int max) {
            this.id = id;
            this.label = label;
            this.unit = unit;
            this.min = min;
            this.max = max;
        }

        String display() {
            return label + "（" + min + " 至 " + max + " " + unit + "）";
        }
    }

    private final class Trend extends View {
        private static final int POINT_LIMIT = 30;
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final List<Integer> points = new ArrayList<>();
        private Channel channel;

        Trend() {
            super(owner);
            setBackgroundColor(Color.rgb(241, 246, 250));
            setContentDescription("WSN 门户回读趋势图");
        }

        void reset(Channel current) {
            channel = current;
            points.clear();
            invalidate();
        }

        void add(int value) {
            if (points.size() == POINT_LIMIT) points.remove(0);
            points.add(value);
            invalidate();
        }

        List<Integer> recent() {
            return points.subList(Math.max(0, points.size() - 12), points.size());
        }

        @Override
        protected void onDraw(Canvas canvas) {
            super.onDraw(canvas);
            if (channel == null) return;
            float left = dp(53), right = getWidth() - dp(12);
            float top = dp(17), bottom = getHeight() - dp(23);
            paint.setColor(Color.rgb(58, 78, 94));
            paint.setStrokeWidth(dp(1));
            canvas.drawLine(left, top, left, bottom, paint);
            canvas.drawLine(left, bottom, right, bottom, paint);
            paint.setTextSize(dp(12));
            canvas.drawText(channel.max + "", dp(6), top + dp(4), paint);
            canvas.drawText(channel.min + "", dp(6), bottom + dp(4), paint);
            canvas.drawText(channel.unit, dp(6), (top + bottom) / 2, paint);
            canvas.drawText("近 " + POINT_LIMIT + " 点 · 采样顺序", left, bottom + dp(16), paint);
            paint.setColor(Color.rgb(0, 111, 126));
            paint.setStrokeWidth(dp(2));
            float prevX = 0, prevY = 0;
            for (int index = 0; index < points.size(); index++) {
                float x = left + index * (right - left) / Math.max(1, points.size() - 1);
                float fraction = (points.get(index) - channel.min) / (float) Math.max(1, channel.max - channel.min);
                float y = bottom - fraction * (bottom - top);
                if (index > 0) canvas.drawLine(prevX, prevY, x, y, paint);
                canvas.drawCircle(x, y, dp(3), paint);
                prevX = x;
                prevY = y;
            }
        }
    }
}
