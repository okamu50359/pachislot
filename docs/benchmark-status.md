# ベンチマーク状況

最終更新: 2026-04-20

## 現在の基準

現時点では、以下の構成を `現ベースライン` とする。

- Slo-Navi 由来の台データ自動取得
- パチスロデータクラウド由来の `旧イベント日 / 月一特定日 / 店長就任日 / 結果ページ日付` のイベント化
- `seat_event_affinity / tail_event_affinity` を使った店傾向補正
- Top10 が同機種に偏りすぎないようにする多様化ランキング

## 店舗別 walk-forward 結果

評価期間:

- 2026-03-03 から 2026-03-15
- 学習窓 30日
- 最低学習日数 10

### アイランド秋葉原店

- `Precision@10 = 0.4385`
- `Precision@20 = 0.4615`
- `NDCG@20 = 0.9009`
- `Top10平均差枚 = 244.00`
- `Top10平均答え合わせスコア = 62.31`

メモ:

- 今のところ 4店舗中では最も安定している
- ただし目標の `Top10中 6〜7台当たり` には未到達

### エスパス日拓秋葉原駅前店

- `Precision@10 = 0.4154`
- `Top10平均差枚 = 74.62`
- `Top10平均答え合わせスコア = 59.21`

メモ:

- 店イベントは効いているが、機種判別と並び検知がまだ弱い

### マルハン新宿東宝ビル店

- `Precision@10 = 0.3615`
- `Top10平均差枚 = 370.00`
- `Top10平均答え合わせスコア = 58.30`

メモ:

- 差枚は強いが、高設定らしさの判定精度はまだ低い
- 店長就任日や体制変更の扱いをさらに強くしたい

### ビッグアップル秋葉原店

- 現時点では台データ自動取得が未対応

メモ:

- Slo-Navi のホールページは確認できるが、今の実装ルートでは日別データURLが取れていない
- 代替データ源の追加が必要

## 次に改善する項目

1. 機種別設定差ページをデータ化して `machine_setting_prior` を強化する
2. 島 / 並び / 末尾パターンの学習を店ごとに強化する
3. ビッグアップル秋葉原店の代替台データ取得元を追加する
4. `Precision@10` と `Top10平均答え合わせスコア` の両方で比較する

## アプリ化の条件

少なくとも主対象店舗で以下を安定して超えるまで、予測精度改善を優先する。

- `Precision@10 >= 0.60`
- `Top10平均答え合わせスコア >= 65`
- `Top10平均差枚` が継続して店平均を上回る

## 2026-04-21 Big Apple data-source update

Big Apple Akihabara now has a `min_repo` fallback source in addition to the existing `slo_navi` source.

- `slo_navi` hall page exists, but the current detail URL pattern still returns no seat rows for the tested 2026-02-01 to 2026-03-15 window.
- `min_repo` tag/report pages can be parsed into seat rows when reports exist. Verification: `2025-03-31` produced 470 seat rows.
- `min_repo` all-seat pages expose `machine / seat_no / diff / games / payout_rate`. Negative-result rows can show `-` instead of the exact negative diff, so those rows are stored with `diff=0` and `notes=min_repo_diff_missing`.
- The latest Big Apple `min_repo` tag data found in this route is historical, not the 2026 evaluation window. Verification: `2026-02-01` to `2026-03-15` still produced 0 seat rows and 5 event rows.
- PAPIMO has current public pages, but its terms page explicitly prohibits automated extraction, so it is not implemented as an automated collector.

Until a compliant current seat-level source is found, Big Apple should be treated as partially supported: event/calendar features are usable, historical `min_repo` seat data is usable for old backtests, but 2026 current-day seat-level prediction is not yet reliable.

## 2026-04-21 accuracy update

The first tested `answer_fit` and numeric-neighbor experiments did not improve Island's Top10 precision, so they were not activated in the default profiles.

Stable improvement applied:

- Added `preferred_weight_profile` to store configs so each store can use its empirically strongest profile without code changes.
- Set `island_akihabara` to `machine_heavy` because fixed-profile validation beat the previous walk-forward selected baseline on Top10 precision.

Island Akihabara validation window `2026-03-03` to `2026-03-15`, 30-day history:

- Previous selected-profile baseline: `Precision@10 = 0.4385`, `Top10平均答え合わせスコア = 62.31`, `Top10平均差枚 = 244.00`
- New store-preferred profile: `Precision@10 = 0.4538`, `Top10平均答え合わせスコア = 62.69`, `Top10平均差枚 = 220.45`

This is a small improvement, not yet app-release quality. Target remains `Precision@10 >= 0.60` and `Top10平均答え合わせスコア >= 65`.

## 2026-04-22 data expansion and tuning

Added `min_repo` fallback sources to Island, Espace, and Maruhan. This filled the dataset beyond the original Slo-Navi window.

Current seat-data coverage:

- `island_akihabara`: 43,123 rows, `2026-01-01` to `2026-04-20`, 110 dates.
- `espace_akihabara`: 56,574 rows, `2026-01-01` to `2026-04-20`, 109 dates.
- `maruhan_toho_shinjuku`: 73,040 rows, `2026-01-01` to `2026-04-20`, 110 dates.
- `big_apple_akihabara`: current 2026 seat-level rows are still unavailable through the compliant routes.

Added faster `compare-profiles` / `compare-profiles-all` commands. Profile comparison for all stores over 36 evaluation days now completes in about a minute instead of tens of minutes.

Recent validation window `2026-03-16` to `2026-04-20`:

- Island: `machine_heavy`, 30-day history, `Precision@10 = 0.5056`, `Top10平均答え合わせスコア = 63.91`, `Top10平均差枚 = 269.57`.
- Espace: `event_heavy`, 60-day history, `Precision@10 = 0.4667`, `Top10平均答え合わせスコア = 61.79`, `Top10平均差枚 = 127.50`.
- Maruhan Toho: `event_heavy`, 60-day history, `Precision@10 = 0.4472`, `Top10平均答え合わせスコア = 60.58`, `Top10平均差枚 = 365.28`.

Config updates:

- `island_akihabara`: `preferred_weight_profile = machine_heavy`, `preferred_history_window_days = 30`.
- `espace_akihabara`: `preferred_weight_profile = event_heavy`, `preferred_history_window_days = 60`.
- `maruhan_toho_shinjuku`: `preferred_weight_profile = event_heavy`, `preferred_history_window_days = 60`.

This moves Island to roughly Top10中5台 level, but the target remains Top10中6-7台.

## 2026-04-22 machine setting profile update

Added `configs/machine_setting_profiles.json` as the first machine-specific setting-difference catalog. The catalog stores name patterns, display names, broad machine type, required game volume, volatility, confidence, visible metric weights, source references, and notes.

Implementation policy:

- Machine theory is used as a light prior, not as the main signal.
- Store trend remains the strongest input because public seat data often lacks decisive settings indicators.
- Missing metrics are treated as neutral instead of renormalizing only the visible metrics.
- `machine_theory_strength` controls whether each store uses the prior.

Current activation:

- `island_akihabara`: disabled because the profile prior did not improve validation.
- `espace_akihabara`: enabled because validation improved slightly.
- `maruhan_toho_shinjuku`: disabled because the profile prior did not improve validation.

Recent validation window `2026-03-16` to `2026-04-20`, after machine-profile integration:

- Island: `Precision@10 = 0.5056`, `Top10平均答え合わせスコア = 63.91`, `Top10平均差枚 = 269.57`.
- Espace: `Precision@10 = 0.4694`, `Top10平均答え合わせスコア = 61.86`, `Top10平均差枚 = 127.22`.
- Maruhan Toho: `Precision@10 = 0.4472`, `Top10平均答え合わせスコア = 60.58`, `Top10平均差枚 = 365.28`.

Net result: machine-specific data currently gives a small Espace improvement while preserving the Island and Maruhan baselines. It is useful infrastructure for app machine pages, but it is not enough by itself to reach the Top10中6-7台 target.

## 2026-04-22 accuracy update: answer-fit and diversity tuning

Added two accuracy controls:

- `diversity_penalty_strength` in each store config. This controls how strongly Top10 predictions are forced to spread across machines, tails, and blocks.
- Answer-fit profiles that reuse historical close-data answer scores as light machine/seat/tail/block priors.

The diversity test showed different store behavior:

- Island improved when diversity penalty was disabled. The strongest machines should be allowed to occupy more Top10 slots.
- Espace stayed best around the existing default penalty.
- Maruhan improved with a slightly stronger diversity penalty.

Final default settings after validation:

- `island_akihabara`: `machine_heavy`, 60-day history, `diversity_penalty_strength = 0.0`.
- `espace_akihabara`: `machine_answer_combo`, 90-day history, `machine_theory_strength = 1.0`, `diversity_penalty_strength = 1.0`.
- `maruhan_toho_shinjuku`: `event_heavy`, 90-day history, `diversity_penalty_strength = 1.25`.

Recent validation window `2026-03-16` to `2026-04-20`:

- Island: `Precision@10 = 0.5306`, `Precision@20 = 0.5167`, `Top10平均答え合わせスコア = 64.66`, `Top10平均差枚 = 264.49`.
- Espace: `Precision@10 = 0.4833`, `Precision@20 = 0.4344`, `Top10平均答え合わせスコア = 62.92`, `Top10平均差枚 = 188.61`.
- Maruhan Toho: `Precision@10 = 0.4694`, `Precision@20 = 0.4458`, `Top10平均答え合わせスコア = 61.58`, `Top10平均差枚 = 362.50`.

Wider validation window `2026-02-15` to `2026-04-20`:

- Island: `Precision@10 = 0.5169`, `Precision@20 = 0.5054`, `Top10平均答え合わせスコア = 64.60`, `Top10平均差枚 = 242.26`.
- Espace: `Precision@10 = 0.4703`, `Precision@20 = 0.4405`, `Top10平均答え合わせスコア = 62.18`, `Top10平均差枚 = 152.81`.
- Maruhan Toho: `Precision@10 = 0.4615`, `Precision@20 = 0.4654`, `Top10平均答え合わせスコア = 61.79`, `Top10平均差枚 = 417.69`.

Compared with the previous recent baseline, Top10 precision improved by roughly:

- Island: `0.5056 -> 0.5306`.
- Espace: `0.4694 -> 0.4833`.
- Maruhan Toho: `0.4472 -> 0.4694`.

This is a solid improvement, but not yet the target of Top10中6-7台. Further tuning should avoid adding more hand-tuned profiles until more current dates or richer event/tweet hints are available.
