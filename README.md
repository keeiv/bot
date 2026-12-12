<div align="center">

[EN](docs/README.en.md) | **繁中**

<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo/bot-logo-wordmark-light.png">
    <img src="assets/logo/bot-logo-wordmark.png" alt="BOT." width="320">
  </picture>
</h1>

**一隻會顧門、會招呼客人、還會順手收拾的 Discord 機器人。**

防洗版與管理、歡迎與自動身分組、臨時語音、工單、小遊戲與成就、HoYoLAB／終末地／GitHub 整合、檔案工具，<br>
以及一個可以在網站上完成設定的儀表板。

[![CI](https://github.com/keeiv/bot/actions/workflows/ci.yml/badge.svg)](https://github.com/keeiv/bot/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%E2%80%933.13-3776AB)
![discord.py](https://img.shields.io/badge/discord.py-2.7-5865F2)
![License](https://img.shields.io/badge/license-AGPL--3.0--only-F99549)

[網站與儀表板](https://botweb.shizune.life) ·
[功能一覽](#功能一覽) ·
[快速開始](#快速開始) ·
[開發指南](docs/DEVELOPMENT.md) ·
[設定與排查](docs/operations.md)

</div>

## 目錄

- [功能一覽](#功能一覽)
- [快速開始](#快速開始)
- [終端機控制台（Windows）](#終端機控制台windows)
- [權限](#權限)
- [運作方式](#運作方式)
- [資料與儲存](#資料與儲存)
- [專案結構](#專案結構)
- [參與貢獻](#參與貢獻)
- [授權](#授權)

## 功能一覽

| 範圍 | 做什麼 | 主要指令 |
| --- | --- | --- |
| 防護與管理 | 13 種偵測（含跨頻道洗版、惡意連結、突襲、防破壞）、自動加重處分、黑名單與申訴、舉報、訊息與審計日誌 | `/anti_spam` `/blacklist` `/appeal` `/clear` `/kick` `/ban` `/mute` `/warn` |
| 迎接新成員 | 歡迎訊息範本、自動身分組、年齡守門 | `/welcome` `/auto_role` `/age_guard` |
| 伺服器服務 | 工單、臨時語音、抽獎、身分組與表情符號、伺服器設定面板 | `>>>ticket` `/temp_voice` `/giveaway` `/role` `/emoji` `/settings` |
| 遊戲與成就 | 夥伴養成、兩款 Discord 活動遊戲、22 個成就 | `/pet` `/deep-sea-oxygen` `/russian-roulette` `/achievements` |
| 帳號整合 | HoYoLAB／米游社、明日方舟：終末地、GitHub 倉庫通知 | `/mhy` `/endfield` `/repo_watch` `/repo_track` |
| 工具 | 檔案轉換與壓縮（NovaGrid）、訊息翻譯、AI 聊天 | `/convert` `/compress` `/usage` `翻譯訊息` `/ai` |
| 語言 | 英文與中文介面，伺服器與個人各自設定 | `/language` |

下面依範圍列出完整內容。

> [!TIP]
> 在 Discord 輸入 `/help` 可以查看多頁說明；歡迎訊息、防洗版、工單等設定也能在[網站儀表板](https://botweb.shizune.life)完成。

### 防護與管理

**防洗版**：`/anti_spam` 群組有 19 個子指令（`setup`、`flood`、`duplicate`、`mention`、`link`、`raid`、`escalation`、`whitelist`、`lockdown_off`、`status`、`mute_duration`、`similar`、`attachment`、`phishing`、`domain`、`new_account`、`nuke`、`nuke_trust`、`nuke_restore`）。

| 偵測 | 預設門檻 | 預設處理 |
| --- | --- | --- |
| 洪水 | 10 秒內超過 10 則訊息 | 禁言 |
| 重複內容 | 30 秒內同樣或幾乎一樣的內容 4 次 | 刪除訊息 |
| 大量提及 | 單則訊息 8 次提及 | 禁言 |
| 連結 | 15 秒內 5 個連結（Discord 邀請連結直接刪除） | 刪除訊息 |
| 表情 | 單則訊息 20 個表情 | 刪除訊息 |
| 換行 | 單則訊息 30 個換行 | 刪除訊息 |
| 突襲 | 30 秒內 10 人加入 | 封鎖頻道，30 分鐘後自動解除；這一波裡帳號未滿 7 天的踢出 |
| 跨頻道洗版 | 同一人 30 秒內在 3 個頻道發相似內容（含同一個檔案） | 禁言 |
| 多帳號洗版 | 30 秒內 4 個帳號發相似的長訊息或連結 | 最後觸發的帳號依設定處置，其餘最多禁言；最早發言者不處置，以免有人照抄別人的話來陷害；他的訊息只有帶連結時才刪 |
| 附件轟炸 | 15 秒內 8 個附件或貼圖 | 刪除訊息 |
| 惡意連結 | 仿冒 Discord／Steam 的網域、顯示 Discord／Steam 網址卻連到別處的連結、免費 Nitro 誘餌配短網址或誘餌網域 | 一律刪除，再禁言 |
| 新帳號 | 預設關閉；可設帳號未滿幾小時就處置 | 私訊原因後踢出 |
| 防破壞 | 同一人 30 秒內 5 次刪頻道、刪身分組、封禁、踢人、清除成員或建立 Webhook | 拔除身分組並通知擁有者 |

處理方式共六種：警告、刪除訊息、禁言、踢出、封禁、封鎖頻道。10 分鐘內累計 3 次違規（預設值，可用 `escalation` 調整），會比這次最重的處分再升一級（最高到封鎖頻道）。刪除以上的處分會連同這個人最近一分鐘在各頻道的訊息一起清掉。洪水、重複、提及、連結、突襲、相似內容、附件、惡意連結與新帳號的門檻可調整，也能設定白名單身分組與頻道，`domain` 可加入信任或封鎖的網域；表情與換行目前使用預設門檻。

> [!IMPORTANT]
> 防破壞只有伺服器擁有者能設定（`nuke`、`nuke_trust`、`nuke_restore`），不受 `setup` 總開關影響；擁有者與 BOT. 自己的操作不計，突襲期間封禁或踢出這波突襲帳號也不計。拔除的身分組會先記錄，誤判時用 `nuke_restore` 還原。BOT. 只能處理身分組低於自己的成員，請把 BOT. 的身分組放在管理身分組之上，並給它「查看審核日誌」權限。

**黑名單與申訴**：`/blacklist add`／`remove`／`list`／`info` 管理本地黑名單並查詢 Mori.black 共享黑名單與 CatHome API（開發者限定）。被擋下的使用者可用 `/appeal` 提交、`/appeal_status` 查詢，由開發者審核；提交時沿用原本的封鎖原因，沒有另外填寫的表單。`global_ban` 會在 BOT. 所在的每個伺服器預先封禁（每 5 分鐘對齊一次，加入新伺服器時立即執行）；紀錄移除後，只解除 BOT. 自己做的封禁。接受申訴會移除本地黑名單或撤銷該次申訴所針對的 Mori.black 紀錄，CatHome API 的封鎖仍須由對方解除。詳見 [黑名單指南](docs/blacklist.md)。

**舉報**：右鍵訊息 → 應用程式 → `舉報訊息`（英文介面為 `Report message`），送到 `/report_channel set` 設定的頻道；管理員可直接按按鈕禁言、封禁或警告，每個動作都附表單。`/report_channel status` 查看目前設定。

**日誌**：`/message_log_settings` 指定頻道，記錄機器人快取得到的非機器人成員訊息編輯與單筆刪除，範圍與限制見 [訊息日誌指南](docs/message-log.md)。審計日誌記錄成員加入／離開、語音異動、身分組與暱稱變更，以及頻道建立、刪除與修改。

**管理指令**：`/clear` 清除訊息、`/kick` 踢出、`/ban` 封禁、`/mute` 禁言、`/warn` 警告。

### 迎接新成員

- **歡迎訊息**：`/welcome setup` 設定頻道與範本，可用 `{user}`（提及）、`{username}`（顯示名稱）、`{server}`、`{count}`（成員數）、`{created_at}`（伺服器建立日期）；`/welcome templates` 列出內建範本、`/welcome preview` 預覽、`/welcome disable` 停用。
- **自動身分組**：`/auto_role setup`／`list`／`remove` 管理加入時自動給予的身分組規則。
- **年齡守門**：從訊息中的「數字 + 歲」辨識未成年的年齡宣告，依設定移除成人身分組並加入指定身分組。`/age_guard set_adult_role`、`set_punishment_role`、`toggle`、`status`。

### 伺服器服務

- **工單**：`>>>ticket setup #頻道 @身分組` 建立面板。成員按「開啟工單」會建立私人討論串並通知工作人員身分組；可直接關閉或附原因關閉，討論串會鎖定保留紀錄。
- **臨時語音**：`/temp_voice setup` 設定觸發頻道、類別與名稱範本（預設 `{username}的家`，英文介面為 `{username}'s room`），`status` 查看、`disable` 停用。成員加入觸發頻道就會得到自己的語音頻道，人都離開後自動刪除。房主可用 `envc*` 前綴指令管理：

  | 類型 | 指令 |
  | --- | --- |
  | 基本設定 | `envc*name`、`envc*limit`、`envc*bitrate` |
  | 隱私 | `envc*hide`／`unhide`、`envc*lock`／`unlock` |
  | 成員 | `envc*kick`、`envc*ban`／`unban` |
  | 房主 | `envc*transfer`、`envc*claim` |

- **抽獎**：`/giveaway start`（時長可寫 `1d12h30m`）、`end` 提前結束、`reroll` 重抽、`list` 列出；按按鈕參加，到期自動開獎。
- **身分組與表情符號**：`/role assign`／`remove`、`/emoji get`／`upload`。
- **設定面板**：`/settings` 用選單和按鈕查看與修改日誌頻道、舉報頻道、防洗版與歡迎訊息。
- **機器人外觀**：`/bot_appearance name` 改伺服器暱稱，`reset` 還原頭像或橫幅。`avatar`／`banner` 的圖片先交給 [AI 審核](docs/image-review.md)：預設由這台電腦上的 Claude（Haiku）與 GPT（Luna）同時判斷，兩個都判定安全才通過；也可改用另一台電腦上的審核節點。AI 無法判定或兩種都沒有設定時，由開發者人工審核。

### 遊戲與成就

- **鏽錨站**（Discord 活動）：在語音頻道開啟，2 到 6 人同桌，也能單人跟莊家練習。網頁由官網提供，規則與狀態都在伺服器端判定。
  - `/russian-roulette` 鏽輪：一把六發左輪、一顆子彈，空響拿鹽，槍越燙鹽越多；三袋水喝乾就出局。
  - `/deep-sea-oxygen` 沉鐘：大家共用一口潛鐘和一瓶氣，每輪暗中決定出去多久，回鐘由短到長，氣不夠時最晚回來的人回不來。
- `/pet` 夥伴：每人一隻、跨伺服器共用的像素夥伴（寓言、方舟、諾瓦）。照顧、遠征收集材料、突破與進化，Lv 2 到 100。規則見 [夥伴](docs/pet.md)。
- 成就共 22 個（普通 7、少見 7、稀有 6、史詩 1、傳說 1），涵蓋聊天、遊戲、夥伴與社交。`/achievements` 查看進度，`/achievement_codex` 看全部成就，`/achievement_info` 看單一成就。

### 帳號整合

- **HoYoLAB／米游社**：支援原神、崩壞：星穹鐵道、絕區零與崩壞3（深境螺旋等挑戰紀錄僅前三者），國際服與國服皆可。
  - 帳號：`/mhy bind` 綁定（Cookie 加密保存）、`unbind`、`status`、`tutorial` 取得 Cookie 的教學。
  - 日常：`/mhy toggle_autosignin` 每日自動簽到、`checkin` 手動簽到、`notes` 查便箋、`redeem` 兌換禮包碼。
  - 紀錄：`/mhy stats` 遊戲統計、`/mhy abyss` 挑戰紀錄。
- **明日方舟：終末地**：兩種綁定方式，資料範圍不同（國際服）。
  - 只綁 UID：`/endfield bind`，不需要憑證，透過 [Enka.Network](https://enka.network) 讀公開展示，只看得到玩家在遊戲內選擇展示的幹員。
  - 連結帳號：`/endfield link` 在私密視窗貼上 SKPORT 帳號憑證，或到官網的帳號中心貼上（加密保存，`/endfield tutorial` 有取得步驟），可以用 `/endfield roster` 看全部幹員，`/endfield operator` 查任何一名。
  - 查詢：`/endfield profile` 查名片與展示中的幹員，`/endfield operator` 查武器、裝備套組與技能，兩者都可填別的 UID；`unbind` 解除綁定並刪除憑證。`@BOT.` 的 AI 角色會讀綁定者本人的資料，詳見 [AI 聊天](docs/ai-chat.md)。

> [!WARNING]
> SKPORT 帳號憑證可以登入該帳號，請當成密碼看待。SKPORT 沒有官方 API，連結帳號的功能之後可能失效。
- **GitHub**：`/repo_watch set`／`status`／`disable` 監控任意倉庫的提交；`/repo_track add`／`remove`／`status` 追蹤 keeiv/bot 的新提交與新開的 PR（不追蹤 PR 合併）。使用 `GITHUB_TOKEN`、共用快取與 ETag，遇到限流會依重試時間暫停。

### 工具

**檔案工具**

| 指令 | 用途 |
| --- | --- |
| `/convert` | 靜態圖片轉 PNG／JPG／WebP／PDF；UTF-8 CSV／TSV／JSON 平面表格互轉 |
| `/compress` | 用 NovaGrid 引擎壓縮圖片，可設定品質與最大尺寸；沒有變小就不扣點 |
| `/usage` | 等級、週用量與近三小時用量圖 |
| `/ir` | 重置券背包與使用紀錄 |

- 全部免費，點數只用來管理用量。首次使用即有 Free. 額度，使用滿 30 天升 Run.、60 天 Dash.、120 天 Grow.、180 天 Ultra.。
- 網站 `/tools` 與 Discord 共用同一份額度；網站或 `!convert [format]` 可依等級批次處理。
- 處理工作可以分給區網內另一台電腦。詳見 [檔案工具](docs/file-tools.md)、[NovaGrid 引擎](docs/novagrid.md)、[區網處理節點](docs/tool-worker.md)。

**翻譯**：右鍵訊息 → 應用程式 → `翻譯訊息`（英文介面為 `Translate message`），可選 14 種語言：繁體中文、簡體中文、英文、日文、韓文、法文、德文、西班牙文、俄文、葡萄牙文、泰文、越南文、印尼文、阿拉伯文。

**AI 聊天**：`/ai choose` 選一位角色，之後 `/ai chat`（embed 回覆）與 `@BOT. 訊息`（角色分身以 webhook 純文字回覆）只會由她回應你：十四行詩／Sonnet（Claude，文靜的大小姐）或晨曦／Dawn（GPT，活潑開朗）。每則回覆最後一行標示實際模型與耗時（例如 `-# Claude Haiku 5.5 3.2s`）。兩位都會在需要時上網查資料，`/ai image` 可請 Dawn 畫圖；每次使用扣檔案工具的點數額度（聊天 1 點、有上網 3 點、畫圖 10 點），開發者可用 `>>>claude`、`>>>codex` 切換模型。角色會記得最近 6 輪對話，`/ai forget` 清除，換角色時也會重新開始；選擇會保存，對話不會寫入硬碟。模型額度用完或暫時無法使用時，回覆「此功能暫時維護中 稍後再試」。設定見 [AI 聊天](docs/ai-chat.md)。

### 語言（English／中文）

- 斜線指令名稱一律是英文；指令說明、參數與右鍵選單依 Discord 用戶端語言顯示英文或中文。
- 回覆、選單、按鈕與表單都有英文與中文兩版。在機器人所在的伺服器依伺服器語言；在私訊，或在機器人沒有加入的伺服器以個人應用程式使用時，依個人設定，沒有設定時依 Discord 用戶端語言。
- 新加入的伺服器預設英文，並建立 `#bot-guide` 說明頻道，可在選單切換語言（需「管理伺服器」權限）；功能上線前已加入的伺服器維持中文。
- `/language`：在機器人所在的伺服器切換伺服器語言（需「管理伺服器」權限），在私訊或個人應用程式中切換個人語言。

> [!NOTE]
> - 尚未翻譯：網站儀表板 API 的回應（維持中文以相容網站）、本機命令列工具，以及日誌。
> - 程式已標記可在個人應用程式使用的指令（`/help`、`/language`、`/mhy`、`/convert`、`/compress`、`/usage`、`/ir`、`翻譯訊息`）；要在 Discord Developer Portal 開啟 User Install 後才會出現。

### 網站儀表板

[botweb.shizune.life](https://botweb.shizune.life) 用 Discord 登入，選擇自己有管理權限的伺服器後，可以設定歡迎訊息、防洗版、年齡守門、臨時語音、工單、GitHub 通知與審計日誌，執行設定檢查與面板部署，也能查看機器人的即時狀態與 24 小時／7 天歷史。網站透過 Cloudflare Tunnel 呼叫機器人的本機 API，不直接連線資料庫。

### 其他

- `/help` 多頁說明，`/user_info` 查看使用者（含成就進度），`/server_info` 查看伺服器。
- 指令錯誤統一處理：權限不足、冷卻中、參數錯誤等會以使用者的語言回覆；未預期的錯誤記錄到指定的錯誤頻道與終端機。
- 開發者專用：`/dev-status`（也有 `!dev-status`）、`>>>info` 開發者面板，以及檔案工具的測試等級與重置指令（見 [檔案工具](docs/file-tools.md)）。

## 快速開始

需要 Python 3.11 以上（目前部署使用 3.13）。

> [!IMPORTANT]
> **全新安裝請先使用 JSON 相容模式**（`STORAGE_BACKEND=json`）。MySQL 模式啟動前必須先完成資料搬移，而搬移工具只能從 `data/` 底下既有的 JSON／SQLite 資料搬移；目前還沒有直接建立空白 MySQL 資料庫的流程。正式環境使用 Oracle MySQL 8.4。

**開發者快速安裝**：`install.py` 從 GitHub 取得專案並完成開發環境的基本配置：檢查環境、取得程式碼（沒有 git 時改下載 ZIP）、建立虛擬環境、安裝依賴、建立空白的 `.env`，最後確認套件都能匯入。只使用 Python 內建功能。

```powershell
# Windows PowerShell
irm https://raw.githubusercontent.com/keeiv/bot/main/install.py -OutFile install.py
python install.py
```

```bash
# Linux／macOS
curl -O https://raw.githubusercontent.com/keeiv/bot/main/install.py
python3 install.py
```

常用選項：`--dir` 指定安裝資料夾、`--test` 安裝後執行全部測試、`--no-dev` 不安裝開發工具、`--check` 只檢查環境、`--plain` 以純文字輸出、`--yes` 不詢問直接開始；完整選項見 `python install.py --help`。

> [!NOTE]
> 已安裝的資料夾再次執行會改為更新，不會更動 `.env` 與虛擬環境。安裝程式不會詢問或寫入任何密鑰，`DISCORD_TOKEN` 需要自行填入 `.env`。

以下是手動安裝的步驟。

**1. 安裝**

```bash
python -m venv .venv
```

啟用虛擬環境（Windows PowerShell：`.\.venv\Scripts\Activate.ps1`；Linux／macOS：`source .venv/bin/activate`）後安裝：

```bash
python -m pip install -r requirements.txt
```

**2. 設定 `.env`**（放在專案根目錄，不納入 Git）

```env
DISCORD_TOKEN=
GITHUB_TOKEN=
BLACKLIST_API_KEY=
MORI_BLACK_TOKEN=
GENSHIN_ENCRYPTION_KEY=
STORAGE_BACKEND=json
STORAGE_ROOT=
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3307
MYSQL_USER=
MYSQL_PASSWORD=
MYSQL_DATABASE=
BOT_API_ENABLED=false
BOT_API_HOST=127.0.0.1
BOT_API_PORT=8080
BOT_API_SECRET=
```

> [!WARNING]
> `.env` 含有 Discord Token、各項 API 金鑰、加密金鑰與資料庫密碼，已列在 `.gitignore`，不要提交，也不要貼到公開的地方。

> [!CAUTION]
> 已經有加密帳號時，必須沿用原本的 `GENSHIN_ENCRYPTION_KEY`；缺少時服務會停止初始化，不會用新金鑰覆蓋。全新安裝會產生並保存這把金鑰。

<details>
<summary>各項設定說明</summary>

- `STORAGE_ROOT` 可設為專案的絕對路徑；不設定時以啟動目錄為準，所以要從專案根目錄執行。
- `STORAGE_BACKEND` 只接受 `json` 或 `mysql`（不寫這一行等同 `json`，但不能留空白值）。完成第 3 步的搬移後再改為 `mysql`。MySQL 的資料庫與專用帳號要先建立，帳號需能建表與讀寫；使用 JSON 模式時 `MYSQL_*` 可以不填。
- 要讓網站連線，設定 `BOT_API_ENABLED=true` 與至少 32 字元的 `BOT_API_SECRET`。

</details>

**3. 改用 MySQL：從既有資料搬移（只需要一次，使用 JSON 模式時略過）**

> [!WARNING]
> 請先停止機器人，再執行搬移。

```bash
python -m src.migrate_storage
```

會先備份並核對 JSON／SQLite 來源、每份文件與各資料表，全部通過才寫入驗證標記；原檔不刪除，目的地有衝突就中止。Windows 的備份在 `%LOCALAPPDATA%\NewBotMySQL\backups`。MySQL 模式啟動前會檢查這個標記。

**4. 啟動**

```bash
python -m src.main
```

## 終端機控制台（Windows）

```bash
python -X utf8 -m src.control_panel
```

在同一個畫面啟動、停止與重新啟動機器人，查看運行狀態、資料庫連線與日誌，也能執行依賴安裝、測試與格式檢查，以及設定區網節點。操作方式與資料庫實例的處理見 [開發指南](docs/DEVELOPMENT.md#終端機控制台)。

## 權限

| 功能 | 需要的權限 |
| --- | --- |
| `/clear` | 管理訊息 |
| `/kick`、`/ban` | 踢出成員、封禁成員 |
| `/mute`、`/warn` | 禁言成員 |
| `/message_log_settings`、`/bot_appearance`、`>>>ticket setup` | 管理員 |
| `/anti_spam`、`/age_guard`、`/giveaway`、`/settings` | 預設只有管理員能用（Discord 指令的預設權限，伺服器可在「整合」設定裡調整） |
| `/report_channel set`／`status`、`/repo_watch set`／`disable` | 管理伺服器 |
| 用 `/language` 或 `#bot-guide` 切換機器人所在伺服器的語言（查詢目前語言、切換個人語言不需要） | 管理伺服器 |
| `/welcome setup`／`disable`、`/temp_voice`、`/repo_track add`／`remove` | 管理頻道 |
| `/role`、`/auto_role setup`／`remove` | 管理身分組 |
| `/emoji upload` | 管理表情符號 |
| `@BOT.` AI 聊天的角色分身（沒有時改由機器人自己回覆） | 機器人需要該頻道的管理 Webhook |
| `/blacklist`、開發者指令 | 開發者限定 |
| 其他指令，例如遊戲、成就、HoYoLAB、翻譯、檔案工具、`/repo_watch status`、`/repo_track status`、`/welcome templates`／`preview` | 不需要特殊權限 |

## 運作方式

從 Discord 的一個事件到機器人回覆，依序經過四步：

1. **接收**：機器人透過 Gateway 的 WebSocket 連線收到事件，包括訊息、成員加入、語音狀態，以及斜線指令、按鈕、表單等互動。讀取訊息內容與成員清單屬於特權 intent（Message Content、Server Members），要先在 Discord Developer Portal 開啟。
2. **處理**：`src/cogs` 底下的 Cog 在啟動時自動載入，負責解析指令與事件；權限判斷、門檻與資料格式等規則集中在 `src/services`。
3. **讀寫資料**：Cog 透過 `run_storage` 把讀寫交給背景執行緒依序執行，同時最多受理 128 件，5 秒內無法受理就回報錯誤，不會卡住 Discord 的心跳。
4. **回覆**：回覆訊息與禁言、刪除訊息、建立頻道等動作，經由 Discord 的 HTTP API 送出。

資料放在哪裡由 `STORAGE_BACKEND` 決定：

- `mysql`（正式環境）：設定與使用者資料以文件形式存在 `documents` 資料表，每次讀取都核對 SHA-256，不一致就拒絕使用。連線或寫入失敗時直接回報錯誤，不會退回讀寫 JSON 檔。
- `json`（相容模式，全新安裝使用）：每份資料是 `data/` 底下的 JSON 檔，先寫入暫存檔再整檔取代，寫到一半中斷也不會留下殘缺的檔案。快取、指標與審計紀錄放在 SQLite 檔 `data/storage/bot_database.db`；檔案工具的額度與訊息日誌各有自己的 SQLite 檔（`tool_quota.sqlite3`、`message_log.sqlite3`），搬移工具會一併搬到 MySQL。

## 資料與儲存

| 位置 | 內容 |
| --- | --- |
| MySQL `documents` | 以原本的檔案路徑為鍵保存完整 JSON 與 SHA-256 校驗值：設定、成就、黑名單、加密帳號等 |
| MySQL `samples`、`sample_health`、`cache_entries`、`metrics`、`audit_logs` | 運作歷史、快取、指標與審計資料 |
| MySQL `tool_*`（`tool_users`、`tool_jobs` 等 7 張） | 檔案工具的額度、等級與處理紀錄 |
| MySQL `message_log`、`message_edits`、`message_log_meta` | 訊息日誌：一則訊息一列、每次編輯一列，保留 30 天 |
| MySQL `migration_sources`、`migration_state` | 搬移來源副本與驗證標記 |
| `data/logs/runtime.log` | 執行日誌，經背景佇列寫入，避免卡住 Discord 心跳 |
| `.env` | 連線資訊與加密金鑰，不納入 Git |

> [!NOTE]
> MySQL 模式不會寫回舊的 JSON／SQLite，資料庫失敗時也不會退回舊檔；保留的原檔只是搬移時的快照。

本機 MySQL 使用 `127.0.0.1:3307`，資料在 `%LOCALAPPDATA%\NewBotMySQL\data`。設定好 `start-mysql.ps1` 時，機器人啟動也會順便啟動尚未執行的本機資料庫（不適用遠端資料庫）。

> [!NOTE]
> 時間：Discord 日誌與介面顯示 UTC+8；GitHub 等外部資料與部分診斷使用 UTC，內部也使用 Unix 時間戳。

## 專案結構

```text
src/
  main.py               啟動入口
  bot.py                Bot、全域黑名單檢查與 Cog 自動載入
  cogs/core/            錯誤處理、設定、日誌、黑名單、外觀、語言、儀表板 API
  cogs/features/        防洗版、工單、臨時語音、抽獎、整合與檔案工具等功能
  cogs/games/           小遊戲
  services/             業務規則與資料保存，以及 NovaGrid、區網節點、圖片審核
  locales/              英文與中文的訊息目錄
  utils/                儲存、背景工作、翻譯與共用工具
  control_panel/        Windows 終端機控制台
services/               獨立外部整合（GitHub 客戶端）
tests/                  自動化測試（CI：Python 3.11–3.13 與 MySQL 8.4）
config/                 CI 使用的檢查（檔案長度）
docs/                   說明文件
```

<details>
<summary>主要依賴</summary>

版本由 `pyproject.toml` 統一管理；`requirements.txt` 安裝執行環境，`requirements-dev.txt` 安裝開發工具。

| 套件 | 用途 |
| --- | --- |
| discord.py | Discord Gateway、指令、事件與互動元件 |
| aiohttp | 非同步 HTTP 客戶端與儀表板 API |
| PyMySQL | MySQL 連線 |
| Pillow | 圖片轉換與 NovaGrid 壓縮 |
| genshin、cryptography | HoYoLAB／米游社整合與 Cookie 加密 |
| deep-translator | 訊息翻譯 |
| psutil | 系統資源監控 |
| python-dotenv | 讀取 `.env` |
| rich | 終端機控制台畫面 |

</details>

## 參與貢獻

歡迎錯誤修復、功能、測試與文件更新。先讀 [開發指南](docs/DEVELOPMENT.md) 與 [貢獻指南](CONTRIBUTING.md)。所有變更都經 Pull Request 進入 `main`，CI 全部通過才能合併。

| 文件 | 內容 |
| --- | --- |
| [開發指南](docs/DEVELOPMENT.md) | 專案結構、Cog 與 Service 的分工、儲存、測試 |
| [貢獻指南](CONTRIBUTING.md) | 變更範圍、AI 工具的規定、檢查與提交格式 |
| [設定、部署與排查](docs/operations.md) | 環境變數、文件鍵、儀表板 API、更新程序、常見問題 |
| 功能說明 | [黑名單](docs/blacklist.md)、[訊息日誌](docs/message-log.md)、[夥伴](docs/pet.md)、[AI 聊天](docs/ai-chat.md)、[圖片審核](docs/image-review.md)、[檔案工具](docs/file-tools.md)、[NovaGrid](docs/novagrid.md)、[區網處理節點](docs/tool-worker.md) |

> [!IMPORTANT]
> 可以用 AI 工具協助，但 AI 不能列為共同作者：提交訊息裡的共同作者必須是真人的 GitHub 帳號，CI 會逐一檢查，不符合就擋下。外部貢獻者要在 PR 說明勾選有沒有使用 AI。有安全隱患的 Pull Request 不會合併。規定寫在貢獻指南的[使用 AI 工具](CONTRIBUTING.md#使用-ai-工具)。

## 授權

Copyright (c) 2026 Keeiv。

採用 **GNU Affero General Public License v3.0 only（AGPL-3.0-only）**，條文見 [LICENSE](LICENSE)，著作權聲明見 [NOTICE](NOTICE)。可以複製、修改、散布與商業使用；修改後透過網路提供服務時，須讓使用者能免費取得該版本完整的對應原始碼。原始碼不包含部署密鑰或使用者資料。

> [!NOTE]
> 這次授權變更不追溯取代已發布版本的 MIT 授權，舊聲明保留於 [LICENSES/MIT-legacy.txt](LICENSES/MIT-legacy.txt)。第三方元件保留各自的授權與著作權聲明。
