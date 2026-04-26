# データ源と強弱日抽出方針

## 目的

このファイルは、店別の `強い日 / 弱い日`、`強い機種 / 強い末尾 / 並び`、`店長交代などの大きな事象` を抽出するための実装方針を定義する。

対象はまず以下の4店舗とする。

- アイランド秋葉原店
- エスパス日拓秋葉原駅前店
- ビッグアップル秋葉原店
- マルハン新宿東宝ビル店

## 使うデータ源

### 1. 店舗公式サイト

役割:

- フロアマップ
- 新台入替告知
- 営業時間、抽選方法
- 店舗独自のお知らせ
- グランドオープン日、周年ヒント

確認できた例:

- アイランド秋葉原店公式サイトは `NEWS & INFORMATION` と毎日の島図掲載を持つ  
  <https://www.akiba-island.com/>
- マルハン新宿東宝ビル店公式サイトは `最新情報 / SNS / 設置機種 / 地図` を持つ  
  <https://www.maruhan.co.jp/hall/3044/>
- マルハン新宿東宝ビル店の `SNS` ページ  
  <https://www.maruhan.co.jp/hall/3044/social.html>

補足:

- フロアマップの見た目参考はアナスロを使うが、取得元は公式サイトのほうが継続運用しやすいケースがある。
- フロアマップは `日付付きスナップショット` として保存する。

### 2. 店舗公式X

役割:

- 当日 / 前日告知
- 入場案内
- 画像付き示唆
- 店長就任や人事関連の文言
- 強化機種名、版権、キャラ誕、周年、並び示唆

確認できた例:

- アイランド秋葉原店: `@akiba_island`  
  <https://x.com/akiba_island?lang=ja>
- エスパス秋葉原駅前店: `@akibaespace`  
  <https://x.com/akibaespace/with_replies>
- ビッグアップル秋葉原店: `@ba_akiba` の投稿例  
  <https://x.com/ba_akiba/status/1930973638695809303>
- マルハン新宿東宝ビル店: `@toho_maruhan` と、店長アカウントの確認例  
  <https://x.com/kochunachu/with_replies>

補足:

- X API の `Recent Search` は直近7日、`Full-Archive Search` は上位プラン前提なので、Xは `鮮度の高い補助ラベル` として扱い、取得できた投稿は自前DBへ即保存する。  
  <https://docs.x.com/x-api/posts/search/introduction>
- 画像投稿が多いため、本文だけでなく `画像OCR` を前提にする。

### 3. パチスロデータクラウド

役割:

- 店舗ごとの `スケジュール / 旧イベント日 / 月一特定日 / 来店 / 取材` の日付構造化
- 公式サイト、LINE、Twitterへの導線確認
- 取材種別の正規化

確認できた例:

- アイランド秋葉原店  
  <https://www.ps-datacloud.com/schedule/%E3%82%A2%E3%82%A4%E3%83%A9%E3%83%B3%E3%83%89%E7%A7%8B%E8%91%89%E5%8E%9F%E5%BA%97/>
- エスパス日拓秋葉原駅前店  
  <https://www.ps-datacloud.com/schedule/%E3%82%A8%E3%82%B9%E3%83%91%E3%82%B9%E6%97%A5%E6%8B%93%E7%A7%8B%E8%91%89%E5%8E%9F%E9%A7%85%E5%89%8D%E5%BA%97-224/>
- ビッグアップル秋葉原店  
  <https://www.ps-datacloud.com/schedule/%E3%83%93%E3%83%83%E3%82%B0%E3%82%A2%E3%83%83%E3%83%97%E3%83%AB%E7%A7%8B%E8%91%89%E5%8E%9F%E5%BA%97-100/>
- マルハン新宿東宝ビル店  
  <https://www.ps-datacloud.com/schedule/%E3%83%9E%E3%83%AB%E3%83%8F%E3%83%B3%E6%96%B0%E5%AE%BF%E6%9D%B1%E5%AE%9D%E3%83%93%E3%83%AB%E5%BA%97-120/>

このサイトで確認できた強み:

- `旧イベント日(6のつく日)` のような固定日が取りやすい
- `月一特定日(月末最終日)` のような月次ルールが分かる
- `月一(店長就任日)` のような人事由来の重要日も拾える
- `来店 / 取材名` が取れるため、取材種別を特徴量化しやすい

### 4. みんレポ / みんパチ

役割:

- 過去営業日の答え合わせ
- `旧イベント日` の候補補完
- 機種別、末尾別、バラエティ別の結果確認
- 一部店舗の営業特色メモ

確認できた例:

- アイランド秋葉原店  
  <https://minpachi.com/island/>
- エスパス日拓秋葉原駅前店  
  <https://minpachi.com/espace-akb/>
- ビッグアップル秋葉原店  
  <https://minpachi.com/big-apple/>
- マルハン新宿東宝ビル店の結果例  
  <https://min-repo.com/2716110/>

注意点:

- みんパチの `特徴` は有用だが、口コミベースも混じるため `参考重み` は下げる。
- みんレポの `旧イベント日` 表記は店カレンダー補完に使える。

### 5. Slo-Navi / Hall-Navi / アナスロ

役割:

- 台データ本体
- 末尾 / 並び / 塊 / 機種別傾向の答え合わせ
- フロアマップUI参考

使い分け:

- `Slo-Navi`: 台別の生データ主軸
- `Hall-Navi`: 台番まとめ、機種傾向、取材補助
- `アナスロ`: フロアマップUI参考、店全体の見せ方参考

## 店舗ごとの初期カレンダー仮説

これは `固定ルール` ではなく、初期学習用の `事前知識` として使う。

### アイランド秋葉原店

確認済みの手掛かり:

- パチスロデータクラウドで `6のつく日`、`20日`、`月末最終日` が見える  
  <https://www.ps-datacloud.com/schedule/%E3%82%A2%E3%82%A4%E3%83%A9%E3%83%B3%E3%83%89%E7%A7%8B%E8%91%89%E5%8E%9F%E5%BA%97-118/>
- みんパチでは `キャラクター誕生日 / 声優誕生日 / 祝日` に関係台が強い傾向が言及されている  
  <https://minpachi.com/island/>

初期特徴量:

- `day_is_6`
- `day_is_20`
- `is_month_end`
- `is_character_birthday_related`
- `is_holiday_related`
- `mentioned_title_in_x`

### エスパス日拓秋葉原駅前店

確認済みの手掛かり:

- パチスロデータクラウドで `6のつく日`、`7のつく日`、`25日`、`月末最終日`、`ゾロ目` が確認できる  
  <https://www.ps-datacloud.com/schedule/%E3%82%A8%E3%82%B9%E3%83%91%E3%82%B9%E6%97%A5%E6%8B%93%E7%A7%8B%E8%91%89%E5%8E%9F%E9%A7%85%E5%89%8D%E5%BA%97-231/>
- みんパチでは `6のつく日 / 7のつく日 / 11日 / 22日 / 月ゾロ / 20日 / 25日 / 月末最終日` が整理されている  
  <https://minpachi.com/espace-akb/>

初期特徴量:

- `day_is_6`
- `day_is_7`
- `day_is_11`
- `day_is_22`
- `day_is_25`
- `is_month_and_day_same`
- `is_month_end`
- `is_nearby_anniversary_day_20`
- `daily_theme_from_x`

### ビッグアップル秋葉原店

確認済みの手掛かり:

- パチスロデータクラウドで `6のつく日`、`月末最終日`、各種来店が確認できる  
  <https://www.ps-datacloud.com/schedule/%E3%83%93%E3%83%83%E3%82%B0%E3%82%A2%E3%83%83%E3%83%97%E3%83%AB%E7%A7%8B%E8%91%89%E5%8E%9F%E5%BA%97-102/>
- 公式X投稿例から `6/6` 周年色の強い運用が見える  
  <https://x.com/ba_akiba/status/1930973638695809303>
- みんパチでは `末尾` や `固まり` の示唆が言及されている  
  <https://minpachi.com/big-apple/>

初期特徴量:

- `day_is_6`
- `is_month_end`
- `is_annual_anniversary_window`
- `x_post_mentions_tail`
- `x_post_mentions_floor`
- `cluster_bias_on_same_row`

### マルハン新宿東宝ビル店

確認済みの手掛かり:

- 公式サイトに `最新情報 / SNS / 設置機種 / フロアマップ` がある  
  <https://www.maruhan.co.jp/hall/3044/>
- パチスロデータクラウドで `7のつく日` と `月一(店長就任日)` が確認できる  
  <https://www.ps-datacloud.com/schedule/%E3%83%9E%E3%83%AB%E3%83%8F%E3%83%B3%E6%96%B0%E5%AE%BF%E6%9D%B1%E5%AE%9D%E3%83%93%E3%83%AB%E5%BA%97-112/>
- みんレポ結果例では `3 / 5 / 7 / 1 / 6 / 11 / 21 / 22 / 24 / ゾロ目` が旧イベント日として列挙されている  
  <https://min-repo.com/2716110/>
- `新店長就任` 文脈で出玉傾向が大きく変わった例も確認できる  
  <https://min-repo.com/421402/>

初期特徴量:

- `day_is_1`
- `day_is_3`
- `day_is_5`
- `day_is_6`
- `day_is_7`
- `day_is_11`
- `day_is_21`
- `day_is_22`
- `day_is_24`
- `is_month_and_day_same`
- `is_manager_anniversary`
- `manager_account_posted`

## 自動抽出するイベント型

全ソースから以下の `event_type` に正規化する。

- `old_event_day`
- `monthly_feature_day`
- `anniversary`
- `manager_day`
- `manager_change`
- `guest_visit`
- `media_coverage`
- `new_machine_intro`
- `machine_recommendation`
- `tail_hint`
- `block_hint`
- `floor_hint`
- `holiday_related`
- `character_birthday_related`

## 画像OCRとキーワード抽出

Xや告知サイトは画像中心なので、画像を保存して OCR を掛ける。

抽出対象:

- 日付
- 取材名
- 機種名
- 台数
- 末尾
- フロア番号
- `全台 / 並び / 塊 / 末尾 / 角 / BOX / 島 / バラ` などの示唆語
- `周年 / 生誕 / 誕生日 / 就任 / 異動 / 新店長 / 店長` などの転換語

## LINE / メルマガの扱い

LINEやメルマガは自動取得の難易度が高い。実装では以下の優先順位にする。

1. ブラウザで読める公式告知ページを優先取得する
2. Xや告知サイトに転載された文面を取得する
3. 画像スクリーンショットを手動投入できるようにし、OCRで補う

つまり `完全自動必須` ではなく、`半自動で補完できる設計` にする。

## 店長交代など大きな事象の扱い

### 明示検知

以下の語を含む投稿や告知を `manager_change` 候補として保存する。

- `新店長`
- `店長就任`
- `店長就任日`
- `支配人`
- `異動`
- `着任`
- `赴任`
- `新体制`

### 暗黙検知

明示投稿がなくても、以下の変化が連続したら `regime_change` 候補にする。

- 強い日カレンダーが急に変わる
- 強い機種群が急に入れ替わる
- 末尾傾向が消える / 出現する
- 並び傾向の島が変わる
- 平均差枚や平均G数の分布が継続的に変化する

### 実装ルール

- `manager_change` は `change_date` と `confidence` を持つ
- `confidence >= 0.8` なら、その日以前の学習データに強い減衰をかける
- `confidence >= 0.95` なら、原則として `change_date` 以前と以後を別レジームとして扱う

## 保存テーブル

### event_occurrence

- `store_id`
- `event_date`
- `source_type`
- `source_url`
- `event_type`
- `event_name_raw`
- `event_strength_hint`
- `machine_hint`
- `tail_hint`
- `block_hint`
- `floor_hint`
- `text_body`
- `ocr_text`
- `confidence`
- `collected_at`

### store_change_log

- `store_id`
- `change_date`
- `change_type`
- `evidence_source`
- `evidence_url`
- `evidence_text`
- `confidence`
- `manual_confirmed`

## 強い日 / 弱い日の決め方

`強い日` を固定で決め打ちしない。以下の両方を満たした日を強い日に寄せる。

1. 告知上の強い根拠がある
2. 実際の結果でも平均差枚や高設定らしさが上振れる

逆に `弱い日` は、単にイベントが無い日ではなく、以下で判定する。

- 店平均差枚が店内基準を継続的に下回る
- 高設定らしい台比率が低い
- 強い日ルールが過去に機能していたのに、その日は無反応

`強い / 弱い / 普通` の3値ではなく、`day_strength_score` を連続値で持つ。

## 実装メモ

- 店ごとの固定日ルールは `初期シード` であり、最終的には実測データで上書きする
- 公式告知と実際の出玉が乖離する場合があるので、`告知だけで高評価` しない
- 店長交代や大きなレイアウト変更が見えたら、過去学習をそのまま信用しない

## Big Apple source note: 2026-04-21

- `Slo-Navi` remains the first configured source, but Big Apple currently returns no rows through the implemented detail URL route.
- `みんレポ` is now configured as a fallback `min_repo` source. It can recover historical all-seat rows from report pages, including `機種 / 台番 / 差枚 / G数 / 出率`.
- `みんレポ` may hide exact negative diffs as `-`. Store these rows with `diff=0` and `notes=min_repo_diff_missing`, and do not treat them as accurate neutral results during model evaluation.
- `PAPIMO` current pages were found, but its published terms explicitly prohibit automated extraction, so it should not be used as an automated collector unless permission or an official data route is obtained.
