package cn.smartedu.gatewaylab;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

final class DeviceLog {
    private static final int LIMIT = 120;
    private final SharedPreferences preferences;
    private final SimpleDateFormat timestamp = new SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.ROOT);

    DeviceLog(Context context) {
        preferences = context.getSharedPreferences("simulated_device_log", Context.MODE_PRIVATE);
    }

    // Call from the main thread with application labels and validated simulated readings only.
    void record(String operation, String outcome) {
        JSONArray previous = entries();
        JSONArray next = new JSONArray().put(timestamp.format(new Date()) + "  " + operation + "  " + outcome);
        for (int index = 0; index < Math.min(previous.length(), LIMIT - 1); index++) {
            next.put(previous.optString(index));
        }
        preferences.edit().putString("entries", next.toString()).apply();
    }

    void recordEvents(String operation, JSONObject report) {
        JSONArray events = report.optJSONArray("events");
        if (events == null) {
            JSONArray devices = report.optJSONArray("devices");
            record(operation, devices == null ? "成功" : "成功 · " + devices.length() + " 个节点");
            return;
        }
        for (int index = 0; index < events.length(); index++) {
            JSONObject event = events.optJSONObject(index);
            if (event != null) {
                record(operation + " / " + DisplayNames.term("iotOperation", event.optString("operation")), event.optBoolean("ok") ? "成功" : "拒绝");
            }
        }
    }

    JSONArray entries() {
        try {
            return new JSONArray(preferences.getString("entries", "[]"));
        } catch (JSONException error) {
            return new JSONArray();
        }
    }
}
