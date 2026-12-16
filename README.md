# nuk-equipment-system

# nuk_equipment_system 專案結構

```text
nuk_equipment_system/
├── .env                  # 放 DB_HOST, DB_USER, DB_PASSWORD, DB_NAME, SECRET_KEY
├── requirements.txt      # 記錄安裝的套件（pip freeze > requirements.txt）
├── sql/
│   └── schema.sql        # 放關聯式綱要建表 SQL 與測試資料
├── app.py                # Flask 主程式、登入與角色權限檢查、各模組路由
├── db.py                 # PyMySQL 連線與查詢輔助函式
├── templates/            # 網頁 HTML 模板
│   ├── base.html         # 共用版面與依角色顯示的導覽列
│   ├── login.html        # 登入頁
│   ├── announcements.html # 公告中心
│   ├── equipment.html    # 設備查詢/登錄/修改
│   ├── inspections.html  # 抽查紀錄與缺失改善
│   └── disposals.html    # 報廢申請與審核
└── static/
    └── style.css         # 簡易樣式表（也可直接用 Bootstrap CDN）
```

