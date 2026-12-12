<div align="center">

[EN](docs/CONTRIBUTING.en.md) | **繁中**

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/logo/bot-logo-wordmark-light.png">
  <img src="assets/logo/bot-logo-wordmark.png" alt="BOT." width="220">
</picture>

</div>

# 貢獻指南

本專案接受錯誤修復、功能、測試與文件更新。所有變更都經 Pull Request 進入 `main`：外部貢獻使用 Fork，維護者使用分支。`main` 受保護，CI 全部通過才能合併，沒有人能直接推送。

## 變更範圍

局部修正與文件更新可直接提交 PR。新增依賴、資料格式或資料表變更、跨模組架構調整，以及修改既有指令或權限的變更，應先以 Issue 說明目的、相容性與遷移方式，再進行實作。

## 使用 AI 工具

**AI 輔助寫程式是允許的**，不會因此被拒絕；我們也為這個專案撰寫了 AI 插件：Claude Code 用 [BOT.dev](https://github.com/keeiv/bot-dev)，Codex 用 [BOT.dev for Codex](https://github.com/keeiv/bot-dev-codex)，見下方的 [AI 插件](#ai-插件)。條件如下，CI 會檢查前兩項，沒過就不能合併：

- **AI 不是共同作者。** 提交訊息結尾的共同作者行（`Co-authored-by:`）不能列 AI 工具，也不能留下「Generated with ⋯」這類工具署名。CI 會檢查 PR 裡每一個提交：每位共同作者都必須是真人的 GitHub 帳號，並以對方的 noreply 信箱（`ID+帳號@users.noreply.github.com`）列出。提交的作者與提交者也一樣：不能是機器人帳號或 AI 工具的帳號，即使那個帳號在 GitHub 上是一般使用者。這一條對維護團隊同樣適用。被擋下時，請改寫那些提交訊息後重新推送。
- **外部貢獻者要標註。** 在 PR 說明的「AI 輔助」勾選有或沒有使用 AI，兩格都沒勾或都勾，CI 不會通過。維護團隊不必填。修改說明後，關閉再重新開啟 PR（或再推一個提交）就會重新檢查。
- **責任在你身上。** 你送出的內容由你負責：出了問題，責任歸屬在送出的人，不在工具。

**Pull Request 必須沒有安全隱患才會合併。** 不論程式出自誰、用什麼工具寫，只要審查或 CI 發現安全問題，修好之前都不會通過。送出之前請確認：

- 你讀過並理解送出的每一行，審查時能說明它為什麼這樣寫。看不懂的程式不要送。
- 沒有寫死的 Token、密碼或金鑰，機密也不會出現在日誌、錯誤訊息或回覆裡。
- 使用者輸入不會未經檢查就進入 shell 指令、SQL、檔案路徑或網址。
- 沒有放寬或繞過既有的權限檢查、來源檢查與速率限制。
- 對外請求使用 HTTPS、保留憑證驗證，並設定逾時。
- 新增的依賴是真實存在、仍在維護、沒有已知高風險通報的套件。工具有時會給出不存在的套件名稱，安裝前請自己查證。
- 涉及權限、憑證、檔案上傳或外部連線的變更附上測試，並通過 CI 的 Bandit 掃描。

註解寫給之後維護的人看：說明程式為什麼這樣做，不要留下與工具的對話或修改過程。

### AI 插件

Claude Code 與 Codex 各有一個插件，內容相同：讓 AI 了解專案的架構、測試規則、完成條件與提交流程，並依你是維護者還是貢獻者給出對應的做法（貢獻者走 Fork 與 Pull Request）。兩者都只在 BOT. 的專案裡套用這些規則。

| | Claude Code | Codex |
| --- | --- | --- |
| 插件 | [BOT.dev](https://github.com/keeiv/bot-dev) | [BOT.dev for Codex](https://github.com/keeiv/bot-dev-codex) |
| 載入專案規則 | 在專案裡自動載入 | `$bot-dev` |
| 查看專案現況 | `/scan` | `$bot-scan` |
| 執行與 CI 相同的檢查 | `/bot-check` | `$bot-check` |

#### 安裝到 Claude Code

在 Claude Code 的輸入框輸入，詢問是否新增 marketplace 時回答 `y`：

```
/plugin install bot-dev --marketplace keeiv/bot-dev
```

#### 安裝到 Codex

在終端機執行，完成後重新開啟 Codex 工作階段：

```
codex plugin marketplace add keeiv/bot-dev-codex
codex plugin add bot-dev-codex@bot-dev-codex-local
```

兩個插件都依 Git 設定推測你的身分，這只是提示，不代表推送權限。插件只是協助，不會取代這份指南，也不會免除測試與安全要求；上面的條件一樣適用。

## 開發環境

專案最低要求 Python 3.11，目前部署使用 Python 3.13；CI 在 Linux 測試 Python 3.11–3.13。依賴與工具版本以 `pyproject.toml` 為準。

```bash
python -m venv .venv
```

Windows PowerShell 啟用環境：

```powershell
.\.venv\Scripts\Activate.ps1
```

Linux／macOS 啟用環境：

```bash
source .venv/bin/activate
```

安裝執行與開發依賴：

```bash
python -m pip install -r requirements.txt -r requirements-dev.txt
```

啟動機器人所需的 `.env` 設定與 MySQL 遷移流程見 [README](README.md)。一般測試不需要 Discord Token 或正式 MySQL，測試設定會使用臨時資料並限制外部網路連線。

## 程式碼與資料存取

- 函式、類別與變數使用清楚的英文命名。註解與文件字串一律用英文；成員看得到的介面文字放在 `src/locales`，中英文都要有。
- 分段標記只用一種寫法：`# ── Title ───`，整行註釋補橫線到 68 個字元。`tests/test_comment_style.py` 會檢查這兩條。
- 日誌描述事件、狀態與原因，避免針對特定操作人員撰寫提示。
- Cog 負責 Discord 參數、權限、確認及呈現；業務修改透過公開 Service 方法執行，不可直接修改 Service 的設定字典或私有快取。查詢結果為獨立副本。保存失敗應拋出錯誤，成功後才發布記憶體狀態。
- 新功能的載入與分層範例見 [開發指南](docs/DEVELOPMENT.md)。`src/cogs` 各區域裡的每個模組或套件都會自動載入成一個擴充，純工具放入 `src/utils` 或 `src/services`，不維護手動載入清單。
- 業務文件資料使用 `src/utils/document_store.py`，不得在 MySQL 模式直接讀寫舊 JSON，或在資料庫故障時回退至遷移前快照。
- 資料庫與外部服務的同步呼叫不得長時間阻塞 Discord 事件迴圈；完整的同步資料讀取、修改及保存使用 `run_storage()`；外部網路操作使用非同步客戶端或適當的背景執行與逾時。
- 互動指令在耗時處理前應及時回應或 defer，並處理互動過期與 API 超時。
- 保留既有加密金鑰與 Cookie 密文；缺少原金鑰時不得產生替代金鑰覆蓋既有帳號。

## 資料遷移與測試隔離

正式儲存使用 Oracle MySQL 8.4 與 PyMySQL。業務文件以完整 JSON 結構存入 `documents`；運作歷史、快取、指標與審計資料使用獨立資料表。

涉及儲存的變更必須驗證舊資料相容性。遷移前停止所有來源寫入，備份原 JSON／SQLite 與加密金鑰，再核對來源雜湊、文件內容與資料表記錄。遷移失敗應回復交易，不得刪除原始檔案或備份。

一般測試：

```bash
python -m pytest -q
```

MySQL 整合測試在 CI 的獨立 MySQL 8.4 工作固定執行；本機執行時，須配置獨立的 MySQL 帳號與測試資料庫；資料庫名稱必須以 `_test` 結尾。以下範例使用預先建立的測試資料庫，連線資訊透過測試程序環境變數提供：

```powershell
$env:MYSQL_INTEGRATION_TEST = "1"
$env:MYSQL_TEST_DATABASE = "new_bot_test"
python -m pytest tests/test_mysql_storage.py tests/test_storage_reliability.py tests/test_service_boundaries.py tests/test_achievement_storage.py tests/test_content_alignment.py tests/test_tool_mysql.py -q
```

測試帳號不得具備正式資料庫權限，不得將整合測試指向正式資料庫。一般測試中跳過此測試屬預期行為。

## 格式與品質檢查

先排序匯入，再格式化：

```bash
python -m isort src tests
python -m black src tests
```

提交前執行與 CI 一致的檢查：

```bash
python config/sizes/check_sizes.py
python config/names/check_names.py
python -m pytest -q
python -m flake8 src tests
python -m black --check src tests
python -m isort --check-only src tests
python -m bandit -r src -ll
```

### 檔案長度

`src` 底下的 Python 檔以 600 行為上限。這項檢查加入時已經超過的檔案列在 `config/sizes/oversized.json`，各自記著當時的行數：可以變短，不能變長；拆到 600 行以內就從清單移除。新檔案不能加入清單，超過就拆成各自只做一件事的模組。檔案變短後執行 `python config/sizes/check_sizes.py --update`，把清單一起提交。

### 名稱鎖定

伺服器、已保存的資料與網站靠名字認得機器人：指令與選項的名稱、每個 Cog 的名稱與它監聽的事件和背景迴圈、按鈕與表單的 `custom_id`、儀表板 API 的路由、文件鍵與資料表名稱、環境變數名稱。這些都記在 `config/names/locked.json`，CI 會載入全部 Cog 逐一比對：鎖定的名稱不能消失或改變，新增的也要加入清單。確實要新增或改名時，執行 `python config/names/check_names.py --update`，把 `locked.json` 一起提交，差異會清楚列出改了哪些名稱。說明文字與訊息內容不在鎖定範圍。

### 關於測試

新增測試應驗證可觀察行為、錯誤處理或資料完整性；避免測試正式服務或複製實作細節。單純文字更新可核對內容、連結及差異，不必重新啟動機器人。

## 提交與 Pull Request

提交訊息與 PR 標題使用 Conventional Commits 前綴，搭配簡潔的繁體中文描述：

- `feat:` 新功能，例如 `feat: 導入 MySQL 儲存與資料遷移`
- `fix:` 錯誤修復，例如 `fix: 修復資料庫未啟動時的機器人初始化`
- `docs:` 文件更新
- `style:` 格式調整
- `refactor:` 重構
- `test:` 測試更新
- `chore:` 雜項

PR 說明照模板分成三段：**問題**（現在哪裡不對或缺了什麼）、**變更**（改了什麼、改完後的行為）、**驗證**（實際跑過的檢查與結果，沒跑的也寫出來）。外部貢獻者另外勾選「AI 輔助」；維護團隊不必填。有安全隱患的 PR 不會合併，見[使用 AI 工具](#使用-ai-工具)的檢查清單；它適用於所有貢獻，不只是用了工具的。涉及資料遷移時補充備份、相容性與回復方式；有相關 Issue 時附上連結。機器人與網站使用不同倉庫，跨專案變更分別提交。

只提交與變更相關的檔案。`.env`、Token、密碼、加密金鑰、Cookie、使用者資料、資料庫檔案與本機備份不得提交；文件與範例只使用空值或示意值。

## 授權

目前版本使用 **AGPL-3.0-only**，作者為 **Keeiv**；完整條文見 [LICENSE](LICENSE)，著作權聲明見 [NOTICE](NOTICE)。新貢獻採用相同授權，並保留貢獻者與第三方元件的著作權聲明。

修改版本若提供網路互動服務，須在使用者可見處提供該運行版本完整對應原始碼的取得方式。原始碼應包含必要的建置與安裝資訊，不包含 Token、密碼、Cookie 或使用者資料。

已發布的 MIT 版本仍可依原條件使用；舊授權聲明保留於 [LICENSES/MIT-legacy.txt](LICENSES/MIT-legacy.txt)。
