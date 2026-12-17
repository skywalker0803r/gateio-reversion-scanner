# Gate.io 逆勢均值回歸（布林帶極端乖離 + RSI）自動掃描與 Telegram 推播機器人 - 開發藍圖計畫書

> **文件目標**：本藍圖提供完整、可直接落地的技術規格與施工步驟。將本文件放入 **`gateio-reversion-scanner`** 專案的 GitHub Codespaces 後，開發者或 AI 輔助工具可嚴格按照本藍圖建立專案、完成開發、進行本地驗證，並透過 GitHub Actions 實現每 4 小時全自動掃描與 Telegram 推播。

## 1. 系統架構與核心目標

### 1.1 專案定位與互補性

* **策略核心**：**逆勢均值回歸（Bollinger Bands `20, 2.5σ` + `RSI 14` + 影線反轉確認）**。
* **互補價值**：專為補齊前四套順勢與突破策略（維加斯通道、TTM Squeeze、海龜突破、一目均衡表）在「橫盤震盪、急殺插針反彈、急拉插針回落」中的盲區，加上籌碼面的 OI＋資金費率雷達，正式完成你的六大維度全自動量化策略矩陣。
* **全自動排程**：利用免費的 **GitHub Actions** 每 4 小時（K 線收盤後）自動觸發執行。
* **即時推播**：推播至獨立的 Telegram Bot（`TELEGRAM_BOT_TOKEN` 與 `TELEGRAM_CHAT_ID`），每次篩選出 **「超跌反彈候選（Top 10）」** 與 **「超漲回落候選（Top 10）」** 代幣。

### 1.2 技術棧（Tech Stack）

* **語言**：Python 3.11+
* **非同步網路請求**：`aiohttp` + `asyncio`（搭配 `Semaphore` 控制併發與速率限制）
* **資料處理與指標計算**：`pandas` + `numpy`（純 Python/NumPy 實作，不依賴 TA-Lib）
* **排程與部署**：GitHub Actions (`.github/workflows/scan.yml`)
* **通知管道**：Telegram Bot API (`POST https://api.telegram.org/bot<TOKEN>/sendMessage`)

## 2. 專案目錄結構

請在專案根目錄建立以下結構：

```text
gateio-reversion-scanner/
├── .github/
│   └── workflows/
│       └── scan.yml              # GitHub Actions 排程與手動觸發設定
├── src/
│   ├── __init__.py
│   ├── config.py                 # 參數集中管理 (週期、限速、標準差、RSI 門檻)
│   ├── gate_client.py            # Gate.io API v4 非同步抓取與重試機制
│   ├── strategy.py               # 布林帶、RSI、影線比例與評分邏輯
│   ├── notifier.py               # Telegram 訊息排版與推播 (含防超長分段)
│   └── main.py                   # 主程式進入點 (編排抓取 -> 計算 -> 排序 -> 推播)
├── requirements.txt              # aiohttp, pandas, numpy, python-dotenv
├── .env.example                  # 本地測試環境變數範本
├── .gitignore                    # 排除 .env, __pycache__ 等
└── README.md
```

## 3. Gate.io API v4 串接與限速規格

### 3.1 Base URL 與公開端點（免 API Key）

本專案僅讀取公開行情，**不需要**申請 Gate.io API Key。

* **Base URL**：`https://api.gateio.ws/api/v4`

#### 步驟 A：取得所有交易對與 24h 成交額（流動性初篩）

* **端點**：`GET /spot/tickers`（現貨）或 `GET /futures/usdt/tickers`（合約，可透過 `config.py` 切換）
* **過濾規則**：
  1. 僅保留以 `_USDT` 結尾的交易對。
  2. 排除穩定幣對（`USDC_USDT`, `FDUSD_USDT`, `DAI_USDT`, `TUSD_USDT`, `USDE_USDT` 等）及槓桿代幣（含 `3L`, `3S`, `5L`, `5S`）。
  3. **流動性門檻**：僅保留 24h 成交額 `quote_volume >= MIN_QUOTE_VOLUME_USDT`（預設 `1000000` USDT，可調整）之交易對。

#### 步驟 B：批量抓取 K 線資料

* **端點**：`GET /spot/candlesticks`
* **查詢參數**：
  * `currency_pair`：例如 `BTC_USDT`
  * `interval`：預設 `1h`（亦可透過環境變數切換為 `4h`）
  * `limit`：`100`（足以讓 Wilder's RSI 14 與 BB 20 完全收斂）
* **回傳格式**：`[timestamp, quote_volume, close, high, low, open, base_volume, is_closed]`
* **防未來函數（CRITICAL）**：永遠排除最後一根尚未收盤的 K 線（`is_closed == "false"`），統一使用倒數第二根已收盤 K 線（`t = -2`）作為訊號判定基準。

### 3.2 非同步併發與限速設計

* 使用 `asyncio.Semaphore(15)` 控制最大同時連線數。
* 遇到 HTTP `429 Too Many Requests` 或 `5xx` 時實作指數退避重試（Exponential Backoff），最多重試 3 次。

## 4. 核心量化邏輯與評分公式

### 4.1 指標定義

全部基於已收盤 K 線計算：

1. **布林通道（`BB 20, 2.5`）**：
   * `BB_MID` = $\text{SMA}(\text{close}, 20)$
   * `BB_STD` = $\text{STD}(\text{close}, 20, \text{ddof}=0)$
   * `BB_UPPER` = $\text{BB\_MID} + 2.5 \times \text{BB\_STD}$
   * `BB_LOWER` = $\text{BB\_MID} - 2.5 \times \text{BB\_STD}$
2. **相對強弱指標（`RSI 14`）**：採用標準 Wilder's Smoothing (`ewm(alpha=1/14, adjust=False)`)。
3. **K 線影線結構（確認力道衰竭）**：
   * 總振幅：`candle_range` = $\max(\text{high}_t - \text{low}_t, 10^{-12})$
   * 下影線比例：`lower_wick_ratio` = $\frac{\min(\text{open}_t, \text{close}_t) - \text{low}_t}{\text{candle\_range}}$
   * 上影線比例：`upper_wick_ratio` = $\frac{\text{high}_t - \max(\text{open}_t, \text{close}_t)}{\text{candle\_range}}$

### 4.2 進場觸發條件（刺穿後收回／力道衰竭確認，避免接飛刀）

#### 🟢 超跌反彈做多訊號（Oversold Reversion Long）

1. **刺穿下軌**：`low[t] < BB_LOWER[t]`（或前一根 `low[t-1] < BB_LOWER[t-1]`）
2. **收回確認**：`close[t] >= BB_LOWER[t]` **OR** `lower_wick_ratio >= 0.45`（長下影線針狀反轉）
3. **極端超賣**：`RSI[t] <= 28`（或前一根 `RSI[t-1] <= 25` 且當根勾頭向上）

#### 🔴 超漲回落做空訊號（Overbought Reversion Short）

1. **刺穿上軌**：`high[t] > BB_UPPER[t]`（或前一根 `high[t-1] > BB_UPPER[t-1]`）
2. **收回確認**：`close[t] <= BB_UPPER[t]` **OR** `upper_wick_ratio >= 0.45`（長上影線避雷針）
3. **極端超買**：`RSI[t] >= 72`（或前一根 `RSI[t-1] >= 75` 且當根勾頭向下）

### 4.3 多因子排序評分公式（Score — 選出 Top 10）

* **布林乖離深度（`z_score`）**：
  $$\text{z\_score} = \frac{|\text{close}_t - \text{BB\_MID}_t|}{\text{BB\_STD}_t}$$
* **RSI 極端程度（`rsi_extreme`）**：
  * 多頭：$\frac{35 - \text{RSI}_t}{10}$
  * 空頭：$\frac{\text{RSI}_t - 65}{10}$
* **影線反轉加分（`wick_bonus`）**：多頭取 `lower_wick_ratio * 2.0`，空頭取 `upper_wick_ratio * 2.0`
* **綜合分數**：
  $$\text{Score} = (\text{z\_score} \times 1.5) + (\text{rsi\_extreme} \times 1.5) + \text{wick\_bonus}$$

## 5. Telegram 推播訊息格式 (`notifier.py`)

使用 HTML `parse_mode`，格式簡潔、方便手機一眼掃描（並注意單則訊息 4096 字元上限，必要時分段發送）：

```html
🪃 <b>Gate.io 逆勢均值回歸雷達 (BB 2.5σ + RSI)</b>
⏰ 時間：2026-12-17 13:05 UTC+8 | 週期：1H

🟢 <b>超跌反彈候選 Top 10</b>
1. <b>BTC_USDT</b> | $101,200 | RSI 22.4 | 乖離 -2.6σ | [下影針 52%]
...

🔴 <b>超漲回落候選 Top 10</b>
1. <b>XYZ_USDT</b> | $2.45 | RSI 79.1 | 乖離 +2.8σ | [收回軌內]
...

⚠️ 免責聲明：本訊息為量化指標自動篩選結果，不構成任何投資建議。
```

## 6. GitHub Actions 自動化排程設定 (`.github/workflows/scan.yml`)

```yaml
name: Gate.io Mean Reversion Scanner

on:
  schedule:
    # 每 4 小時整點後第 5 分鐘執行 (與其他五套策略錯開)
    - cron: '5 */4 * * *'
  workflow_dispatch: # 支援手動點擊立即測試

jobs:
  scan-and-notify:
    runs-on: ubuntu-latest
    timeout-minutes: 10

    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'
          cache: 'pip'

      - name: Install dependencies
        run: |
          python -m pip install --upgrade pip
          pip install -r requirements.txt

      - name: Run Mean Reversion Scanner
        env:
          TELEGRAM_BOT_TOKEN: ${{ secrets.TELEGRAM_BOT_TOKEN }}
          TELEGRAM_CHAT_ID: ${{ secrets.TELEGRAM_CHAT_ID }}
          INTERVAL: "1h"
          MIN_QUOTE_VOLUME_USDT: "1000000"
          BB_LEN: "20"
          BB_STD: "2.5"
          RSI_LEN: "14"
          TOP_N: "10"
        run: python -m src.main
```

## 7. `requirements.txt` 清單

```text
aiohttp>=3.9.0
pandas>=2.1.0
numpy>=1.26.0
python-dotenv>=1.0.0
```

## 8. Codespaces 按圖施工步驟（Checklist）

1. **建立檔案**：依照第 2 節目錄結構建立所有檔案與 `requirements.txt`。
2. **實作 `src/config.py`**：讀取環境變數與預設參數。
3. **實作 `src/gate_client.py`**：使用 `aiohttp` 抓取 `/spot/tickers` 與 `/spot/candlesticks`（`limit=100`），內建 `Semaphore(15)` 與 `429` 指數退避重試。
4. **實作 `src/strategy.py`**：實作布林帶（`20, 2.5σ`）、Wilder's `RSI 14`、上下影線比例、反轉條件與多因子評分排序。
5. **實作 `src/notifier.py`**：格式化 HTML 訊息並發送至 Telegram Bot API。
6. **實作 `src/main.py`**：串接完整流程並加上 `logging`。
7. **本地驗證**：在 Codespaces 設定 `.env` 後執行 `python -m src.main`，確認手機順利收到推播。
8. **上線部署**：Push 至 GitHub，於 **Settings → Secrets and variables → Actions → Repository secrets** 填入 `TELEGRAM_BOT_TOKEN` 與 `TELEGRAM_CHAT_ID`，至 **Actions** 頁面手動觸發 **Run workflow** 完成首次雲端驗證。