package cn.smartedu.gatewaylab;

import android.content.Context;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.Iterator;
import java.util.HashSet;
import java.util.Set;

final class DisplayNames {
    private static JSONObject catalog = new JSONObject();
    private static final Set<String> missing = new HashSet<>();

    private DisplayNames() {}

    static synchronized void initialize(Context context) {
        if (catalog.length() > 0) return;
        try (InputStream source = context.getAssets().open("display-names.json");
             ByteArrayOutputStream content = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[4096];
            int count;
            while ((count = source.read(buffer)) >= 0) content.write(buffer, 0, count);
            catalog = new JSONObject(content.toString(StandardCharsets.UTF_8.name()));
        } catch (IOException | JSONException error) {
            catalog = new JSONObject();
        }
    }

    static String term(String domain, String key) {
        return term(domain, key, "名称待完善");
    }

    static String term(String domain, String key, String fallback) {
        if (key == null || key.isEmpty()) return fallback;
        if (containsChinese(key) && !looksInternal(key)) return key;
        JSONObject terms = catalog.optJSONObject("terms");
        JSONObject section = terms == null ? null : terms.optJSONObject(domain);
        String value = section == null ? "" : section.optString(key, "");
        if (!value.isEmpty()) return value;
        if ("iot".equals(domain)) {
            JSONObject iot = catalog.optJSONObject("iot");
            JSONObject parts = iot == null ? null : iot.optJSONObject("parts");
            value = parts == null ? "" : parts.optString(key, "");
            if (!value.isEmpty()) return value;
        }
        reportMissing(domain, key);
        return fallback;
    }

    static String error(Throwable error, String fallback) {
        String message = error == null ? "" : String.valueOf(error.getMessage());
        JSONObject terms = catalog.optJSONObject("terms");
        JSONObject errors = terms == null ? null : terms.optJSONObject("errors");
        String translated = errors == null ? "" : errors.optString(message, "");
        if (!translated.isEmpty()) return translated;
        if (containsChinese(message) && !looksInternal(message)) return message;
        return fallback;
    }

    static String json(String domain, JSONObject source) throws JSONException {
        return translateObject(domain, source).toString(2);
    }

    static String topologySummary(JSONArray devices, JSONArray links) throws JSONException {
        JSONObject summary = new JSONObject();
        JSONArray rows = new JSONArray();
        for (int index = 0; index < devices.length(); index++) {
            JSONObject device = devices.getJSONObject(index);
            rows.put(new JSONObject()
                .put("设备名称", term("iot", device.optString("name"), device.optString("name", "设备")))
                .put("设备状态", term("iotValue", device.optString("state"), device.optString("state", "未记录"))));
        }
        summary.put("设备运行结果", rows);
        summary.put("连线数量", links.length());
        return summary.toString(2);
    }

    private static JSONObject translateObject(String domain, JSONObject source) throws JSONException {
        JSONObject translated = new JSONObject();
        Iterator<String> keys = source.keys();
        int index = 0;
        while (keys.hasNext()) {
            String key = keys.next();
            String label = term(domain + "Field", key, "其他字段 " + (++index));
            while (translated.has(label)) label += "（" + index + "）";
            translated.put(label, translateValue(domain, key, source.get(key)));
        }
        return translated;
    }

    private static Object translateValue(String domain, String key, Object value) throws JSONException {
        if (value == JSONObject.NULL) return "未记录";
        if (value instanceof Boolean) return (Boolean) value ? "是" : "否";
        if (value instanceof JSONObject) return translateObject(domain, (JSONObject) value);
        if (value instanceof JSONArray) {
            JSONArray source = (JSONArray) value;
            JSONArray output = new JSONArray();
            for (int index = 0; index < source.length(); index++)
                output.put(translateValue(domain, key, source.get(index)));
            return output;
        }
        if (!(value instanceof String)) return value;
        JSONObject terms = catalog.optJSONObject("terms");
        JSONObject values = terms == null ? null : terms.optJSONObject(domain + "Value");
        String raw = (String) value;
        String label = values == null ? "" : values.optString(key + "/" + raw, values.optString(raw, ""));
        if (!label.isEmpty()) return label;
        if ("operation".equals(key)) return term(domain + "Operation", raw);
        if (key.matches("id|name|text|payload|data|hex|tag|tags|badge|book|vehicle|code|value|unit")) return raw;
        if (raw.matches("[A-Za-z][A-Za-z0-9_.:-]*")) {
            reportMissing(domain + "Value/" + key, raw);
            return "状态值待完善";
        }
        return raw;
    }

    static String logEntry(String entry) {
        int divider = entry.indexOf(" / ");
        if (divider < 0) return entry;
        int end = entry.indexOf("  ", divider + 3);
        if (end < 0) return entry;
        String operation = entry.substring(divider + 3, end);
        if (!operation.matches("[a-z][a-z0-9_]*")) return entry;
        return entry.substring(0, divider + 3) + term("iotOperation", operation) + entry.substring(end);
    }

    private static synchronized void reportMissing(String domain, String key) {
        String reference = domain + "/" + key;
        if (missing.add(reference)) android.util.Log.w("ChineseDisplayNames", "缺少中文显示名称 " + reference);
    }

    private static boolean containsChinese(String value) {
        for (int index = 0; index < value.length(); index++) {
            char current = value.charAt(index);
            if (current >= 0x3400 && current <= 0x9fff) return true;
        }
        return false;
    }

    private static boolean looksInternal(String value) {
        return value.matches(".*\\b[a-z][a-z0-9]*_[a-z0-9_]+\\b.*");
    }
}
