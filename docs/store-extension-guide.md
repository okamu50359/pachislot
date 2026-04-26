# 店舗追加ガイド

## 方針

新しい店舗を増やすときは、まず `コアコードを触らず` に追加できる形を優先する。

今回の実装では、以下の3点を追加すれば基本対応できる。

1. `configs/stores/<store_id>.json`
2. `seat_history.csv` へのその店舗の台データ
3. `event_history.csv` と `manager_changes.csv` へのその店舗のイベントデータ
4. 必要なら `seat_sources` と `event_sources` の自動取得設定

## 1. 店舗設定ファイルを追加する

例:

```json
{
  "store_id": "sample_store",
  "display_name": "サンプル店",
  "manager_keywords": ["新店長", "店長就任", "異動"],
  "position_biases": {
    "corner": 0.6,
    "walkway": 0.55
  },
  "seat_sources": [
    {
      "type": "slo_navi",
      "hall_id": "12345"
    }
  ],
  "event_sources": [
    {
      "type": "calendar_rules"
    }
  ],
  "notes": ["初期仮説をここに書く"],
  "calendar_rules": [
    {
      "name": "7のつく日",
      "event_type": "old_event_day",
      "prior_strength": 0.75,
      "condition": { "day_of_month": [7, 17, 27] }
    },
    {
      "name": "月末最終日",
      "event_type": "monthly_feature_day",
      "prior_strength": 0.7,
      "condition": { "last_day_of_month": true }
    }
  ]
}
```

### condition で今対応しているもの

- `day_of_month`
- `last_day_of_month`
- `month_day_equal`
- `weekdays`
- `annual_dates`

## 2. 台データを投入する

`data/templates/seat_history.csv` の列に合わせて追加する。

重要列:

- `date`
- `store_id`
- `seat_no`
- `machine_name`
- `machine_type`
- `games`
- `diff`

精度を上げる列:

- `floor_id`
- `row_id`
- `position_tags`
- `bb`
- `rb`
- `art`
- `cz`
- `first_hits`
- `direct_hits`

## 3. イベントデータを投入する

`event_history.csv` には以下を入れる。

- 旧イベント日
- 月一特定日
- 取材日
- 来店
- 新台入替
- 末尾示唆
- フロア示唆
- 機種示唆

イベント当日の予測では `event_type / intensity / confidence` がかなり効く。

## 4. 店長交代を入れる

`manager_changes.csv` に `新店長 / 店長就任 / 異動 / 新体制` を入れる。

体制変更が入ると、過去傾向をそのまま信用しすぎないようにモデルが減衰させる。

## 5. 確認コマンド

```bash
python -m pachislot_predictor list-stores
python -m pachislot_predictor predict --store-id sample_store --target-date 2026-04-20
python -m pachislot_predictor walk-forward --store-id sample_store --start-date 2026-03-01 --end-date 2026-04-01 --history-window-days 30
python -m pachislot_predictor sync-and-predict --store-id sample_store --source-date 2026-04-19
```

## 実務上のおすすめ

- 最初は `calendar_rules` を少なめに入れる
- 強い日候補は入れすぎず、実データで後から重みを学習させる
- 末尾や並びは、固定で決め打ちせず `event_history.csv` と答え合わせから寄せる

## Store-specific profile tuning

After `walk-forward` or fixed-profile benchmarking shows a stable winner, add this optional field to the store JSON:

```json
{
  "preferred_weight_profile": "machine_heavy",
  "preferred_history_window_days": 30,
  "machine_theory_strength": 0.0,
  "diversity_penalty_strength": 1.0
}
```

Supported profile values include `balanced`, `store_heavy`, `machine_heavy`, `seat_heavy`, `event_heavy`, `machine_answer_combo`, `espace_block_answer`, and `maruhan_tail_answer`. If omitted or invalid, the predictor falls back to `balanced`.

`preferred_history_window_days` controls the default learning window used by normal prediction commands. If omitted, the predictor falls back to 60 days.

`machine_theory_strength` controls how strongly the store uses `configs/machine_setting_profiles.json`. Start at `0.0`, run backtests, and only raise it when the machine-specific prior improves both `Precision@10` and `Top10平均答え合わせスコア`.

`diversity_penalty_strength` controls how strongly Top10 predictions are forced to spread across machines, tails, and blocks. Start at `1.0`. Lower it when a store repeatedly concentrates high settings in the same strong machines. Raise it when the store tends to scatter winners.

## Machine-specific setting profiles

Add or adjust machine theory in `configs/machine_setting_profiles.json`.

Each profile should include:

- `name_patterns`
- `machine_type`
- `required_games`
- `volatility`
- `theory_confidence`
- `metric_weights`
- `source_refs`
- `notes`

Keep the first version conservative. Public hall data usually does not include every high-setting indicator, so the predictor treats machine theory as a light prior and lets store trend dominate unless validation proves otherwise.
