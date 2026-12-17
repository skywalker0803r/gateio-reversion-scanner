# Gate.io Mean Reversion Scanner

Gate.io 現貨 USDT 市場的逆勢均值回歸掃描器。依 Bollinger Bands (20, 2.5σ)、Wilder RSI 14 與影線確認篩選超跌反彈及超漲回落候選，並透過 Telegram 推播。

## 功能

- 非同步掃描流動性門檻以上的 Gate.io `_USDT` 交易對
- 排除穩定幣及槓桿代幣
- 計算布林帶、Wilder RSI、上下影線比例與多因子分數
- 固定使用已收盤 K 線，避免未收盤 K 線造成未來函數
- Telegram 推播超跌與超漲各 Top 10 候選
- GitHub Actions 每 4 小時整點後第 5 分鐘執行，也支援手動觸發

本專案只讀取公開行情，不需要 Gate.io API Key。

## 本地執行

```bash
python -m pip install -r requirements.txt
cp .env.example .env
# 填入 .env 的 TELEGRAM_BOT_TOKEN 與 TELEGRAM_CHAT_ID
python -m src.main
```

## 環境變數

| 變數 | 預設值 | 說明 |
| --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | 無 | Telegram Bot token |
| `TELEGRAM_CHAT_ID` | 無 | 推播目標 chat/group ID |
| `INTERVAL` | `1h` | K 線週期 |
| `MIN_QUOTE_VOLUME_USDT` | `1000000` | 24 小時成交額門檻 |
| `BB_LEN` | `20` | 布林帶週期 |
| `BB_STD` | `2.5` | 布林帶標準差倍數 |
| `RSI_LEN` | `14` | RSI 週期 |
| `TOP_N` | `10` | 每方向顯示候選數 |

## GitHub Actions

工作流程 [.github/workflows/scan.yml](.github/workflows/scan.yml) 每 4 小時整點後第 5 分鐘執行，也可手動觸發。

請在 GitHub repository 的 `Settings → Secrets and variables → Actions → Repository secrets` 設定：

- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

完整規格與策略說明請參閱 [gate_io_telegram.md](gate_io_telegram.md)。

> 免責聲明：本專案為量化指標篩選工具，不構成投資建議。
