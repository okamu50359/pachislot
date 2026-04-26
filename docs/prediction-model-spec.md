# 次日予測モデル仕様

## 目的

過去1か月を中心に店データを読み込み、`次の日に勝率が高そうな台` を台番順ではなく `期待度順` に並べる。

ここでの `勝率` は単純なプラス差枚だけではなく、`高設定らしさ` を含んだ総合評価とする。

## 基本方針

最終予測は `店傾向を最重要` に置く。

理由:

- ネット上だけでは機種別設定判別に必要な示唆が欠ける日がある
- 店の特定日、周年、取材、店長交代、強い機種ローテの影響が大きい
- 同じ機種でも店ごとに配分癖がかなり違う

そのため、予測は以下の3階層で作る。

1. `店スコア`
2. `機種スコア`
3. `台位置スコア`

## 日次で使う期間

- 主要学習窓: `D-30` から `D-1`
- 補助履歴窓: `D-60` から `D-31`
- 直近補正窓: `D-7` から `D-1`

予測対象日を `D` とする。

## 正解ラベルの作り方

実際の設定は基本的に外から見えないため、閉店時データから `高設定らしさラベル` を作る。

### seat_answer_score

`seat_answer_score` は 0 から 100 の連続値にする。

```text
seat_answer_score
= 0.45 * machine_close_fit
+ 0.30 * normalized_diff_score
+ 0.15 * play_volume_confidence
+ 0.10 * store_day_relative_rank
```

### 1. machine_close_fit

機種別の設定差ページと、全6 / 虹 / 6確系の教師データから作る。

主な入力:

- BB
- RB
- ART / AT
- CZ
- 初当たり
- 直撃
- 小役
- 設定示唆系の出現率

注意:

- `初当たり` は機種ごとに定義が違うので、共通列にせず `machine_rule` で派生計算する
- 観測できない示唆は重みを下げる

### 2. normalized_diff_score

差枚の絶対値をそのまま使わず、機種の荒さを補正して標準化する。

```text
normalized_diff_score
= sigmoid((seat_diff - machine_median_diff) / machine_diff_scale)
```

これで荒いAT機だけが過大評価されるのを防ぐ。

### 3. play_volume_confidence

回転数が少ない日は判別不能になりやすいので、サンプル量で信頼度を付ける。

```text
play_volume_confidence
= min(1.0, total_games / machine_required_games)
```

`machine_required_games` の初期値:

- Aタイプ: 5000
- ノーマル寄りBT: 4500
- AT / ART: 3500
- 荒波AT: 3000

### 4. store_day_relative_rank

同じ日の同店内で、どのくらい上位の結果だったかを見る。

- 日によって全体配分が違うため、相対順位を入れる
- 店全体が弱い日でも、その日の上位台を拾える

## 機種別重要度の作り方

機種別ページと実戦ラベルから、観測可能な指標の重要度を作る。

```text
machine_factor_weight
= 0.45 * theory_gap
+ 0.35 * label_consistency
+ 0.20 * observability
```

### theory_gap

設定1と設定6の差の大きさ。

### label_consistency

全6 / 虹 / 6確データで、その指標がどれだけ高設定側へ寄るか。

### observability

ネットで実際に取得できるか。

## 次日予測スコア

最終予測スコアは `店 > 機種 > 台位置` の順に効かせる。

```text
pred_score
= w_store   * store_score
+ w_machine * machine_score
+ w_seat    * seat_score
```

初期重みは固定ではなく、機種タイプで可変にする。

### 初期重み

- Aタイプ: `store 0.45 / machine 0.35 / seat 0.20`
- 中間タイプ: `store 0.55 / machine 0.25 / seat 0.20`
- 荒波AT: `store 0.65 / machine 0.20 / seat 0.15`

## store_score

```text
store_score
= 0.28 * calendar_strength
+ 0.22 * announcement_strength
+ 0.18 * store_machine_affinity
+ 0.14 * tail_pattern_score
+ 0.10 * block_pattern_score
+ 0.08 * regime_stability_score
```

### calendar_strength

その店で強かった日付ルールの強さ。

例:

- `6のつく日`
- `7のつく日`
- `月末`
- `月ゾロ`
- `周年前後`
- `店長就任日`

`強い日 / 弱い日` は平均差枚だけで決めず、以下を合成する。

- 店平均差枚
- 高設定らしい台比率
- 機種別の当たり数
- 末尾 / 並びの再現性

### announcement_strength

当日の公式発信や取材の強さ。

入力例:

- 公式X投稿数
- 告知画像の有無
- 機種名明記
- 台数明記
- `全台 / 並び / 末尾 / BOX / 島` などの示唆語
- 来店 / 取材ランク

### store_machine_affinity

その店で、その機種が強くなりやすいか。

入力例:

- 過去30日での機種別プラス率
- 特定日だけ強いか
- 新台導入後何日目か
- 増台後何日目か

### tail_pattern_score

末尾の再現性。

入力例:

- 過去30日の強い末尾頻度
- 特定日と末尾の組み合わせ
- X / 告知文面の末尾示唆

### block_pattern_score

並び、塊、島、角、通路側などの再現性。

入力例:

- 隣接3台 / 4台 / 5台の高スコア出現率
- 島端と中央の差
- フロア別の強さ

### regime_stability_score

店長交代や方針転換の有無。

- 変化直後は `不安定` としてスコアの信頼度を下げる
- 変化後に新しい傾向が見えたら、古い傾向を早めに捨てる

## machine_score

```text
machine_score
= 0.50 * machine_setting_prior
+ 0.20 * machine_recent_shape
+ 0.20 * machine_store_synergy
+ 0.10 * machine_lifecycle
```

### machine_setting_prior

機種別ページで分かる設定差と、全6 / 虹 / 6確教師データから作る。

### machine_recent_shape

直近の出方。

入力例:

- 過去7日間の機種別平均差枚
- 勝率
- 平均G数
- 高設定らしい台の比率

### machine_store_synergy

その店でその機種が特定日に強いか。

### machine_lifecycle

導入日や増台、減台、撤去前の時期補正。

- `新台初週`
- `増台3日以内`
- `撤去前の回収傾向`

## seat_score

```text
seat_score
= 0.35 * seat_history_score
+ 0.25 * adjacency_score
+ 0.20 * floor_position_score
+ 0.20 * recent_reset_score
```

### seat_history_score

同じ `台番 x 機種 x レイアウト期間` の過去傾向。

### adjacency_score

隣接台や島単位の強さ。

### floor_position_score

角、通路側、エスカレーター前、円卓周辺など、位置の強弱。

### recent_reset_score

直近で強かった反動や、逆に据え置き傾向を調整する。

## 台番の扱い

台番は固定IDとして信用しない。

保存単位:

- `floor_snapshot`
- `seat_snapshot`
- `seat_machine_assignment`

1つの台番でも機種が変わったら別系列として扱う。

## バックテスト

`予測して終わり` ではなく、毎日答え合わせして重みを更新する。

### 検証対象期間

- まず `半月前から2か月前` の期間で疑似本番検証を回す
- 具体的には、ある日 `D` を予測するとき `D-1` 以前だけで作る
- `D` の閉店データは答え合わせにのみ使う

### 1日ごとの検証手順

1. `D-60` から `D-1` までのデータで特徴量を作る
2. `D` の朝時点で `pred_score` を出す
3. `D` の閉店後に `seat_answer_score` を作る
4. 予測順位と答えを比較する
5. 重みを微調整する

### 主評価指標

- `Precision@10`
- `Precision@20`
- `NDCG@20`
- `Top10平均差枚`
- `Top10平均seat_answer_score`
- `特定日だけ / 通常日だけ` の分割成績

### 合格ラインの初期案

アプリ着手の条件は、少なくとも以下を安定して超えること。

- `Precision@10 >= 0.50`
- `Top10平均差枚 > 店全体平均差枚`
- `特定日` と `通常日` の両方で極端に崩れない
- 直近14日で評価が急落していない

このラインを満たすまでは、`予測モデル改善` を優先し、アプリ画面づくりを後回しにする。

## 重み更新ルール

最初は手設計で始めて、毎日の答え合わせで調整する。

### 更新対象

- 店カレンダー重み
- 告知の強さ重み
- 末尾 / 並び重み
- 機種別指標の重み
- 店長交代後の減衰率

### 更新方法

初期はシンプルに `座標降下 + グリッド探索` でよい。

理由:

- 何が効いたかを説明しやすい
- アプリ内で根拠表示しやすい
- ブラックボックス化を防げる

データ量が増えたら次段階で `LightGBM Ranker` などへ移行する。

## 店長交代後の学習ルール

`manager_change` や `regime_change` が出たら、古いデータの重みを強く落とす。

```text
historical_weight
= exp(-days_from_target / half_life)
```

初期値:

- 通常時 `half_life = 30`
- 店長交代直後 `half_life = 10`

明示的な `新店長 / 店長就任` が取れた場合は、前レジームを別モデル扱いにしてもよい。

## アプリに見せる根拠

最終的にアプリでは、各台のスコアに対して以下を表示できるようにする。

- `店が強い日補正`
- `機種的に高設定判別しやすい`
- `この店でこの機種が強い`
- `末尾候補`
- `並び候補`
- `店長交代後で不確実`

つまり `なぜその台を推したか` を必ず残す。

## 実装メモ

- 最初からAI一本にしない
- まずは説明可能なスコアリングで始める
- 毎日答え合わせして、効かない要素は削る
- `高精度になったと判断した時点でアプリ化` に移る

## 機種別設定差データ

機種別の設定差は `configs/machine_setting_profiles.json` に保存する。
アプリ側の機種別ページでも同じファイルを参照できるように、予測用の重みだけでなく表示名、機種名パターン、参照元メモ、説明メモも残す。

各プロファイルで持つ主な項目:

- `name_patterns`: 台データ内の機種名とマッチさせる文字列
- `machine_type`: `a / bt / hybrid / art / at` の大分類
- `required_games`: 判別に必要な目安ゲーム数
- `volatility`: 荒さ。荒い機種ほど機種理論の効き方を弱める
- `theory_confidence`: ネット上の公開データだけで使える度合い
- `metric_weights`: `games / diff / bb / rb / art / cz / first_hits / direct_hits` の重要度

重要な方針:

- 店舗傾向を最優先し、機種別理論は軽い補助情報として使う
- 公開データに存在しない指標は中立扱いにして、見えている指標だけで過剰補正しない
- 店舗ごとに `machine_theory_strength` を持ち、バックテストで改善した店舗だけ有効化する
- 現時点ではエスパス秋葉原のみ有効、アイランド秋葉原とマルハン新宿東宝ビル店は回帰を避けるため無効

## 精度改善メモ

Top10予測では「強い機種へ寄せるべき店」と「候補を散らすべき店」が違う。
そのため店舗ごとに `diversity_penalty_strength` を持たせる。

現在の採用方針:

- アイランド秋葉原は強い機種に寄せた方が良いため `0.0`
- エスパス秋葉原は標準の散らし方が良いため `1.0`
- マルハン新宿東宝ビル店はやや散らした方が良いため `1.25`

また、過去日の閉店データから作った `answer_score` を、機種・台番・末尾・ブロックごとの適合度として軽く再利用する。
ただし直近期間だけに合わせると過学習しやすいため、`2026-03-16` から `2026-04-20` の直近期間だけでなく、`2026-02-15` から `2026-04-20` の広めの期間でも崩れない設定だけを採用する。
