# nuk-equipment-system

國立高雄大學設備管理系統（Flask + PyMySQL + MySQL）。提供設備查詢與登錄、抽查紀錄與缺失改善追蹤、報廢申請與審核、公告發佈，並依登入者角色控管可使用的功能。

## 框架環境

- Python 3.10+
- Flask
- PyMySQL
- MySQL 8.x（也相容 MariaDB 10.x）
- python-dotenv（讀取 `.env`）

## 專案結構

nuk_equipment_system/
├── .env                  # 本機私密設定：DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME, SECRET_KEY（不進版控）
├── .env.example          # .env 範本，只放欄位名稱與範例值（進版控）
├── .gitignore            # 排除 .env、venv/、__pycache__/ 等
├── README.md             # 本說明文件
├── requirements.txt      # 套件清單（pip freeze > requirements.txt）
├── sql/
│   └── schema.sql        # 關聯式綱要建表 SQL 與測試資料
├── app.py                # Flask 主程式：登入與角色權限檢查、各模組路由
├── db.py                 # PyMySQL 連線與查詢輔助函式
├── templates/            # 網頁 HTML 模板
│   ├── base.html         # 共用版面與依角色顯示的導覽列
│   ├── login.html        # 登入頁
│   ├── dashboard.html    # 公告中心
│   ├── equipment.html    # 設備查詢/登錄/修改
│   ├── inspections.html  # 抽查紀錄與缺失改善
│   └── disposals.html    # 報廢申請與審核
└── static/
    └── style.css         # 簡易樣式表（也可直接用 Bootstrap CDN）

## 架構微調建議與團隊開發提醒

### 版控相關檔案

`.gitignore` 建議內容：

    .env
    venv/
    __pycache__/
    *.pyc
    .vscode/
    .idea/

`.env.example` 建議內容（不放真實密碼）：

    DB_HOST=127.0.0.1
    DB_PORT=3306
    DB_USER=root
    DB_PASSWORD=請改成你的密碼
    DB_NAME=nuk_equipment
    SECRET_KEY=請改成隨機字串

### 修改資料表時

1. 修改 `sql/schema.sql`（建議每張表前加 `DROP TABLE IF EXISTS`，方便重複匯入）。
2. Commit 前在組員群組通知「資料表有變動」。
3. 其他組員 pull 後，需重新匯入 `schema.sql`（注意：重新匯入會清掉本機現有測試資料）。

### 新增或更新套件時

1. 先確認虛擬環境已啟動，再 `pip install 套件名稱`。
2. 執行 `pip freeze > requirements.txt` 並一起 commit。
3. 其他組員 pull 後執行 `pip install -r requirements.txt`。

### 程式撰寫規範

- `app.py` 以註解分區（登入、公告、設備、抽查、報廢），新增路由放進對應區塊；多人協作時盡量只改自己負責的區塊。
- 所有資料庫操作透過 `db.py` 的函式，不在路由內自行建立連線。
- SQL 一律使用參數化查詢，例如 `cursor.execute("SELECT * FROM equipment WHERE id=%s", (eid,))`，不要用字串拼接。
- 密碼不明碼儲存，使用 `werkzeug.security` 的 `generate_password_hash` / `check_password_hash`。
- `SECRET_KEY` 與資料庫密碼只放 `.env`，不寫死在程式碼。
- 資料庫與資料表使用 `utf8mb4`，連線時加上 `charset="utf8mb4"`，避免中文亂碼。
- 命名一致：Python 與資料表欄位用 `snake_case`，模板檔名與路由名稱對應功能。

### Git 協作建議

- 開工前先 `git pull`，完成後再 `git push`。
- 盡量各自開分支（如 `feature/equipment`），確認沒問題再合併進 `main`。
- Commit 訊息簡短說明做了什麼，例如「新增設備登錄表單驗證」。

## 組員本機啟動步驟

### 1. 下載專案

    git clone <專案的 Git 網址>
    cd nuk_equipment_system

### 2. 建立並啟動虛擬環境

    # 建立
    python -m venv venv

    # Windows (PowerShell / CMD)
    venv\Scripts\activate

    # macOS / Linux / WSL
    source venv/bin/activate

啟動成功後，命令列前方會出現 `(venv)`。之後每次重新開啟終端機都要再啟動一次。

> Windows PowerShell 若出現「無法執行指令碼」，先執行 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` 再重試。

### 3. 安裝套件

    pip install -r requirements.txt

`requirements.txt` 至少需包含 `Flask`、`PyMySQL`、`python-dotenv`、`cryptography`（MySQL 8 預設驗證方式需要）。

### 4. 建立資料庫並匯入 schema

先確認 MySQL 已啟動，登入後建立資料庫：

    mysql -u root -p
    CREATE DATABASE nuk_equipment CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
    EXIT;

再匯入建表與測試資料：

    mysql -u root -p nuk_equipment < sql/schema.sql

若你的 `schema.sql` 開頭已包含 `CREATE DATABASE`，可省略建立資料庫那一步，並改用 `mysql -u root -p < sql/schema.sql`。

### 5. 設定 `.env`

複製範本：

    # Windows
    copy .env.example .env

    # macOS / Linux / WSL
    cp .env.example .env

用編輯器打開 `.env`，填入你本機 MySQL 的帳號、密碼與資料庫名稱（要和上一步建立的一致），`SECRET_KEY` 填一串長的隨機字元即可。`.env` 不要 commit。

### 6. 啟動伺服器

    python app.py

### 7. 開啟網址

瀏覽器開啟 http://127.0.0.1:5000 ，看到登入頁就代表成功。終端機按 `Ctrl + C` 可停止伺服器。

## 預設測試帳號

以下為範例，請依 `sql/schema.sql` 實際內容修改：

| 角色 | 帳號 | 密碼 | 說明 |
|------|------|------|------|
| 管理員 | admin | （請填入） | 可使用所有功能 |
| 審核者 | reviewer | （請填入） | 審核報廢申請、檢視抽查 |
| 一般使用者 | user | （請填入） | 查詢設備、提出報廢申請 |

## 功能模組操作說明

> 各角色可使用的功能以 `app.py` 中的權限設定為準，下列為預期行為，請依實際實作調整。

### 登入與角色權限

1. 開啟網址會先進入登入頁，輸入帳號密碼後按「登入」。
2. 登入成功後，導覽列依角色顯示可用功能；沒有權限的頁面不會出現在導覽列，直接輸入網址也會被擋下。
3. 要換帳號，先按導覽列的「登出」再重新登入。
4. 未登入時存取任何內頁，都會被導回登入頁。

### 公告中心

- 登入後的預設首頁，顯示最新公告。
- 一般使用者只能瀏覽；有發佈權限的角色可新增、編輯或刪除公告。

### 設備查詢 / 登錄 / 修改

- **查詢**：輸入設備名稱、編號、保管單位等條件搜尋，下方列表顯示結果。
- **登錄**：按「新增設備」，填寫必填欄位（如設備編號、名稱、購置日期、保管單位）後送出，編號不可與既有設備重複。
- **修改**：在列表點選該筆設備的「編輯」，修改後按「儲存」。
- 登錄與修改通常限管理員或設備管理人員，一般使用者僅能查詢。

### 抽查紀錄與缺失改善

- **建立抽查紀錄**：選擇受查設備，填寫抽查日期、結果與備註；若發現缺失，填寫缺失內容。
- **缺失改善**：被登記缺失的單位回填改善說明與完成日期；抽查人員確認後將狀態改為「已改善 / 結案」。
- 列表可依狀態（未改善、改善中、已結案）篩選，方便追蹤。

### 報廢申請與審核

- **申請**：保管單位選擇設備、填寫報廢原因後送出，狀態為「待審核」。
- **審核**：審核者在列表檢視待審核項目，選擇「核准」或「駁回」，可填寫意見。
- 核准後，該設備狀態更新為「已報廢」；已審核的申請不可重複審核。

## 常見問題排查

**1. `pymysql.err.OperationalError: (2003, "Can't connect to MySQL server...")`**

- MySQL 服務沒啟動：Windows 到「服務」啟動 MySQL；Linux/WSL 執行 `sudo service mysql start`。
- `.env` 的 `DB_HOST` 或 `DB_PORT` 錯誤。WSL 連 Windows 上的 MySQL 時，`127.0.0.1` 常不通，需改用 Windows 主機 IP。

**2. `(1045, "Access denied for user ...")`**

帳號或密碼錯誤。先用 `mysql -u 你的帳號 -p` 手動登入測試，確認 `.env` 與實際相同。

**3. `(1049, "Unknown database ...")`**

資料庫尚未建立，或 `DB_NAME` 與實際名稱不一致。回到「建立資料庫並匯入 schema」步驟。

**4. `'cryptography' package is required for sha256_password or caching_sha2_password`**

執行 `pip install cryptography`，並加入 `requirements.txt`。

**5. `ModuleNotFoundError: No module named 'flask'`（或 pymysql、dotenv）**

虛擬環境沒啟動，或套件沒裝齊。確認命令列前方有 `(venv)`，再執行 `pip install -r requirements.txt`；用 `pip -V` 確認 pip 指向專案的 `venv`。

**6. 網頁中文變成問號或亂碼**

資料庫、資料表需為 `utf8mb4`，連線時要有 `charset="utf8mb4"`。已建好的資料庫需重建並重新匯入。

**7. `The session is unavailable because no secret key was set` 或登入後馬上被登出**

`.env` 沒有 `SECRET_KEY`，或 `.env` 沒被讀到。確認 `.env` 在專案根目錄，且程式啟動前有呼叫 `load_dotenv()`。

**8. 啟動時顯示 `Address already in use`**

5000 埠被占用。關掉先前開的 Flask，或把 `app.run(...)` 的 `port` 改成其他數字（如 5001）。

**9. 改了程式碼網頁沒變**

確認 `app.run(debug=True)` 已開啟，並強制重新整理瀏覽器（`Ctrl + F5`）。

**10. 匯入 schema 時出現 `Table ... already exists`**

資料庫內已有舊資料表。若確定可清掉，執行 `DROP DATABASE nuk_equipment;` 後重建並重新匯入（會刪除所有資料）。

**11. pull 之後程式報「Unknown column」或「Table doesn't exist」**

多半是別人改了資料表。重新匯入最新的 `sql/schema.sql` 即可。

## 備註

本專案為課程專題用途。有問題請在組員群組討論。