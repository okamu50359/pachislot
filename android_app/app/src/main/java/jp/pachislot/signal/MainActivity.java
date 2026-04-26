package jp.pachislot.signal;

import android.app.Activity;
import android.app.Dialog;
import android.content.SharedPreferences;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.text.InputType;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Space;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

public class MainActivity extends Activity {
    private static final String ASSET_PAYLOAD = "pachislot_payload.json";
    private static final String PREFS = "pachislot_signal";
    private static final String PREF_REMOTE_PAYLOAD = "remote_payload";
    private static final String PREF_REFRESH_URL = "refresh_url";
    private static final String PREF_LAST_REFRESH_AT = "last_refresh_at";
    private static final String PREF_LAST_REFRESH_STATUS = "last_refresh_status";
    private static final String PREF_SELECTED_STORE = "selected_store";
    private static final String DEFAULT_REFRESH_URL = "";
    private static final String SAMPLE_LAN_URL = "http://192.168.1.10:8000/pachislot_payload.json";
    private static final String SAMPLE_HTTPS_URL = "https://example.com/pachislot_payload.json";

    private final int ink = 0xFF17202A;
    private final int muted = 0xFF64727D;
    private final int page = 0xFFF7F4EC;
    private final int paper = 0xFFFFFFFF;
    private final int line = 0xFFE4DED2;
    private final int navy = 0xFF1A365D;
    private final int amber = 0xFFF2A900;
    private final int green = 0xFF12A66A;
    private final int coral = 0xFFE86745;

    private LinearLayout content;
    private JSONObject payload;
    private JSONArray stores = new JSONArray();
    private int selectedStore = 0;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        selectedStore = prefs().getInt(PREF_SELECTED_STORE, 0);
        loadPayload();
        buildShell();
        render();
        if (hasRefreshUrl()) {
            refreshPayload(false);
        }
    }

    private void buildShell() {
        ScrollView scrollView = new ScrollView(this);
        scrollView.setFillViewport(true);
        scrollView.setBackgroundColor(page);

        content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(18), dp(22), dp(18), dp(28));
        scrollView.addView(content, new ScrollView.LayoutParams(
                ScrollView.LayoutParams.MATCH_PARENT,
                ScrollView.LayoutParams.WRAP_CONTENT
        ));
        setContentView(scrollView);
    }

    private void render() {
        content.removeAllViews();
        if (payload == null) {
            content.addView(title("Pachislot Signal", 30));
            content.addView(body("アプリ用データを読み込めませんでした。JSON を確認してください。"));
            return;
        }

        stores = payload.optJSONArray("stores");
        if (stores == null) {
            stores = new JSONArray();
        }
        if (selectedStore >= stores.length()) {
            selectedStore = 0;
        }

        addHero();
        addStoreSelector();

        JSONObject store = optObject(stores, selectedStore);
        if (store == null) {
            content.addView(card(body("店舗データがありません。")));
            return;
        }

        addStoreSummary(store);
        if (!"ready".equals(store.optString("status"))) {
            content.addView(card(body(store.optString("message", "この店舗はまだ台データ未対応です。"))));
            return;
        }
        addFloorMap(store);
        addPredictionList(store);
        addMachineNotes(store);
    }

    private void addHero() {
        LinearLayout hero = new LinearLayout(this);
        hero.setOrientation(LinearLayout.VERTICAL);
        hero.setPadding(dp(18), dp(18), dp(18), dp(18));
        hero.setBackground(round(paper, dp(26), line, 1));

        hero.addView(label("PACHISLOT SIGNAL", navy, 12, true));
        hero.addView(title(payload.optString("title", "Pachislot Signal"), 32));
        hero.addView(body("予測候補、機種傾向、フロアの当たり位置をひとつの画面で確認できます。"));

        LinearLayout actions = new LinearLayout(this);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        actions.setGravity(Gravity.CENTER_VERTICAL);
        actions.setPadding(0, dp(12), 0, 0);

        actions.addView(chip("更新日 " + shortDate(payload.optString("generated_at")), false));
        actions.addView(space(8, 1));

        TextView refresh = chip("データ更新", true);
        refresh.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                refreshPayload(true);
            }
        });
        actions.addView(refresh);
        actions.addView(space(8, 1));

        TextView source = chip("更新先", false);
        source.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                showRefreshSourceDialog();
            }
        });
        actions.addView(source);
        hero.addView(actions);

        hero.addView(space(1, 10));
        hero.addView(body(refreshStatusSummary()));

        content.addView(hero);
        content.addView(space(1, 14));
    }

    private void addStoreSelector() {
        JSONObject currentStore = optObject(stores, selectedStore);

        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(dp(16), dp(14), dp(16), dp(14));
        panel.setBackground(round(paper, dp(22), line, 1));

        panel.addView(label("店舗", navy, 14, true));
        panel.addView(space(1, 6));
        panel.addView(label(currentStore == null
                ? "店舗未選択"
                : currentStore.optString("display_name", currentStore.optString("store_id")), ink, 20, true));
        panel.addView(body(currentStore == null
                ? "一覧から店舗を選択してください。"
                : "対象日 " + currentStore.optString("target_date", "-")));
        panel.addView(space(1, 12));

        LinearLayout actions = new LinearLayout(this);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        actions.setGravity(Gravity.CENTER_VERTICAL);

        TextView previous = chip("前", false);
        previous.setEnabled(selectedStore > 0);
        previous.setAlpha(selectedStore > 0 ? 1f : 0.45f);
        previous.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                if (selectedStore > 0) {
                    selectedStore -= 1;
                    persistSelectedStore();
                    render();
                }
            }
        });
        actions.addView(previous);
        actions.addView(space(8, 1));

        TextView picker = chip("一覧から選ぶ", true);
        picker.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                showStorePickerDialog();
            }
        });
        actions.addView(picker);
        actions.addView(space(8, 1));

        TextView next = chip("次", false);
        next.setEnabled(selectedStore < stores.length() - 1);
        next.setAlpha(selectedStore < stores.length() - 1 ? 1f : 0.45f);
        next.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                if (selectedStore < stores.length() - 1) {
                    selectedStore += 1;
                    persistSelectedStore();
                    render();
                }
            }
        });
        actions.addView(next);

        panel.addView(actions);
        content.addView(panel);
        content.addView(space(1, 14));
    }

    private void showStorePickerDialog() {
        final Dialog dialog = new Dialog(this);
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(16), dp(16), dp(16), dp(16));
        root.setBackgroundColor(page);

        root.addView(label("店舗を選択", ink, 20, true));
        root.addView(space(1, 10));

        ScrollView scrollView = new ScrollView(this);
        LinearLayout list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);

        for (int i = 0; i < stores.length(); i++) {
            JSONObject store = optObject(stores, i);
            if (store == null) {
                continue;
            }
            final int index = i;
            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.VERTICAL);
            row.setPadding(dp(14), dp(12), dp(14), dp(12));
            row.setBackground(round(paper, dp(18), index == selectedStore ? navy : line, index == selectedStore ? 2 : 1));

            row.addView(label(store.optString("display_name", store.optString("store_id")), ink, 17, true));
            row.addView(body("対象日 " + store.optString("target_date", "-")
                    + " / 最新 " + store.optString("latest_data_date", "-")));
            row.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View view) {
                    selectedStore = index;
                    persistSelectedStore();
                    dialog.dismiss();
                    render();
                }
            });

            list.addView(row);
            list.addView(space(1, 10));
        }

        scrollView.addView(list);
        root.addView(scrollView, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                dp(420)
        ));

        root.addView(space(1, 12));
        TextView close = chip("閉じる", false);
        close.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                dialog.dismiss();
            }
        });
        root.addView(close);

        dialog.setContentView(root);
        dialog.show();
        Window window = dialog.getWindow();
        if (window != null) {
            window.setLayout(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        }
    }

    private void addStoreSummary(JSONObject store) {
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(dp(16), dp(16), dp(16), dp(16));
        panel.setBackground(round(paper, dp(22), line, 1));

        panel.addView(label(store.optString("display_name"), ink, 22, true));
        panel.addView(body("対象日 " + store.optString("target_date", "-")
                + " / 最新データ " + store.optString("latest_data_date", "-")));

        JSONObject settings = store.optJSONObject("settings");
        LinearLayout chips = new LinearLayout(this);
        chips.setOrientation(LinearLayout.HORIZONTAL);
        chips.setPadding(0, dp(12), 0, 0);
        chips.addView(chip("profile " + safeSetting(settings, "preferred_weight_profile"), false));
        chips.addView(space(8, 1));
        chips.addView(chip(safeSetting(settings, "preferred_history_window_days") + "日窓", false));
        chips.addView(space(8, 1));
        chips.addView(chip(store.optInt("machine_count", 0) + "機種", false));
        panel.addView(chips);

        content.addView(panel);
        content.addView(space(1, 14));
    }

    private void addFloorMap(JSONObject store) {
        content.addView(section("フロアマップ"));
        content.addView(body("メイン画面はスクロール優先のプレビューです。詳しく見るときは拡大表示を開きます。"));
        content.addView(space(1, 8));

        FloorMapView mapView = new FloorMapView(this);
        mapView.setPayload(store);
        content.addView(mapView, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                dp(300)
        ));

        final JSONObject floorStore = store;
        LinearLayout actions = new LinearLayout(this);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        actions.setGravity(Gravity.CENTER_VERTICAL);
        actions.setPadding(0, dp(10), 0, 0);

        TextView expand = chip("拡大表示", true);
        expand.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                showFloorMapDialog(floorStore);
            }
        });
        actions.addView(expand);
        actions.addView(space(8, 1));
        actions.addView(chip("候補タップは拡大画面", false));
        content.addView(actions);
        content.addView(space(1, 14));
    }

    private void showFloorMapDialog(final JSONObject store) {
        final Dialog dialog = new Dialog(this);
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(14), dp(14), dp(14), dp(14));
        root.setBackgroundColor(page);

        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);

        TextView title = label(store.optString("display_name", "フロアマップ"), ink, 18, true);
        header.addView(title, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));

        TextView close = chip("閉じる", true);
        close.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                dialog.dismiss();
            }
        });
        header.addView(close);
        root.addView(header);
        root.addView(space(1, 8));
        root.addView(body("ピンチで拡大、ドラッグで移動できます。候補台タップで詳細を表示します。"));
        root.addView(space(1, 8));

        final FloorMapView expandedMap = new FloorMapView(this);
        expandedMap.setPayload(store);
        expandedMap.setZoomEnabled(true);
        expandedMap.setOnSeatTapListener(new FloorMapView.OnSeatTapListener() {
            @Override
            public void onSeatTap(JSONObject prediction) {
                showSeatDetailDialog(store, prediction);
            }
        });

        LinearLayout toolbar = new LinearLayout(this);
        toolbar.setOrientation(LinearLayout.HORIZONTAL);
        toolbar.setGravity(Gravity.CENTER_VERTICAL);
        toolbar.addView(chipButton("全体", new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                expandedMap.resetViewport();
            }
        }, false));
        toolbar.addView(space(8, 1));
        toolbar.addView(chipButton("-", new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                expandedMap.stepZoom(0.85f);
            }
        }, false));
        toolbar.addView(space(8, 1));
        toolbar.addView(chipButton("+", new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                expandedMap.stepZoom(1.18f);
            }
        }, false));
        root.addView(toolbar);
        root.addView(space(1, 8));

        root.addView(expandedMap, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                0,
                1f
        ));

        dialog.setContentView(root);
        dialog.show();
        Window window = dialog.getWindow();
        if (window != null) {
            window.setLayout(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.MATCH_PARENT);
        }
    }

    private void showSeatDetailDialog(JSONObject store, JSONObject prediction) {
        final Dialog dialog = new Dialog(this);
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(18), dp(18), dp(18), dp(18));
        root.setBackgroundColor(page);

        root.addView(label("候補 #" + prediction.optInt("rank")
                + " / " + seatLocationLabel(store, prediction.optString("seat_no")), ink, 20, true));
        root.addView(space(1, 6));
        root.addView(label(prediction.optString("machine_name"), muted, 14, false));
        root.addView(space(1, 12));

        LinearLayout metrics = new LinearLayout(this);
        metrics.setOrientation(LinearLayout.HORIZONTAL);
        metrics.addView(smallMetric("総合", prediction.optDouble("total_score")));
        metrics.addView(space(8, 1));
        metrics.addView(smallMetric("店", prediction.optDouble("store_score")));
        metrics.addView(space(8, 1));
        metrics.addView(smallMetric("機種", prediction.optDouble("machine_score")));
        metrics.addView(space(8, 1));
        metrics.addView(smallMetric("台", prediction.optDouble("seat_score")));
        root.addView(metrics);

        JSONArray explanation = prediction.optJSONArray("explanation");
        if (explanation != null && explanation.length() > 0) {
            root.addView(space(1, 12));
            root.addView(body("根拠: " + joinFirst(explanation, 5)));
        }

        root.addView(space(1, 16));
        TextView close = chip("閉じる", true);
        close.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                dialog.dismiss();
            }
        });
        root.addView(close);

        dialog.setContentView(root);
        dialog.show();
        Window window = dialog.getWindow();
        if (window != null) {
            window.setLayout(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        }
    }

    private void addPredictionList(JSONObject store) {
        JSONArray predictions = store.optJSONArray("predictions");
        content.addView(section("予測候補 Top " + (predictions == null ? 0 : predictions.length())));
        if (predictions == null || predictions.length() == 0) {
            content.addView(card(body("予測候補がありません。")));
            return;
        }

        for (int i = 0; i < predictions.length(); i++) {
            JSONObject prediction = optObject(predictions, i);
            if (prediction == null) {
                continue;
            }
            content.addView(predictionCard(store, prediction));
            content.addView(space(1, 10));
        }
    }

    private View predictionCard(JSONObject store, JSONObject prediction) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(14), dp(14), dp(14), dp(14));
        box.setBackground(round(paper, dp(18), scoreColor(prediction.optDouble("total_score", 0)), 2));

        LinearLayout top = new LinearLayout(this);
        top.setGravity(Gravity.CENTER_VERTICAL);
        top.setOrientation(LinearLayout.HORIZONTAL);

        TextView rank = label("#" + prediction.optInt("rank"), scoreColor(prediction.optDouble("total_score")), 18, true);
        top.addView(rank);
        top.addView(space(12, 1));

        LinearLayout titleColumn = new LinearLayout(this);
        titleColumn.setOrientation(LinearLayout.VERTICAL);
        titleColumn.addView(label(seatLocationLabel(store, prediction.optString("seat_no")), ink, 20, true));
        titleColumn.addView(label(prediction.optString("machine_name"), muted, 13, false));
        top.addView(titleColumn, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));

        TextView score = label(String.format("%.1f", prediction.optDouble("total_score")), scoreColor(prediction.optDouble("total_score")), 24, true);
        score.setGravity(Gravity.RIGHT);
        top.addView(score);
        box.addView(top);

        LinearLayout metrics = new LinearLayout(this);
        metrics.setOrientation(LinearLayout.HORIZONTAL);
        metrics.setPadding(0, dp(12), 0, dp(8));
        metrics.addView(smallMetric("店", prediction.optDouble("store_score")));
        metrics.addView(space(8, 1));
        metrics.addView(smallMetric("機種", prediction.optDouble("machine_score")));
        metrics.addView(space(8, 1));
        metrics.addView(smallMetric("台", prediction.optDouble("seat_score")));
        box.addView(metrics);

        JSONArray explanation = prediction.optJSONArray("explanation");
        if (explanation != null && explanation.length() > 0) {
            box.addView(body("根拠: " + joinFirst(explanation, 3)));
        }

        return box;
    }

    private void addMachineNotes(JSONObject store) {
        JSONArray predictions = store.optJSONArray("predictions");
        JSONArray profiles = payload.optJSONArray("machine_profiles");
        if (predictions == null || profiles == null) {
            return;
        }

        List<String> machineNames = new ArrayList<>();
        for (int i = 0; i < Math.min(predictions.length(), 10); i++) {
            JSONObject prediction = optObject(predictions, i);
            if (prediction != null) {
                machineNames.add(prediction.optString("machine_name"));
            }
        }

        content.addView(section("機種メモ"));
        int shown = 0;
        for (int i = 0; i < profiles.length() && shown < 4; i++) {
            JSONObject profile = optObject(profiles, i);
            if (profile == null || !matchesAnyMachine(profile, machineNames)) {
                continue;
            }

            LinearLayout box = new LinearLayout(this);
            box.setOrientation(LinearLayout.VERTICAL);
            box.setPadding(dp(14), dp(14), dp(14), dp(14));
            box.setBackground(round(paper, dp(18), line, 1));
            box.addView(label(profile.optString("display_name"), ink, 17, true));
            box.addView(body("必要ゲーム数 " + profile.optInt("required_games")
                    + " / 理論信頼度 " + String.format("%.2f", profile.optDouble("theory_confidence"))));
            box.addView(body(profile.optString("notes")));
            content.addView(box);
            content.addView(space(1, 10));
            shown++;
        }

        if (shown == 0) {
            content.addView(card(body("表示できる機種メモはありません。")));
        }
    }

    private boolean matchesAnyMachine(JSONObject profile, List<String> machineNames) {
        JSONArray patterns = profile.optJSONArray("name_patterns");
        if (patterns == null) {
            return false;
        }
        for (int i = 0; i < patterns.length(); i++) {
            String pattern = patterns.optString(i);
            if (pattern.length() == 0) {
                continue;
            }
            for (String machineName : machineNames) {
                if (machineName.contains(pattern)) {
                    return true;
                }
            }
        }
        return false;
    }

    private void refreshPayload(final boolean showToast) {
        final String refreshUrl = resolveRefreshUrl();
        if (refreshUrl.length() == 0) {
            if (showToast) {
                Toast.makeText(this, "先に更新先 URL を設定してください", Toast.LENGTH_LONG).show();
                showRefreshSourceDialog();
            }
            return;
        }

        if (showToast) {
            Toast.makeText(this, "データ更新を確認します", Toast.LENGTH_SHORT).show();
        }

        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    String body = fetch(refreshUrl);
                    new JSONObject(body);
                    prefs().edit()
                            .putString(PREF_REMOTE_PAYLOAD, body)
                            .putString(PREF_LAST_REFRESH_AT, String.valueOf(System.currentTimeMillis()))
                            .putString(PREF_LAST_REFRESH_STATUS, "OK")
                            .apply();
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            loadPayload();
                            render();
                            if (showToast) {
                                Toast.makeText(MainActivity.this, "最新 JSON を反映しました", Toast.LENGTH_SHORT).show();
                            }
                        }
                    });
                } catch (Exception error) {
                    prefs().edit()
                            .putString(PREF_LAST_REFRESH_STATUS, shortError(error))
                            .apply();
                    if (!showToast) {
                        return;
                    }
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            render();
                            Toast.makeText(MainActivity.this, "更新できませんでした。URL と通信先を確認してください", Toast.LENGTH_LONG).show();
                        }
                    });
                }
            }
        }).start();
    }

    private void showRefreshSourceDialog() {
        final Dialog dialog = new Dialog(this);
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(16), dp(16), dp(16), dp(16));
        root.setBackgroundColor(page);

        root.addView(label("更新先 URL", ink, 20, true));
        root.addView(space(1, 8));
        root.addView(body("実機では 10.0.2.2 は使えません。HTTPS の公開 URL か、自宅 PC/サーバーの LAN URL を入力してください。"));
        root.addView(space(1, 10));

        final EditText input = new EditText(this);
        input.setText(resolveRefreshUrl());
        input.setHint(SAMPLE_LAN_URL);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        input.setTextColor(ink);
        input.setHintTextColor(muted);
        input.setBackground(round(0xFFFFFFFF, dp(16), line, 1));
        input.setPadding(dp(14), dp(12), dp(14), dp(12));
        root.addView(input, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
        ));

        root.addView(space(1, 10));
        root.addView(body("例1: " + SAMPLE_LAN_URL));
        root.addView(body("例2: " + SAMPLE_HTTPS_URL));
        root.addView(space(1, 12));

        LinearLayout actions = new LinearLayout(this);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        actions.setGravity(Gravity.CENTER_VERTICAL);

        TextView save = chip("保存", true);
        save.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                saveRefreshUrl(input.getText().toString());
                dialog.dismiss();
                render();
                Toast.makeText(MainActivity.this, "更新先を保存しました", Toast.LENGTH_SHORT).show();
            }
        });
        actions.addView(save);
        actions.addView(space(8, 1));

        TextView saveAndRefresh = chip("保存して更新", false);
        saveAndRefresh.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                saveRefreshUrl(input.getText().toString());
                dialog.dismiss();
                render();
                refreshPayload(true);
            }
        });
        actions.addView(saveAndRefresh);
        actions.addView(space(8, 1));

        TextView clear = chip("クリア", false);
        clear.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                saveRefreshUrl("");
                input.setText("");
                render();
                Toast.makeText(MainActivity.this, "更新先をクリアしました", Toast.LENGTH_SHORT).show();
            }
        });
        actions.addView(clear);

        root.addView(actions);
        root.addView(space(1, 12));

        TextView close = chip("閉じる", false);
        close.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                dialog.dismiss();
            }
        });
        root.addView(close);

        dialog.setContentView(root);
        dialog.show();
        Window window = dialog.getWindow();
        if (window != null) {
            window.setLayout(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        }
    }

    private String fetch(String rawUrl) throws IOException {
        HttpURLConnection connection = (HttpURLConnection) new URL(rawUrl).openConnection();
        connection.setConnectTimeout(8000);
        connection.setReadTimeout(8000);
        connection.setRequestMethod("GET");
        connection.setUseCaches(false);
        connection.setRequestProperty("Cache-Control", "no-cache");
        try {
            return readAll(connection.getInputStream());
        } finally {
            connection.disconnect();
        }
    }

    private void loadPayload() {
        String raw = prefs().getString(PREF_REMOTE_PAYLOAD, "");
        if (raw.length() == 0) {
            try {
                raw = readAll(getAssets().open(ASSET_PAYLOAD));
            } catch (IOException ignored) {
                raw = "";
            }
        }
        try {
            payload = new JSONObject(raw);
        } catch (JSONException error) {
            payload = null;
        }
    }

    private String readAll(InputStream stream) throws IOException {
        StringBuilder builder = new StringBuilder();
        BufferedReader reader = new BufferedReader(new InputStreamReader(stream, StandardCharsets.UTF_8));
        String line;
        while ((line = reader.readLine()) != null) {
            builder.append(line).append('\n');
        }
        reader.close();
        return builder.toString();
    }

    private SharedPreferences prefs() {
        return getSharedPreferences(PREFS, MODE_PRIVATE);
    }

    private void persistSelectedStore() {
        prefs().edit().putInt(PREF_SELECTED_STORE, selectedStore).apply();
    }

    private boolean hasRefreshUrl() {
        return resolveRefreshUrl().length() > 0;
    }

    private String resolveRefreshUrl() {
        String stored = prefs().getString(PREF_REFRESH_URL, DEFAULT_REFRESH_URL);
        return stored == null ? "" : stored.trim();
    }

    private void saveRefreshUrl(String rawUrl) {
        prefs().edit().putString(PREF_REFRESH_URL, rawUrl == null ? "" : rawUrl.trim()).apply();
    }

    private String refreshStatusSummary() {
        String refreshUrl = resolveRefreshUrl();
        String lastRefreshAt = prefs().getString(PREF_LAST_REFRESH_AT, "");
        String lastStatus = prefs().getString(PREF_LAST_REFRESH_STATUS, "");
        String sourceLine = refreshUrl.length() == 0
                ? "更新先: 未設定"
                : "更新先: " + refreshUrl;
        String statusLine;
        if (lastRefreshAt.length() == 0) {
            statusLine = "最終更新: まだ取得していません";
        } else {
            statusLine = "最終更新: " + shortTimestamp(lastRefreshAt)
                    + (lastStatus.length() == 0 ? "" : " / " + lastStatus);
        }
        return sourceLine + "\n" + statusLine;
    }

    private String shortError(Exception error) {
        String name = error.getClass().getSimpleName();
        if (name == null || name.length() == 0) {
            name = "Error";
        }
        return "NG: " + name;
    }

    private TextView chipButton(String value, View.OnClickListener listener, boolean selected) {
        TextView button = chip(value, selected);
        button.setOnClickListener(listener);
        return button;
    }

    private TextView section(String value) {
        TextView text = label(value, navy, 18, true);
        text.setPadding(0, dp(8), 0, dp(8));
        return text;
    }

    private TextView title(String value, int sp) {
        TextView text = label(value, ink, sp, true);
        text.setPadding(0, dp(4), 0, dp(4));
        return text;
    }

    private TextView body(String value) {
        TextView text = label(value, muted, 14, false);
        text.setLineSpacing(0, 1.12f);
        return text;
    }

    private TextView label(String value, int color, int sp, boolean bold) {
        TextView text = new TextView(this);
        text.setText(value == null ? "" : value);
        text.setTextColor(color);
        text.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        if (bold) {
            text.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        }
        return text;
    }

    private TextView chip(String value, boolean selected) {
        TextView chip = label(value, selected ? 0xFFFFFFFF : navy, 13, true);
        chip.setGravity(Gravity.CENTER);
        chip.setPadding(dp(12), dp(8), dp(12), dp(8));
        chip.setBackground(round(selected ? navy : 0xFFFFFFFF, dp(18), selected ? navy : line, 1));
        return chip;
    }

    private TextView smallMetric(String label, double value) {
        TextView text = label(label + " " + String.format("%.0f", value), navy, 12, true);
        text.setGravity(Gravity.CENTER);
        text.setPadding(dp(10), dp(7), dp(10), dp(7));
        text.setBackground(round(0xFFF5F7FA, dp(14), line, 1));
        return text;
    }

    private View card(View child) {
        LinearLayout box = new LinearLayout(this);
        box.setPadding(dp(14), dp(14), dp(14), dp(14));
        box.setBackground(round(paper, dp(18), line, 1));
        box.addView(child);
        return box;
    }

    private Space space(int width, int height) {
        Space space = new Space(this);
        space.setLayoutParams(new LinearLayout.LayoutParams(dp(width), dp(height)));
        return space;
    }

    private GradientDrawable round(int color, int radius, int strokeColor, int strokeWidth) {
        GradientDrawable drawable = new GradientDrawable();
        drawable.setColor(color);
        drawable.setCornerRadius(radius);
        drawable.setStroke(strokeWidth, strokeColor);
        return drawable;
    }

    private int scoreColor(double score) {
        if (score >= 70) {
            return green;
        }
        if (score >= 60) {
            return amber;
        }
        return coral;
    }

    private int dp(int value) {
        return (int) TypedValue.applyDimension(
                TypedValue.COMPLEX_UNIT_DIP,
                value,
                getResources().getDisplayMetrics()
        );
    }

    private JSONObject optObject(JSONArray array, int index) {
        if (array == null || index < 0 || index >= array.length()) {
            return null;
        }
        return array.optJSONObject(index);
    }

    private String joinFirst(JSONArray array, int count) {
        List<String> parts = new ArrayList<>();
        for (int i = 0; i < Math.min(array.length(), count); i++) {
            String value = array.optString(i);
            if (value.length() > 0) {
                parts.add(value);
            }
        }
        return TextUtils.join(" / ", parts);
    }

    private String safeSetting(JSONObject settings, String key) {
        if (settings == null) {
            return "-";
        }
        Object value = settings.opt(key);
        return value == null ? "-" : String.valueOf(value);
    }

    private String shortDate(String raw) {
        if (raw == null || raw.length() < 10) {
            return "-";
        }
        return raw.substring(0, 10);
    }

    private String shortTimestamp(String rawMillis) {
        try {
            long millis = Long.parseLong(rawMillis);
            java.text.SimpleDateFormat formatter = new java.text.SimpleDateFormat("yyyy-MM-dd HH:mm", java.util.Locale.JAPAN);
            return formatter.format(new java.util.Date(millis));
        } catch (Exception error) {
            return "-";
        }
    }

    private String seatLocationLabel(JSONObject store, String seatNo) {
        String floor = floorLabel(store, seatNo);
        if (floor.length() == 0) {
            return "台 " + seatNo;
        }
        return floor + " / 台 " + seatNo;
    }

    private String floorLabel(JSONObject store, String seatNo) {
        if (store == null || seatNo == null || seatNo.length() == 0) {
            return "";
        }
        JSONObject floorMap = store.optJSONObject("floor_map");
        if (floorMap == null || !"store_schematic".equals(floorMap.optString("layout_type"))) {
            return "";
        }
        if (seatNo.startsWith("2")) {
            return "2F";
        }
        if (seatNo.startsWith("3")) {
            return "3F";
        }
        return "";
    }
}
