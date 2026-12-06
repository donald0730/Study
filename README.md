# AI 自學與 PDF 課件解構 App (Phase 1 MVP)

專為大學生設計的高效率 AI 自學與 PDF 課件解構 App，解決「沒時間上課、100頁厚重 PDF 看不懂、傳統 AI 總結太水」的痛點。

## 技術棧
- 前端：Python Streamlit
- PDF 處理：pypdf / pdfplumber
- AI 引擎：DeepSeek API (OpenAI SDK 相容格式)
- 語言：繁體中文

## 安裝與執行

```powershell
# 1. 建立虛擬環境
python -m venv .venv

# 2. 啟動虛擬環境 (PowerShell)
.venv\Scripts\Activate.ps1

# 3. 安裝依賴
pip install -r requirements.txt

# 4. 設定 Supabase 環境變數（選用）
copy .env.example .env

# 5. 啟動 App
streamlit run app.py
```

每位使用者在 App 側邊欄自行輸入自己的 DeepSeek API Key。金鑰只保留在該使用者目前的 Streamlit session，不要放入 `.env`、Streamlit Secrets 或 GitHub。

### 本機畫面與登入還原

App 會在目前瀏覽器的 `localStorage` 保存最近使用的頁面、逐頁家教的完整對話上下文（包括傳給 AI 的講義頁面文字、回覆和作答）、部分學習畫面內容和 30 日登入憑證，方便重新載入後接續使用。保存內容只留在該瀏覽器，不會跨裝置同步，也不會保存登入密碼或 DeepSeek API Key；本機資料未加密，請勿在共用或他人可解鎖的裝置使用。清除瀏覽器中此網站的資料會移除保存的畫面與登入憑證，之後需重新登入。網路中斷時，已保存的畫面仍可查看，但需要雲端的功能須待連線恢復後才能繼續。

## Supabase 逐頁進度欄位

若 Supabase 已經建立 `pdf_records`，請在 Supabase SQL Editor 執行一次以下 SQL，新增逐頁學習進度欄位並刷新 API schema cache：

```sql
ALTER TABLE pdf_records ADD COLUMN IF NOT EXISTS last_page INTEGER DEFAULT 1;
NOTIFY pgrst, 'reload schema';
```

雲端部署只需在 Streamlit Secrets 設定 `SUPABASE_URL`、`SUPABASE_ANON_KEY`、`SUPABASE_SERVICE_ROLE_KEY` 和 `APP_PASSWORD`。不要設定共用的 `DEEPSEEK_API_KEY`；使用者會在 App 內輸入自己的 key。有 Supabase 設定時，App 會預設連線雲端資料庫；未設定時則使用本機 SQLite。

```toml
SUPABASE_URL = "https://your-project.supabase.co"
SUPABASE_ANON_KEY = "your-supabase-anon-key"
SUPABASE_SERVICE_ROLE_KEY = "your-supabase-service-role-key"
APP_PASSWORD = "your-app-password"
```

### 私人 PDF 雲端儲存

在 Supabase Dashboard 的 **Storage** 建立名為 `study-pdfs` 的 **Private** bucket。App 透過伺服器端的 `SUPABASE_SERVICE_ROLE_KEY` 上傳、下載及刪除 PDF，因此不需要為 `anon` role 開放 bucket policy。Service role key 有完整權限，只能放在本機 `.env` 或部署平台的 Secrets，絕不可提交到 GitHub。

舊有 Supabase 課件記錄若仍指向舊主機的本機檔案，請重新上傳相同 PDF；App 會將檔案遷移至 bucket，並保留原有學習記錄。

## 核心功能 (Phase 1)
1. **PDF 深度解析**：上傳課件 PDF，自動萃取文字與切塊，保留頁碼來源追蹤。
2. **全景知識圖譜**：DeepSeek 產生每個章節的核心定義、公式、邏輯推導、3 個刁鑽陷阱，拒絕籌筆一擋而過的摘要。
3. **蘇格拉底深度展開**：點擊任意知識點，AI 用大白話或比喻解釋，最後留一個反問問題確認理解。
4. **考前自測卷**：自動生成選擇題與觀念問答題，附詳細解析與出處頁碼。
5. **逐頁家教追問**：以同一段對話逐頁教學，保留之前的講義、教學、作答及追問紀錄；按順序整合同一主題、互相比較的概念或連續步驟頁，並以英文練習測試理解。章節複習的 3 題選擇題會先隱藏答案，提交作答後才顯示答案和解析。

## 資料夾結構
```
ai_selfstudy_app/
├── app.py
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
└── src/
    ├── __init__.py
    ├── pdf_parser.py
    ├── deepseek_client.py
    └── prompts.py
```