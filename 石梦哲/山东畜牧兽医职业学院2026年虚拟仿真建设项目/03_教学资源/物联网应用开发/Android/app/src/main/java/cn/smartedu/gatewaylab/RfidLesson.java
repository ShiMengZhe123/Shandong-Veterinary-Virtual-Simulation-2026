package cn.smartedu.gatewaylab;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

enum RfidLesson {
    LF("125 kHz · 低频只读", "125K", "e01-02", "芯片型号及出厂标识区、物理容量未核定。"),
    HF_A("ISO/IEC 14443 · 高频", "14443", "e02-02 / e02-03",
        "扇区、控制块与密钥结构须按具体卡型核定。"),
    HF_V("ISO/IEC 15693 · 高频", "15693", "e03-13 / e03-10",
        "芯片型号、物理容量与射频报文须按实物核定。"),
    UHF("ISO/IEC 18000-6C · 超高频", "18000-6C", "e04-02 / e04-05",
        "保留区、标签标识区及真实存储银行地址未建模。"),
    ACTIVE("2.4 GHz · 有源标签", "2.4G", "e05-06",
        "数据块划分、字节容量和厂商协议未建模。");

    final String title;
    private final String protocol;
    private final String experiments;
    private final String scope;

    RfidLesson(String title, String protocol, String experiments, String scope) {
        this.title = title;
        this.protocol = protocol;
        this.experiments = experiments;
        this.scope = scope;
    }

    String protocol() {
        return protocol;
    }

    String editorExperiment() {
        return switch (this) {
            case LF -> "e01-02";
            case HF_A -> "e02-03";
            case HF_V -> "e03-10";
            case UHF -> "e04-05";
            case ACTIVE -> "e05-06";
        };
    }

    String structureExperiment() {
        return switch (this) {
            case HF_A -> "e02-02";
            case UHF -> "e04-02";
            default -> editorExperiment();
        };
    }

    String physicalScope() {
        return scope;
    }

    String referenceExample() {
        return switch (this) {
            case LF -> "EM Microelectronic EM4200 的识别存储为工厂编程的只读 ROM。"
                + "采购文件仅列 EM、TK 及兼容卡类，交付芯片型号待核。";
            case HF_A -> "NXP Classic EV1 1K 按扇区和块组织。Ultralight EV1 按页组织。"
                + "采购文件提到 Type A 读写及 A/B 仿真，不能由 Type A 推定卡型或访问规则。";
            case HF_V -> "NXP ICODE SLIX2 示例包含 UID、AFI、DSFID、用户区与块锁。"
                + "该型号有 79 个 4 字节用户块。实际采购标签容量以其型号资料为准。";
            case UHF -> "GS1 Gen2 逻辑存储区分为 Reserved、EPC、TID 和 User。"
                + "本课仅连接教学识别码及模拟用户区，标签实际数据区与访问规则按型号确认。";
            case ACTIVE -> "同一频段可有不同空口协议。GAO 127005 示例使用厂商协议。"
                + "实际采购的 ISO/IEC 18000-4 模式、广播包与数据区需供应方确认。";
        };
    }

    List<String> describe(JSONObject response) throws JSONException {
        JSONObject layout = response.getJSONObject("layout");
        JSONObject practice = response.optJSONObject("practice");
        if (!protocol.equals(layout.getString("protocol")) ||
            (practice != null && !protocol.equals(practice.getString("protocol")))) {
            throw new JSONException("门户返回的标签协议不匹配");
        }
        List<String> lines = new ArrayList<>();
        lines.add("门户仿真回读 · " + experiments);
        if (this == ACTIVE) {
            JSONObject initial = outcome(layout, "read_tag_config", 0, true);
            JSONObject confirmed = outcome(layout, "read_tag_config", 1, true);
            lines.add("教学标签 " + confirmed.getString("tag"));
            lines.add("广播间隔 " + initial.getInt("broadcast_ms") + " → " + confirmed.getInt("broadcast_ms") + " ms");
        } else {
            JSONObject structure = outcome(layout, this == HF_V ? "system_info" : "layout", 0, true);
            int count = structure.getInt("data_blocks");
            lines.add("教学数据区 " + count + " 块，每块 " + structure.getInt("block_bytes") + " 字节");
            JSONArray occupied = structure.getJSONArray("allocated");
            for (int block = 0; block < count; block++) {
                boolean allocated = false;
                for (int index = 0; index < occupied.length(); index++) {
                    allocated |= occupied.getInt(index) == block;
                }
                lines.add("块 " + block + " · " + (allocated ? "已分配" : "未分配"));
            }
            addBehavior(lines, layout, practice, structure);
        }
        lines.add(scope);
        return lines;
    }

    private void addBehavior(List<String> lines, JSONObject layout, JSONObject practice,
                             JSONObject structure) throws JSONException {
        switch (this) {
            case LF -> {
                JSONObject read = outcome(layout, "read", 0, true);
                lines.add("只读回读 · 块 " + read.getInt("block") + " · " + read.getString("data"));
                lines.add("写入拒绝 · " + outcome(layout, "write", 0, false).getString("code"));
            }
            case HF_A -> {
                lines.add("未授权读取拒绝 · " + outcome(practice, "read", 0, false).getString("code"));
                if (!outcome(practice, "authorize", 0, true).getBoolean("authorized"))
                    throw new JSONException("门户未确认教学授权");
                addRead(lines, outcome(practice, "read", 1, true));
            }
            case HF_V -> {
                lines.add("AFI " + structure.getInt("afi") + " · DSFID " + structure.getInt("dsfid"));
                JSONObject locked = outcome(practice, "security", 0, true);
                lines.add("块 " + locked.getInt("block") + " · " + (locked.getBoolean("locked") ? "已锁定" : "可写")
                    + " · " + locked.getString("data"));
                lines.add("锁定后写入拒绝 · " + outcome(practice, "write", 1, false).getString("code"));
            }
            case UHF -> {
                JSONArray zones = structure.getJSONArray("regions");
                for (int index = 0; index < zones.length(); index++) lines.add(zones.getString(index));
                lines.add("已选标签 " + outcome(practice, "select", 0, true).getString("selected"));
                addRead(lines, outcome(practice, "read", 0, true));
            }
            case ACTIVE -> throw new JSONException("有源标签使用独立配置结果");
        }
    }

    private static void addRead(List<String> lines, JSONObject reading) throws JSONException {
        lines.add("写入后回读 · 块 " + reading.getInt("block") + " · " + reading.getString("data"));
    }

    private static JSONObject outcome(JSONObject report, String operation, int wanted, boolean ok) throws JSONException {
        JSONArray events = report.getJSONArray("events");
        for (int index = 0; index < events.length(); index++) {
            JSONObject event = events.getJSONObject(index);
            if (operation.equals(event.getString("operation")) && wanted-- == 0) {
                if (event.getBoolean("ok") != ok) throw new JSONException("门户操作结果不匹配");
                return event.getJSONObject("result");
            }
        }
        throw new JSONException("门户未返回 " + operation + " 的操作结果");
    }
}
