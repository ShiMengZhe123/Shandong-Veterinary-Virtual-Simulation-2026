package cn.smartedu.gatewaylab;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.RectF;
import android.text.TextPaint;
import android.text.TextUtils;
import android.view.View;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.LinkedHashMap;
import java.util.Map;

final class TopologyDiagram extends View {
    private final Map<String, Node> nodes = new LinkedHashMap<>();
    private final Paint shape = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final TextPaint caption = new TextPaint(Paint.ANTI_ALIAS_FLAG);
    private JSONArray links = new JSONArray();
    private RectF bounds = new RectF();
    private static final int FRAME = Color.rgb(198, 223, 216);
    private static final int INK = Color.rgb(23, 45, 48);

    TopologyDiagram(Context context) {
        super(context);
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_YES);
    }

    void display(JSONObject board) throws JSONException {
        JSONArray points = board.getJSONArray("nodes");
        JSONArray checkedLinks = board.getJSONArray("links");
        Map<String, Node> checkedNodes = new LinkedHashMap<>();
        RectF extent = new RectF();
        for (int index = 0; index < points.length(); index++) {
            JSONObject point = points.getJSONObject(index);
            float x = (float) point.getDouble("x");
            float y = (float) point.getDouble("y");
            float width = (float) point.getDouble("w");
            String rawName = point.getString("name");
            Node node = new Node(DisplayNames.term("iot", rawName, rawName), new RectF(x, y, x + width, y + 58));
            checkedNodes.put(point.getString("id"), node);
            extent.union(node.area);
        }
        nodes.clear();
        nodes.putAll(checkedNodes);
        links = checkedLinks;
        bounds = extent;
        setContentDescription("拓扑图 · " + nodes.size() + " 个节点 · " + links.length() + " 条连线");
        invalidate();
    }

    @Override
    protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        RectF panel = new RectF(0, 0, getWidth(), getHeight());
        shape.setColor(Color.WHITE);
        canvas.drawRoundRect(panel, dp(10), dp(10), shape);
        if (nodes.isEmpty()) return;
        float margin = dp(10);
        float scale = Math.min((getWidth() - 2 * margin) / bounds.width(),
            (getHeight() - 2 * margin) / bounds.height());
        if (!(scale > 0) || !Float.isFinite(scale)) return;
        float xShift = (getWidth() - bounds.width() * scale) / 2 - bounds.left * scale;
        float yShift = (getHeight() - bounds.height() * scale) / 2 - bounds.top * scale;
        for (int index = 0; index < links.length(); index++) {
            JSONObject link = links.optJSONObject(index);
            if (link == null) continue;
            Node first = endpoint(link.optJSONArray("a"));
            Node second = endpoint(link.optJSONArray("b"));
            if (first == null || second == null) continue;
            shape.setColor(Color.rgb(45, 126, 117));
            shape.setStrokeWidth(dp(2));
            canvas.drawLine(first.area.centerX() * scale + xShift, first.area.centerY() * scale + yShift,
                second.area.centerX() * scale + xShift, second.area.centerY() * scale + yShift, shape);
        }
        caption.setColor(INK);
        caption.setTextSize(dp(12));
        caption.setTextAlign(Paint.Align.CENTER);
        for (Node node : nodes.values()) {
            RectF area = node.area;
            RectF cell = new RectF(area.left * scale + xShift, area.top * scale + yShift,
                area.right * scale + xShift, area.bottom * scale + yShift);
            shape.setColor(FRAME);
            canvas.drawRoundRect(cell, dp(6), dp(6), shape);
            CharSequence label = TextUtils.ellipsize(node.name, caption, Math.max(0, cell.width() - dp(5)),
                TextUtils.TruncateAt.END);
            canvas.drawText(label.toString(), cell.centerX(), cell.centerY() - (caption.ascent() + caption.descent()) / 2,
                caption);
        }
    }

    private Node endpoint(JSONArray side) {
        return side == null ? null : nodes.get(side.optString(0));
    }

    private float dp(int size) {
        return size * getResources().getDisplayMetrics().density;
    }

    private static final class Node {
        final String name;
        final RectF area;

        Node(String name, RectF area) {
            this.name = name;
            this.area = area;
        }
    }
}
