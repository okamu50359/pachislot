# pachislot

設計の起点になる資料を先に追加しています。

- [データ源と強弱日抽出方針](docs/data-source-and-event-strategy.md)
- [次日予測モデル仕様](docs/prediction-model-spec.md)
- [店舗追加ガイド](docs/store-extension-guide.md)
- [ベンチマーク状況](docs/benchmark-status.md)

今は `予測エンジンの土台` まで入っています。

## できること

1. 店舗設定JSONの読み込み
2. 台データCSVとイベントCSVの読み込み
3. 次日予測スコアの算出
4. 過去日のバックテスト
5. 過去30日窓をずらす walk-forward 最適化
6. 最新閉店データの自動取得から翌日予測
7. 後から店舗を追加できる設定駆動構成

## コマンド例

```bash
python -m pachislot_predictor list-stores
python -m pachislot_predictor predict --store-id island_akihabara --target-date 2026-04-20
python -m pachislot_predictor backtest --store-id island_akihabara --start-date 2026-03-01 --end-date 2026-04-01
python -m pachislot_predictor walk-forward --store-id island_akihabara --start-date 2026-03-01 --end-date 2026-04-01 --history-window-days 30 --save-json output/island_walk_forward.json
python -m pachislot_predictor sync-and-predict --store-id island_akihabara --source-date 2026-04-19
python -m pachislot_predictor sync-range-all --start-date 2026-02-01 --end-date 2026-03-15
python -m pachislot_predictor walk-forward-all --start-date 2026-03-03 --end-date 2026-03-15
python -m pachislot_predictor compare-profiles --store-id island_akihabara --start-date 2026-03-16 --end-date 2026-04-20
python -m pachislot_predictor compare-profiles-all --start-date 2026-03-16 --end-date 2026-04-20
python -m pachislot_predictor list-machine-profiles
python -m pachislot_predictor list-machine-profiles --machine-name "L東京喰種"
```

## データ入力

- `data/templates/seat_history.csv`
- `data/templates/event_history.csv`
- `data/templates/manager_changes.csv`

## 次の実装順

1. 実データ取得元の拡充
2. OCR/告知抽出
3. 機種別設定差データ投入
4. X / 告知サイトの自動取り込み強化
5. Androidアプリ用API/ローカルDB設計

## 補足

- `walk-forward` は、過去30日などの窓をずらしながら前日までのデータだけで翌日を予測し、重みプロファイルを選ぶためのコマンドです
- `sync-and-predict` は、Slo-Navi由来の閉店データを自動取得し、設定済みの店カレンダーイベントを使って翌日予測を出すコマンドです
- `sync-range-all` は、設定済みの全店舗について過去データを一括取得するコマンドです
- `walk-forward-all` は、設定済みの全店舗について walk-forward の結果を JSON で保存するコマンドです
- 告知サイトやXの自動収集は、サイト側の制限や構造変更の影響を受けるため、今は `台データ自動取得 + 店カレンダー自動反映` を先に入れています
- `ps_datacloud` 由来の `旧イベント日 / 月一特定日 / 店長就任日 / 結果ページ日付` もイベント履歴へ反映するようにしています
