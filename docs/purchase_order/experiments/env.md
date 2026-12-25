# 評価・実行の環境（2026-12-25 確認）

| 項目 | 値 |
|---|---|
| リージョン | `ap-northeast-1`（東京） |
| Nova Micro | `apac.amazon.nova-micro-v1:0`（`converse` 疎通確認済み） |
| Nova Lite | `apac.amazon.nova-lite-v1:0`（`converse` 疎通確認済み） |
| その他確認できた推論プロファイル | `apac.amazon.nova-pro-v1:0` / `global.amazon.nova-2-lite-v1:0` / `jp.amazon.nova-2-lite-v1:0` |
| 単価（USD / 100 万トークン、`ap-northeast-1` オンデマンド） | Micro 入力 0.042・出力 0.168 ／ Lite 入力 0.072・出力 0.288（https://aws.amazon.com/bedrock/pricing/ 、2026-12-25 時点。東京リージョン価格） |
| Converse の上限（1 分あたりの要求数・トークン数） | 講座アカウントの `Student` ロールでは SCP により `servicequotas:ListServiceQuotas` が拒否されるため実値は参照不可。AWS 公式ドキュメントの `ap-northeast-1` クロスリージョン推論デフォルト値は Nova Micro / Lite ともに **400,000 トークン / 分（TPM）**（入力＋出力合計） |
| 推論設定（ベースライン） | `temperature=0`、`maxTokens=512`（変更した場合は実験記録に明記） |
