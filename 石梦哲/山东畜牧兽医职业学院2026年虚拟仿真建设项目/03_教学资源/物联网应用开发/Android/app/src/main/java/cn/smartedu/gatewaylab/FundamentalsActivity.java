package cn.smartedu.gatewaylab;

import android.app.Activity;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.*;
import android.widget.*;
import java.util.Locale;

public final class FundamentalsActivity extends Activity {
    private static final String[] TOPICS = {"文本输入", "按钮和时间", "进度和评分", "图像控件", "布局和属性", "事件处理"};
    private static final int[] ICONS = {android.R.drawable.ic_menu_camera,
        android.R.drawable.ic_menu_gallery, android.R.drawable.ic_menu_compass};
    private static final String[] IMAGES = {"相机", "图册", "指南针"};

    private LinearLayout content;
    private TextView result;
    private Chronometer timer;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        ScrollView scroll = new ScrollView(this);
        LinearLayout page = column();
        int margin = dp(16);
        page.setPadding(margin, margin, margin, margin);
        scroll.addView(page);
        setContentView(scroll);
        TextView title = label("Android 基础控件练习");
        title.setTextSize(22);
        page.addView(title);
        Spinner topics = new Spinner(this);
        topics.setContentDescription("选择练习主题");
        ArrayAdapter<String> adapter = new ArrayAdapter<>(this, android.R.layout.simple_spinner_item, TOPICS);
        adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        topics.setAdapter(adapter);
        page.addView(topics);
        result = label("");
        result.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        page.addView(result);
        content = column();
        page.addView(content);
        topics.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> view, View row, int position, long id) {
                stopTimer();
                content.removeAllViews();
                result.setText("");
                switch (position) {
                    case 0: textExercise(); break;
                    case 1: timeExercise(); break;
                    case 2: progressExercise(); break;
                    case 3: imageExercise(); break;
                    case 4: layoutExercise(); break;
                    case 5: eventExercise(); break;
                }
                scroll.smoothScrollTo(0, 0);
            }
            @Override public void onNothingSelected(AdapterView<?> view) {}
        });
    }

    private void textExercise() {
        EditText text = new EditText(this);
        text.setHint("输入显示文本");
        text.setSingleLine();
        content.addView(text);
        AutoCompleteTextView device = new AutoCompleteTextView(this);
        device.setHint("输入 R 查看设备建议");
        device.setSingleLine();
        device.setThreshold(1);
        device.setAdapter(new ArrayAdapter<>(this, android.R.layout.simple_dropdown_item_1line,
            new String[]{"RFID读写器", "温湿度传感器", "农业网关"}));
        content.addView(device);
        button(content, "应用文本", () -> result.setText("文本：" + text.getText() + " · 设备：" + device.getText()));
    }

    private void timeExercise() {
        RadioGroup modes = new RadioGroup(this);
        for (String name : new String[]{"读取模拟数据", "记录模拟数据"}) {
            RadioButton option = new RadioButton(this);
            option.setId(View.generateViewId());
            option.setText(name);
            modes.addView(option);
        }
        modes.setOnCheckedChangeListener((group, id) -> {
            RadioButton selected = group.findViewById(id);
            if (selected != null) result.setText(selected.getText());
        });
        content.addView(modes);
        DatePicker date = new DatePicker(this);
        TimePicker time = new TimePicker(this);
        time.setIs24HourView(true);
        button(content, "选择日期", () -> new android.app.DatePickerDialog(this,
            (picker, year, month, day) -> {
                date.updateDate(year, month, day);
                result.setText(String.format(Locale.ROOT, "日期 %04d-%02d-%02d", year, month + 1, day));
            }, date.getYear(), date.getMonth(), date.getDayOfMonth()).show());
        button(content, "选择时间", () -> new android.app.TimePickerDialog(this,
            (picker, hour, minute) -> {
                time.setHour(hour);
                time.setMinute(minute);
                result.setText(String.format(Locale.ROOT, "时间 %02d:%02d", hour, minute));
            }, time.getHour(), time.getMinute(), true).show());
        timer = new Chronometer(this);
        content.addView(timer);
        button(content, "开始计时", () -> {
            timer.setBase(SystemClock.elapsedRealtime());
            timer.start();
            result.setText("计时已开始");
        });
        ImageButton stop = new ImageButton(this);
        stop.setImageResource(android.R.drawable.ic_media_pause);
        stop.setContentDescription("停止计时");
        stop.setMinimumHeight(dp(48));
        stop.setOnClickListener(view -> {
            timer.stop();
            result.setText("计时已停止");
        });
        content.addView(stop);
    }

    private void progressExercise() {
        ProgressBar progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progress.setMax(100);
        content.addView(progress);
        SeekBar slider = new SeekBar(this);
        slider.setContentDescription("调节模拟采集进度");
        slider.setMax(100);
        slider.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar view, int value, boolean fromUser) {
                progress.setProgress(value);
                result.setText("采集进度 " + value + "%");
            }
            @Override public void onStartTrackingTouch(SeekBar view) {}
            @Override public void onStopTrackingTouch(SeekBar view) {}
        });
        content.addView(slider);
        RatingBar rating = new RatingBar(this);
        rating.setContentDescription("练习自评");
        rating.setNumStars(5);
        rating.setStepSize(1);
        rating.setOnRatingBarChangeListener((view, value, fromUser) -> result.setText("练习自评 " + (int) value + "/5"));
        content.addView(rating, new LinearLayout.LayoutParams(-2, -2));
    }

    @SuppressWarnings("deprecation")
    private void imageExercise() {
        ImageSwitcher preview = new ImageSwitcher(this);
        preview.setFactory(() -> new ImageView(this));
        preview.setImageResource(ICONS[0]);
        preview.setContentDescription("当前预览 相机");
        content.addView(preview, new LinearLayout.LayoutParams(-1, dp(80)));
        GridView grid = new GridView(this);
        grid.setNumColumns(3);
        grid.setAdapter(imageAdapter(false));
        grid.setOnItemClickListener((view, cell, position, id) -> showImage(preview, position, "网格视图（GridView）"));
        content.addView(grid, new LinearLayout.LayoutParams(-1, dp(64)));
        Gallery gallery = new Gallery(this);
        gallery.setAdapter(imageAdapter(true));
        gallery.setOnItemClickListener((view, cell, position, id) -> showImage(preview, position, "相册视图（Gallery）"));
        content.addView(gallery, new LinearLayout.LayoutParams(-1, dp(64)));
    }

    @SuppressWarnings("deprecation")
    private BaseAdapter imageAdapter(boolean gallery) {
        return new BaseAdapter() {
            @Override public int getCount() { return ICONS.length; }
            @Override public Object getItem(int position) { return IMAGES[position]; }
            @Override public long getItemId(int position) { return position; }
            @Override public View getView(int position, View recycled, ViewGroup parent) {
                ImageView image = recycled instanceof ImageView ? (ImageView) recycled : new ImageView(FundamentalsActivity.this);
                image.setImageResource(ICONS[position]);
                image.setContentDescription((gallery ? "相册 " : "网格 ") + IMAGES[position]);
                image.setLayoutParams(gallery ? new Gallery.LayoutParams(dp(64), dp(56))
                    : new AbsListView.LayoutParams(-1, dp(56)));
                return image;
            }
        };
    }

    private void showImage(ImageSwitcher preview, int position, String source) {
        preview.setImageResource(ICONS[position]);
        preview.setContentDescription("当前预览 " + IMAGES[position]);
        result.setText(source + " 已选择 " + IMAGES[position]);
    }

    @SuppressWarnings("deprecation")
    private void layoutExercise() {
        TabHost tabs = new TabHost(this);
        LinearLayout layers = column();
        TabWidget labels = new TabWidget(this);
        labels.setId(android.R.id.tabs);
        layers.addView(labels);
        FrameLayout tabContent = new FrameLayout(this);
        tabContent.setId(android.R.id.tabcontent);
        layers.addView(tabContent);
        tabs.addView(layers);
        tabs.setup();

        TableLayout table = new TableLayout(this);
        for (String[] fields : new String[][]{{"模拟通道", "单位"}, {"温度", "°C"}, {"湿度", "%"}}) {
            TableRow row = new TableRow(this);
            for (String field : fields) row.addView(label(field));
            table.addView(row);
        }
        FrameLayout frame = new FrameLayout(this);
        TextView sample = label("可观察的视图（View）");
        frame.addView(sample);
        button(content, "切换视图透明度", () -> {
            sample.setAlpha(sample.getAlpha() == 1f ? .55f : 1f);
            result.setText("视图透明度（alpha） " + sample.getAlpha());
        });
        tabs.addTab(tabs.newTabSpec("table").setIndicator(tabLabel("表格")).setContent(tag -> table));
        tabs.addTab(tabs.newTabSpec("frame").setIndicator(tabLabel("图层")).setContent(tag -> frame));
        tabs.setOnTabChangedListener(tag -> result.setText(tag.equals("table") ? "表格布局（TableLayout）" : "帧布局（FrameLayout）"));
        content.addView(tabs);
    }

    private View tabLabel(String title) {
        TextView tab = label(title);
        tab.setGravity(Gravity.CENTER);
        tab.setMinHeight(dp(48));
        tab.setBackgroundResource(android.R.drawable.list_selector_background);
        return tab;
    }

    private void eventExercise() {
        EditText input = new EditText(this);
        input.setHint("聚焦输入框，使用实体键盘");
        input.setSingleLine();
        input.setOnFocusChangeListener((view, active) -> result.setText(active ? "输入框获得焦点" : "输入框失去焦点"));
        input.setOnKeyListener((view, code, event) -> {
            if (event.getAction() == KeyEvent.ACTION_UP) result.setText("键盘事件 " + KeyEvent.keyCodeToString(code));
            return false;
        });
        content.addView(input);
        Button touch = button(content, "点按或长按此处", () -> result.setText("点击事件"));
        touch.setOnTouchListener((view, event) -> {
            if (event.getActionMasked() == MotionEvent.ACTION_DOWN) result.setText("触摸按下事件");
            return false;
        });
        touch.setOnCreateContextMenuListener((menu, view, info) -> menu.add("记录长按菜单事件")
            .setOnMenuItemClickListener(item -> {
                result.setText("上下文菜单事件");
                return true;
            }));
        View pad = label("触摸观察区");
        pad.setMinimumHeight(dp(64));
        pad.setOnClickListener(view -> result.setText("触摸区点击已完成"));
        pad.setOnTouchListener((view, event) -> {
            if (event.getActionMasked() == MotionEvent.ACTION_UP) {
                view.performClick();
                result.setText("触摸抬起事件");
                return true;
            }
            return true;
        });
        content.addView(pad);
    }

    private LinearLayout column() {
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        return layout;
    }

    private TextView label(String value) {
        TextView label = new TextView(this);
        label.setText(value);
        label.setTextSize(16);
        label.setPadding(dp(4), dp(8), dp(12), dp(8));
        return label;
    }

    private Button button(LinearLayout parent, String name, Runnable run) {
        Button button = new Button(this);
        button.setText(name);
        button.setMinHeight(dp(48));
        button.setOnClickListener(view -> run.run());
        parent.addView(button);
        return button;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private void stopTimer() {
        if (timer != null) {
            timer.stop();
            timer = null;
        }
    }

    @Override
    protected void onDestroy() {
        stopTimer();
        super.onDestroy();
    }
}
