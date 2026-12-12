# 設定、部署與排查

安裝與第一次啟動見 [README](../README.md#快速開始)。這份文件說明環境變數、資料放在哪裡、儀表板 API、更新程序，以及常見問題的處理方式。

## 環境變數

程式從專案根目錄的 `.env` 載入環境變數。完整空值範例見 [README](../README.md#快速開始)；此頁只列程式實際支援的主要欄位，不把尚未實作的設定當成可用功能。

| 欄位 | 用途與預設 |
| --- | --- |
| `DISCORD_TOKEN` | 必填；Discord 登入 |
| `STORAGE_BACKEND` | `json` 或 `mysql`；未設定預設 `json`，正式部署明確設為 `mysql` |
| `STORAGE_ROOT` | 文件路徑的根目錄；未設定以程序工作目錄為準 |
| `MYSQL_HOST`／`MYSQL_PORT` | 預設 `127.0.0.1`／`3307` |
| `MYSQL_USER`／`MYSQL_PASSWORD`／`MYSQL_DATABASE` | MySQL 模式的專用帳號及資料庫 |
| `GENSHIN_ENCRYPTION_KEY` | 帳號 Cookie 與 SKPORT 帳號憑證的加密金鑰；已有密文時不可替換 |
| `GITHUB_TOKEN` | 選用；GitHub 認證查詢 |
| `BLACKLIST_API_KEY` | 外部黑名單查詢 |
| `MORI_BLACK_TOKEN` | Mori.black 共享黑名單的 token（擁有者權限，接受申訴時可撤銷紀錄）；未設定則不查 |
| `MORI_BLACK_URL` | 選用；預設 `https://botweb.shizune.life/api/mori/v1` |
| `BOT_API_ENABLED` | 預設 `false`；設為 `true` 才啟動儀表板 API |
| `BOT_API_HOST`／`BOT_API_PORT` | 預設 `127.0.0.1`／`8080` |
| `BOT_API_SECRET` | 啟用 API 時至少 32 字元，與網站伺服器設定一致 |
| `BOT_REGION`／`BOT_VERSION` | 狀態頁的公開標籤 |

Bot 的一般文字指令前綴由 `src/bot.py` 設為 `!`，部分功能另有專用前綴。`COMMAND_PREFIX`、`DATABASE_PATH`、`BACKUP_INTERVAL` 並不是目前共用的環境設定介面。

## 業務設定

使用 Discord 指令或網站儀表板修改設定，兩者都透過 Service 保存。MySQL 模式不應編輯保留的 JSON 檔案來改設定。

| 邏輯文件鍵 | 內容 |
| --- | --- |
| `data/storage/management.json` | 倉庫追蹤、歡迎訊息、自動角色 |
| `data/storage/github_watch.json` | 通用 GitHub 監控與進度 |
| `data/storage/pets/` | 夥伴：每位成員一份文件，加上排行榜摘要 `_index.json` |
| `data/storage/endfield_bindings.json` | 成員綁定的終末地 UID，以及加密後的 SKPORT 帳號憑證 |
| `data/cache/endfield_store/` | Enka.Network 的終末地名稱資料表快取（每天更新） |
| `data/storage/anti_spam_settings.json` | 防刷屏、白名單、信任與封鎖網域、防破壞信任名單 |
| `data/storage/anti_spam_lockdowns.json` | 封鎖中的伺服器、各頻道原本的發言權限與自動解除時間 |
| `data/storage/anti_nuke_strips.json` | 防破壞拔除的身分組（供 `nuke_restore` 還原） |
| `data/storage/global_bans.json` | `global_ban` 在各伺服器由 BOT. 做的封禁與來源清單 |
| `data/storage/age_guard.json` | 年齡守門員 |
| `data/storage/tickets.json` | 工單設定、計數器與記錄 |
| `data/storage/temp_voice.json` | 暫時語音設定與頻道記錄 |
| `data/storage/log_channels.json` | 訊息及審計日誌共用頻道設定 |
| `data/storage/genshin_accounts.json` | 加密帳號設定 |

這些路徑在 MySQL 模式是 `documents.path` 的鍵，資料保存於 MySQL；JSON 模式才使用實體文件。運作歷史、快取、指標與審計事件使用獨立資料表，見 [README](../README.md)。

## 儀表板 API

實作見 [`DashboardAPI.create_app()`](../src/cogs/core/dashboard_api.py)。API 預設不啟用；本機預設位址為 `127.0.0.1:8080`。啟用設定見上方的[環境變數](#環境變數)。

所有路由都需要共享密鑰，使用 `Authorization: Bearer ...`，或相容的 `X-Bot-Secret`。若提供 Authorization，會優先驗證該值。密鑰只放網站伺服器環境，不放瀏覽器程式。沒有驗證時回傳 401；Bot 尚未就緒時，除狀態路由外回傳 503。

| 方法 | 路由 | 用途 |
| --- | --- | --- |
| GET | `/guilds` | 伺服器清單 |
| GET | `/status` | 公開安全欄位的即時運作狀態 |
| GET | `/status/history` | 運作歷史 |
| GET／POST | `/account` | 個人綁定查詢及修改 |
| GET | `/guilds/{guild_id}/resources` | 頻道與角色 |
| POST | `/guilds/{guild_id}/checks` | 設定檢查 |
| GET／PATCH | `/guilds/{guild_id}/settings` | 讀取或保存一個設定區段 |
| POST | `/guilds/{guild_id}/panel` | 部署工單面板 |

個人資料與單一伺服器操作還需要 `X-Discord-User`。網站伺服器須從已驗證登入取得使用者 ID；管理路由會再次向 Discord 查詢成員並檢查 `manage_guild`。

PATCH 設定請求包含 `section`、`values` 與先前讀取的 `revision`；版本衝突回傳 409，參數錯誤回傳 400。設定資料寫入與保存交由公開 Service 方法完成，設定文件只接受該區段宣告的欄位。

網站部署在 Vercel，網站伺服器透過 Tunnel 呼叫本機 API。公開網站域名指向網站前端，Tunnel 使用獨立 API 子網域。API 根路徑直接由瀏覽器開啟且未帶密鑰時回傳 Unauthorized 屬預期結果；不能以取消 API 驗證解決。

## 更新程序

目前部署是 Windows 本機機器人與 Oracle MySQL，加上 Vercel 網站與 Cloudflare Tunnel。CI 只執行測試與品質檢查，不會重啟本機機器人、部署網站或安裝 MySQL。

1. 檢查變更是否涉及資料、環境變數或依賴；停止機器人後再更新。
2. 更新程式及依賴，保留 `.env`、使用者資料、加密金鑰與備份。
3. 若涉及儲存遷移，依 [README](../README.md#快速開始) 備份、搬移與核對。已完成遷移的正常程式更新不必重跑舊快照搬移。
4. 從根目錄執行 `python -m src.main`，確認儲存檢查、Cog 載入及 Discord 登入成功。
5. 啟用儀表板時，檢查網站伺服器與本機 API 的密鑰及 Tunnel API 網址是否一致。

本機啟動流程只有在 Windows、MySQL 主機為本機、連接埠為 3307，且 `%LOCALAPPDATA%\NewBotMySQL\start-mysql.ps1` 存在時，才會嘗試啟動該 Oracle 實例；其他安裝方式需自行啟動資料庫。不要影響另外運行的 XAMPP 資料庫。

`bot.lock` 用於檢查重複程序。先確認記錄的程序是否仍存在，不能直接刪檔並開第二個 Bot。

### 網站與 Tunnel

網站和機器人使用不同倉庫。機器人 Python 修改需要重啟本機 Bot；不會自動部署網站。固定的 Cloudflare Tunnel API 子網域不必每次換網址，但本機資料庫、Bot、Tunnel 程序與網路仍需運行。

## 故障排查

先從專案根目錄確認 `python --version` 至少為 3.11，並使用同一個虛擬環境安裝 `requirements.txt`。啟動命令是 `python -m src.main`，不可直接執行 `src/main.py`。

### 啟動失敗

- 缺少 `DISCORD_TOKEN`：檢查根目錄 `.env` 與執行目錄，不要把 Token 貼入日誌。
- MySQL 連線失敗：核對 `MYSQL_HOST`、`MYSQL_PORT`、資料庫程序與專用帳號權限。失敗時不會回退舊 JSON。
- 遷移未驗證：停止所有寫入，按 [README](../README.md#快速開始) 進行備份、遷移與內容核對；不能自行偽造驗證標記。
- 缺少原加密金鑰：恢復原 `GENSHIN_ENCRYPTION_KEY`；新金鑰不能解密舊 Cookie。
- Cog 載入失敗：讀取第一個模組錯誤，檢查依賴與 `setup(bot)`。載入清單是自動掃描，不應手動加另一份列表。
- 重複程序：核對 `bot.lock` 的 PID，先關閉原實例；不要一邊寫正式資料一邊啟動第二個 Bot。

### 心跳或互動逾時

`heartbeat blocked` 表示 Discord 事件迴圈沒有及時處理心跳。新增同步儲存操作應使用 `run_storage()`，外部網路操作設定逾時；不要在事件處理中使用同步等待。檢查系統記憶體與其他長時間運算，不能只隱藏日誌。

`Unknown interaction` 可能是首次回覆超過 Discord 的互動時限。耗時處理前先 defer，之後使用 followup；不要重複首次回覆。

### GitHub 限流

核對 `GITHUB_TOKEN` 是否已載入，並確認其他程序是否共用同一帳號額度。現有快取、ETag 與冷卻會減少重複請求；遵循回應中的限流等待時間，重啟程序會重置記憶體冷卻而不會增加額度。

### 儀表板 Unauthorized

API 要求伺服器端共享密鑰；瀏覽器直接開啟 API 根路徑時沒有密鑰。核對網站域名是否指向 Vercel、API 子網域是否指向本機 `127.0.0.1:8080`，以及網站伺服器的密鑰是否一致。

### 保存失敗

設定寫入失敗應顯示錯誤，原快取與已保存資料不應改變。恢復磁碟或資料庫後重新提交；不要把未確認的畫面狀態當成保存成功。修改此流程時執行 [貢獻指南](../CONTRIBUTING.md#資料遷移與測試隔離)的一般與 MySQL 整合測試。

密碼、Token、Cookie、金鑰與使用者資料不得提交 Git。
