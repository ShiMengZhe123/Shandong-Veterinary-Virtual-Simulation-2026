package cn.smartedu.gatewaylab;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.text.InputFilter;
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
import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.Executor;
import java.util.function.Consumer;
import java.util.function.Supplier;

final class RfidEditor extends LinearLayout {
    private static final int INK = Color.rgb(20, 49, 48);
    private static final int ACCENT = Color.rgb(20, 83, 78);
    private static final int SURFACE = Color.rgb(239, 246, 244);
    private static final int RULE = Color.rgb(195, 214, 209);
    private static final int MAX_MUTATIONS = 85;
    private static final String[] FORMATS = {"文本（UTF-8）", "十六进制（UTF-8）"};

    private final Activity owner;
    private final Executor worker;
    private final DeviceLog log;
    private final Supplier<WsnPanel.PortalLogin> login;
    private final Consumer<Boolean> portalBusy;
    private final Runnable sessionExpired;
    private final List<JSONObject> mutations = new ArrayList<>();
    private final List<Button> cells = new ArrayList<>();
    private final Spinner protocol;
    private final Spinner format;
    private final LinearLayout addressing;
    private final TextView profile;
    private final TextView region;
    private final TextView report;
    private final TextView status;
    private final TextView comparison;
    private final EditText input;
    private final Button load;
    private final Button read;
    private final Button write;
    private final Button authorize;
    private final Button lock;
    private final Button attributes;
    private final Button reset;

    private RfidLesson lesson = RfidLesson.LF;
    private int selected = 0;
    private int blockBytes;
    private int generation;
    private Block[] blocks;
    private boolean[] allocated;
    private boolean connected;
    private boolean authorized;
    private boolean externalBusy;
    private boolean pending;
    private JSONObject currentAttributes;
    private boolean afiLocked;
    private boolean dsfidLocked;

    private record Block(String text, boolean locked) {}
    private record Reply(JSONObject structure, JSONArray events) {}

    RfidEditor(Activity owner, Executor worker, DeviceLog log, Supplier<WsnPanel.PortalLogin> login,
               Consumer<Boolean> portalBusy, Runnable sessionExpired) {
        super(owner);
        this.owner = owner;
        this.worker = worker;
        this.log = log;
        this.login = login;
        this.portalBusy = portalBusy;
        this.sessionExpired = sessionExpired;
        setOrientation(VERTICAL);

        TextView heading = label(this, "标签连接与存储");
        heading.setTextSize(17);
        heading.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        label(this, "教学模拟 · 实体设备未连接").setTextColor(ACCENT);
        String[] names = new String[RfidLesson.values().length];
        for (int index = 0; index < names.length; index++) names[index] = RfidLesson.values()[index].title;
        protocol = spinner(this, "教学标签协议", names);
        profile = label(this, "");
        action(this, "查看规格参考", () -> new AlertDialog.Builder(owner)
            .setTitle("规格参考 · 待核对采购实物").setMessage(lesson.referenceExample())
            .setPositiveButton("关闭", null).show());
        load = action(this, "读取标签结构", this::load);
        status = label(this, "");
        status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);

        LinearLayout storage = panel();
        addView(storage);
        region = label(storage, "请选择协议并读取标签结构。");
        region.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        addressing = new LinearLayout(owner);
        addressing.setOrientation(VERTICAL);
        storage.addView(addressing);
        report = label(storage, "");
        report.setTextIsSelectable(true);
        report.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);

        format = spinner(this, "写入数据格式", FORMATS);
        input = new EditText(owner);
        input.setSingleLine(true);
        input.setHint("输入教学数据");
        input.setTextColor(INK);
        input.setFilters(new InputFilter[]{new InputFilter.LengthFilter(30)});
        input.setSaveEnabled(false);
        addView(input);

        LinearLayout primary = row();
        addView(primary);
        read = action(primary, "读取数据块", this::read);
        write = action(primary, "写入并回读", this::write);
        LinearLayout security = row();
        addView(security);
        authorize = action(security, "教学授权", this::authorize);
        lock = action(security, "锁定当前块", this::confirmLock);
        attributes = action(this, "设置 AFI / DSFID", this::attributes);
        comparison = label(this, "");
        comparison.setTextIsSelectable(true);
        reset = action(this, "重置当前模拟标签", this::clear);
        protocol.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> parent, View view, int position, long id) {
                RfidLesson chosen = RfidLesson.values()[position];
                if (chosen != lesson) {
                    lesson = chosen;
                    clear();
                }
            }

            @Override public void onNothingSelected(AdapterView<?> parent) {}
        });
        clear();
    }

    void clear() {
        generation++;
        pending = false;
        connected = false;
        authorized = false;
        selected = 0;
        blockBytes = 0;
        blocks = null;
        allocated = null;
        currentAttributes = null;
        afiLocked = false;
        dsfidLocked = false;
        cells.clear();
        mutations.clear();
        addressing.removeAllViews();
        status.setText("请选择「读取标签结构」连接当前教学场景。");
        region.setText("等待读取门户存储结构");
        report.setText("");
        comparison.setText("");
        profile.setText(lesson.physicalScope());
        report.setVisibility(GONE);
        comparison.setVisibility(GONE);
        input.setText("");
        updateControls();
    }

    void setPortalBusy(boolean busy) {
        externalBusy = busy;
        updateControls();
    }

    private void updateControls() {
        boolean locked = pending || externalBusy;
        protocol.setEnabled(!locked);
        load.setEnabled(!locked);
        reset.setEnabled(!locked && connected);
        for (Button cell : cells) cell.setEnabled(!locked);
        boolean active = lesson == RfidLesson.ACTIVE;
        read.setEnabled(!locked && connected);
        write.setEnabled(!locked && connected);
        format.setVisibility(active ? GONE : VISIBLE);
        format.setEnabled(!locked && connected);
        input.setEnabled(!locked && connected);
        input.setHint(active ? "广播间隔（100–10000 ms）" : "本块课堂数据（最多 " + (blockBytes == 0 ? 8 : blockBytes) + " 字节）");
        read.setText(active ? "读取广播配置" : "读取数据块");
        write.setText(active ? "保存并回读间隔" : "写入并回读");
        authorize.setVisibility(lesson == RfidLesson.HF_A ? VISIBLE : GONE);
        authorize.setEnabled(!locked && connected && !authorized);
        lock.setVisibility(lesson == RfidLesson.HF_V ? VISIBLE : GONE);
        lock.setEnabled(!locked && connected && blocks != null && (blocks[selected] == null || !blocks[selected].locked()));
        attributes.setVisibility(lesson == RfidLesson.HF_V ? VISIBLE : GONE);
        attributes.setEnabled(!locked && connected);
    }

    private void load() {
        submit("读取标签结构", new JSONArray(), true);
    }

    private void read() {
        try {
            JSONArray commands = new JSONArray().put(command(lesson == RfidLesson.ACTIVE ? "read_tag_config" : "read", null, selected));
            submit("读取" + (lesson == RfidLesson.ACTIVE ? "广播配置" : "数据块"), commands, false);
        } catch (JSONException exception) {
            reject(exception.getMessage());
        }
    }

    private void write() {
        try {
            String value = input.getText().toString();
            JSONArray commands = new JSONArray();
            if (lesson == RfidLesson.ACTIVE) {
                if (!value.trim().matches("[0-9]{1,5}")) throw new IllegalArgumentException("请输入 100 至 10000 的整数间隔。");
                int interval = Integer.parseInt(value.trim());
                if (interval < 100 || interval > 10000) throw new IllegalArgumentException("请输入 100 至 10000 的整数间隔。");
                commands.put(command("read_tag_config", null, -1)).put(command("set_tag_config", Integer.toString(interval), -1))
                    .put(command("read_tag_config", null, -1));
            } else {
                if (format.getSelectedItemPosition() == 1) value = decodeHex(value);
                if (value.isEmpty() || value.getBytes(StandardCharsets.UTF_8).length > blockBytes)
                    throw new IllegalArgumentException("请输入 1 至 " + blockBytes + " 字节的课堂数据。");
                commands.put(command("read", null, selected)).put(command("write", value, selected))
                    .put(command("read", null, selected));
            }
            submit("写入并回读", commands, false);
        } catch (CharacterCodingException exception) {
            reject("当前模拟块只接受有效 UTF-8 字节序列。");
        } catch (JSONException | IllegalArgumentException exception) {
            reject(exception.getMessage());
        }
    }

    private void authorize() {
        simple("教学授权", "authorize", "demo", -1);
    }

    private void confirmLock() {
        new AlertDialog.Builder(owner).setTitle("锁定本轮模拟块")
            .setMessage("锁定块 " + selected + " 后，本轮再写入将由门户拒绝。")
            .setNegativeButton("取消", null)
            .setPositiveButton("确认锁定", (dialog, which) -> simple("锁定当前块", "lock", null, selected))
            .show();
    }

    private void attributes() {
        String[] options = {"设置 AFI", "设置 DSFID", "锁定 AFI", "锁定 DSFID"};
        new AlertDialog.Builder(owner).setTitle("ISO/IEC 15693 教学属性").setItems(options, (dialog, which) -> {
            String operation = which % 2 == 0 ? "afi" : "dsfid";
            if (which >= 2) {
                new AlertDialog.Builder(owner).setMessage(options[which] + " 将在本轮模拟操作中生效。")
                    .setNegativeButton("取消", null)
                    .setPositiveButton("确认锁定", (confirm, choice) -> simple(options[which], "lock_" + operation, null, -1))
                    .show();
            } else {
                EditText value = new EditText(owner);
                value.setInputType(android.text.InputType.TYPE_CLASS_NUMBER);
                value.setHint("十进制 0–255");
                new AlertDialog.Builder(owner).setTitle(options[which]).setView(value)
                    .setNegativeButton("取消", null)
                    .setPositiveButton("写入并回读", (confirm, choice) -> {
                        String text = value.getText().toString();
                        if (!text.matches("[0-9]{1,3}") || Integer.parseInt(text) > 255) {
                            reject("请输入 0 至 255 的十进制整数。");
                            return;
                        }
                        simple(options[which], operation, text, -1);
                    }).show();
            }
        }).setNegativeButton("取消", null).show();
    }

    private void simple(String label, String operation, String value, int block) {
        try {
            JSONArray commands = new JSONArray().put(command(operation, value, block));
            if (lesson == RfidLesson.HF_V && block == -1)
                commands.put(command("system_info", null, -1));
            submit(label, commands, false);
        } catch (JSONException exception) {
            reject(exception.getMessage());
        }
    }

    private void submit(String action, JSONArray tail, boolean refresh) {
        if (pending || externalBusy) return;
        if (mutations.size() >= MAX_MUTATIONS && !refresh) {
            reject("本轮操作已达回放上限，请重置模拟标签后继续。");
            return;
        }
        WsnPanel.PortalLogin connection;
        try {
            connection = login.get();
        } catch (IllegalArgumentException exception) {
            reject(exception.getMessage());
            return;
        }
        RfidLesson chosen = lesson;
        int ticket = ++generation;
        List<JSONObject> history = new ArrayList<>(mutations);
        pending = true;
        updateControls();
        portalBusy.accept(true);
        status.setText("正在等待教学门户确认。");
        worker.execute(() -> {
            Reply reply = null;
            Exception failure = null;
            try {
                reply = request(connection.connect(), chosen, history, tail, refresh);
            } catch (IOException | JSONException | IllegalArgumentException exception) {
                failure = exception;
            }
            Reply result = reply;
            Exception error = failure;
            owner.runOnUiThread(() -> {
                if (owner.isDestroyed() || ticket != generation) return;
                pending = false;
                portalBusy.accept(false);
                if (error != null) {
                    reject(error.getMessage());
                    if (error instanceof PortalClient.SessionExpiredException) sessionExpired.run();
                    return;
                }
                try {
                    applyResult(action, tail, result, refresh);
                } catch (JSONException exception) {
                    reject("无法核对门户响应：" + exception.getMessage());
                }
                updateControls();
            });
        });
    }

    private Reply request(PortalClient client, RfidLesson chosen, List<JSONObject> history,
                          JSONArray tail, boolean refresh) throws JSONException, IOException {
        JSONArray actions = new JSONArray();
        if (chosen == RfidLesson.HF_V) actions.put(command("open", null, -1));
        if (chosen == RfidLesson.UHF) {
            actions.put(command("inventory", null, -1));
            actions.put(command("select", "TRAINING-01", -1));
        }
        JSONObject detachedStructure = null;
        if (refresh && chosen != RfidLesson.ACTIVE) {
            String operation = chosen == RfidLesson.HF_V ? "system_info" : "layout";
            if (!chosen.structureExperiment().equals(chosen.editorExperiment())) {
                // The layout-only lessons expose the model metadata without enabling writes.
                JSONArray check = new JSONArray().put(command("layout", null, -1));
                JSONArray events = verifiedEvents(client.rfidReplay(chosen.structureExperiment(), check), chosen, check);
                JSONObject event = events.getJSONObject(0);
                if (!event.getBoolean("ok")) throw new IOException(event.getJSONObject("result").getString("error"));
                detachedStructure = event.getJSONObject("result");
            } else {
                tail.put(command(operation, null, -1));
            }
        }
        if (refresh && chosen == RfidLesson.ACTIVE) tail.put(command("read_tag_config", null, -1));
        for (JSONObject entry : history) actions.put(entry);
        int start = actions.length();
        if (tail.length() == 0) return new Reply(detachedStructure, new JSONArray());
        for (int index = 0; index < tail.length(); index++) actions.put(tail.getJSONObject(index));
        JSONArray full = verifiedEvents(client.rfidReplay(chosen.editorExperiment(), actions), chosen, actions);
        for (int index = 0; index < start; index++) {
            JSONObject event = full.getJSONObject(index);
            if (!event.getBoolean("ok")) throw new IOException("门户未能恢复本轮课堂操作。请重置该模拟标签。");
        }
        JSONArray latest = new JSONArray();
        for (int index = start; index < full.length(); index++) latest.put(full.getJSONObject(index));
        return new Reply(detachedStructure, latest);
    }

    private static JSONArray verifiedEvents(JSONObject response, RfidLesson chosen, JSONArray sent) throws JSONException {
        if (!chosen.protocol().equals(response.getString("protocol"))) throw new JSONException("教学协议不匹配");
        JSONArray events = response.getJSONArray("events");
        if (events.length() != sent.length()) throw new JSONException("部分操作缺少门户回执");
        for (int index = 0; index < events.length(); index++) {
            if (!sent.getJSONObject(index).getString("op").equals(events.getJSONObject(index).getString("operation")))
                throw new JSONException("门户操作顺序不匹配");
        }
        return events;
    }

    private void applyResult(String action, JSONArray commands, Reply reply, boolean refresh) throws JSONException {
        JSONObject structure = reply.structure();
        JSONObject firstRead = null;
        JSONObject lastRead = null;
        String refusal = null;
        boolean changeSucceeded = false;
        for (int index = 0; index < reply.events().length(); index++) {
            JSONObject event = reply.events().getJSONObject(index);
            JSONObject data = event.getJSONObject("result");
            String operation = event.getString("operation");
            if (!event.getBoolean("ok")) {
                refusal = data.getString("error") + "（" + data.getString("code") + "）";
                continue;
            }
            switch (operation) {
                case "layout", "system_info" -> structure = data;
                case "authorize" -> authorized = data.getBoolean("authorized");
                case "read", "read_tag_config" -> {
                    if (firstRead == null) firstRead = data;
                    lastRead = data;
                    if (operation.equals("read")) storeBlock(data);
                    else currentAttributes = data;
                }
                case "write", "lock" -> storeBlock(data);
            }
            switch (operation) {
                case "lock_afi" -> afiLocked = data.getBoolean("locked");
                case "lock_dsfid" -> dsfidLocked = data.getBoolean("locked");
            }
            switch (operation) {
                case "authorize", "write", "lock", "set_tag_config", "afi", "dsfid", "lock_afi", "lock_dsfid" -> {
                    mutations.add(commands.getJSONObject(index));
                    changeSucceeded = true;
                }
            }
        }
        if (structure != null) applyStructure(structure);
        if (refresh) connected = refusal == null && (structure != null || lesson == RfidLesson.ACTIVE && currentAttributes != null);
        if (changeSucceeded && lastRead != null && firstRead != null && firstRead != lastRead) {
            String previous = firstRead.optString(lesson == RfidLesson.ACTIVE ? "broadcast_ms" : "data");
            String current = lastRead.optString(lesson == RfidLesson.ACTIVE ? "broadcast_ms" : "data");
            comparison.setText(lesson == RfidLesson.ACTIVE ? "门户写前回读 " + previous + " ms → 写后回读 " + current + " ms"
                : "门户写前回读 " + present(previous) + "\n门户写后回读 " + present(current));
            comparison.setVisibility(VISIBLE);
        } else {
            comparison.setText("");
            comparison.setVisibility(GONE);
        }
        refreshCellLabels();
        renderDetails();
        String result = refusal == null ? "成功 · 教学门户已确认" : "拒绝 · " + refusal;
        status.setText(result);
        log.record("RFID / " + lesson.title + " / " + action, result);
    }

    private void applyStructure(JSONObject structure) throws JSONException {
        if (!structure.getBoolean("teaching_format")) throw new JSONException("回执未声明为教学格式");
        int size = structure.getInt("data_blocks");
        int bytes = structure.getInt("block_bytes");
        if (size < 1 || size > 32 || bytes < 1 || bytes > 32) throw new JSONException("教学块布局超出范围");
        if (blocks == null || blocks.length != size || blockBytes != bytes) blocks = new Block[size];
        allocated = new boolean[size];
        JSONArray occupancy = structure.getJSONArray("allocated");
        for (int index = 0; index < occupancy.length(); index++) {
            int address = occupancy.getInt(index);
            if (address >= 0 && address < size) allocated[address] = true;
        }
        for (int index = 0; index < blocks.length; index++) {
            if (blocks[index] != null) allocated[index] = !blocks[index].text().isEmpty();
        }
        selected = Math.min(selected, size - 1);
        blockBytes = bytes;
        currentAttributes = structure;
        String area = "教学数据区";
        JSONArray regions = structure.optJSONArray("regions");
        if (regions != null && regions.length() > 1) area = regions.getString(0) + " / " + regions.getString(1);
        region.setText(area + " · " + size + " 块 × " + blockBytes + " 字节");
        if (cells.size() != size) drawCells();
    }

    private void drawCells() {
        cells.clear();
        addressing.removeAllViews();
        LinearLayout line = null;
        for (int index = 0; index < blocks.length; index++) {
            if (index % 4 == 0) {
                line = row();
                addressing.addView(line);
            }
            int address = index;
            Button item = action(line, "", () -> {
                selected = address;
                comparison.setVisibility(GONE);
                refreshCellLabels();
                renderDetails();
            });
            cells.add(item);
        }
    }

    private void refreshCellLabels() {
        for (int index = 0; index < cells.size(); index++) {
            Button cell = cells.get(index);
            Block value = blocks[index];
            String state = value != null && value.locked() ? "已锁定" : allocated[index] ? "有数据" : "空";
            cell.setText(address(index) + "\n" + state);
            cell.setContentDescription("数据块 " + index + " " + state);
            cell.setSelected(index == selected);
            cell.setBackgroundTintList(ColorStateList.valueOf(index == selected ? ACCENT : SURFACE));
            cell.setTextColor(index == selected ? Color.WHITE : INK);
        }
    }

    private void storeBlock(JSONObject data) throws JSONException {
        int address = data.getInt("block");
        if (blocks == null || address < 0 || address >= blocks.length) throw new JSONException("返回的块地址不在教学布局内");
        String value = data.getString("data");
        if (value.getBytes(StandardCharsets.UTF_8).length > blockBytes) throw new JSONException("教学块内容与布局不匹配");
        blocks[address] = new Block(value, data.getBoolean("locked"));
        allocated[address] = !value.isEmpty();
    }

    private void renderDetails() {
        if (!connected) return;
        report.setVisibility(VISIBLE);
        if (lesson == RfidLesson.ACTIVE) {
            region.setText("教学广播配置区");
            report.setText("标签 " + currentAttributes.optString("tag") + "\n广播间隔 " + currentAttributes.optInt("broadcast_ms") + " ms");
            return;
        }
        StringBuilder line = new StringBuilder("块 ").append(selected).append(" · 地址 ").append(address(selected));
        if (lesson == RfidLesson.HF_A) line.append("\n授权 ").append(authorized ? "已授权" : "未授权");
        if (lesson == RfidLesson.HF_V) {
            int afi = currentAttributes.optInt("afi");
            int dsfid = currentAttributes.optInt("dsfid");
            line.append("\nAFI ").append(address(afi)).append(afiLocked ? " 已锁定" : " 可写");
            line.append("   DSFID ").append(address(dsfid)).append(dsfidLocked ? " 已锁定" : " 可写");
        }
        if (lesson == RfidLesson.UHF) line.append("\n教学标签 ").append(currentAttributes.optString("selected"));
        Block block = blocks[selected];
        if (block != null) {
            line.append("\n状态 ").append(block.locked() ? "已锁定" : lesson == RfidLesson.LF ? "只读" : "未锁定");
            line.append("\n十六进制 ").append(present(hex(block.text())));
            line.append("\nASCII ").append(present(ascii(block.text())));
            line.append("\n文本 ").append(present(block.text()));
        } else {
            line.append("\n请选择「读取数据块」取得实际回执。");
        }
        report.setText(line);
        updateControls();
    }

    private void reject(String reason) {
        String message = reason == null ? "操作未确认" : reason;
        status.setText("拒绝 · " + message);
        log.record("RFID / " + lesson.title, "拒绝 · " + message);
    }

    private static JSONObject command(String operation, String value, int block) throws JSONException {
        JSONObject result = new JSONObject().put("op", operation);
        if (value != null) result.put("value", value);
        if (block >= 0) result.put("block", block);
        return result;
    }

    private static String address(int n) {
        return String.format(Locale.ROOT, "0x%02X", n);
    }

    private static String present(String value) {
        return value.isEmpty() ? "（空）" : value;
    }

    private static String hex(String text) {
        StringBuilder output = new StringBuilder();
        for (byte value : text.getBytes(StandardCharsets.UTF_8)) {
            if (output.length() > 0) output.append(' ');
            output.append(String.format(Locale.ROOT, "%02X", value & 0xff));
        }
        return output.toString();
    }

    private static String ascii(String text) {
        StringBuilder result = new StringBuilder();
        for (byte part : text.getBytes(StandardCharsets.UTF_8)) {
            int value = part & 0xff;
            result.append(value >= 32 && value <= 126 ? (char) value : '·');
        }
        return result.toString();
    }

    private static String decodeHex(String text) throws CharacterCodingException {
        String normalized = text.replaceAll("\\s+", "");
        if (!normalized.matches("(?i)(?:[0-9a-f]{2})+"))
            throw new IllegalArgumentException("十六进制须成对，例如 41 42。");
        byte[] data = new byte[normalized.length() / 2];
        for (int index = 0; index < data.length; index++)
            data[index] = (byte) Integer.parseInt(normalized.substring(2 * index, 2 * index + 2), 16);
        return StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(data)).toString();
    }

    private TextView label(LinearLayout parent, String text) {
        TextView view = new TextView(owner);
        view.setText(text);
        view.setTextSize(15);
        view.setTextColor(INK);
        view.setPadding(dp(4), dp(4), dp(4), dp(5));
        parent.addView(view);
        return view;
    }

    private Spinner spinner(LinearLayout parent, String description, String[] entries) {
        Spinner view = new Spinner(owner, Spinner.MODE_DROPDOWN);
        view.setContentDescription(description);
        ArrayAdapter<String> adapter = new ArrayAdapter<>(owner, android.R.layout.simple_spinner_item, entries);
        adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        view.setAdapter(adapter);
        view.setMinimumHeight(dp(48));
        parent.addView(view);
        return view;
    }

    private Button action(LinearLayout parent, String title, Runnable handler) {
        Button button = new Button(owner);
        button.setText(title);
        button.setAllCaps(false);
        button.setTextSize(13);
        button.setTextColor(INK);
        button.setBackgroundTintList(ColorStateList.valueOf(SURFACE));
        button.setMinHeight(dp(48));
        button.setOnClickListener(view -> handler.run());
        if (parent.getOrientation() == HORIZONTAL) parent.addView(button, new LayoutParams(0, LayoutParams.WRAP_CONTENT, 1));
        else parent.addView(button, new LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT));
        return button;
    }

    private LinearLayout panel() {
        LinearLayout panel = new LinearLayout(owner);
        panel.setOrientation(VERTICAL);
        panel.setPadding(dp(12), dp(10), dp(12), dp(10));
        GradientDrawable background = new GradientDrawable();
        background.setColor(Color.WHITE);
        background.setCornerRadius(dp(14));
        background.setStroke(dp(1), RULE);
        panel.setBackground(background);
        return panel;
    }

    private LinearLayout row() {
        LinearLayout line = new LinearLayout(owner);
        line.setOrientation(HORIZONTAL);
        return line;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}

