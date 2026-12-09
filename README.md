# GD2027 conference website

The XXIV International Conference on Gas Discharges and their Applications

**12–17 September 2027 · University of Liverpool · United Kingdom**

英文会议官网，包含首页、会议主题、重要日期、投稿与下载、会场信息。采用 HTML / CSS / 少量 JavaScript，支持手机浏览，无第三方运行依赖，可以托管到 GitHub Pages。

## 文件结构

```text
gd2027/
├── index.html                   首页与重要日期
├── scientific-topics.html       会议主题
├── key-dates.html               旧链接，跳转至首页的重要日期
├── submissions.html             投稿与下载
├── registration.html            注册说明与表单入口
├── venue.html                   会场信息
├── documents/                   所有会议文件集中放这里
│   ├── gd2027-call-for-abstracts.docx  原始征稿通知（内容未改动）
│   ├── gd2027-conference.ics     日历文件（自动生成）
│   ├── templates/               会议专用模板的本地存放目录
│   └── programme/               后续日程和会议手册
├── assets/                      图片、样式、手机菜单脚本
├── figure/                      用户提供的校园照片，供首页顶部使用
├── content/conference.json      日期、联系人、下载路径等基础信息
└── scripts/build_site.py        生成静态页面的脚本
```

## 在本机预览

在这个仓库目录打开终端，运行：

```bash
python3 -m http.server 8000 --bind 127.0.0.1
```

然后浏览器打开 http://127.0.0.1:8000/ 。也可以直接打开 `index.html` 查看（所有页面与图片都使用相对路径）。

## 修改会议资料

1. 编辑 `content/conference.json`：会议日期、联系人、截止日期和下载文件路径均在这里。
2. 日期尚未公布时可填写 `null`。模板可以使用本地文件或外部链接。
3. 新文件先放入 `documents/` 对应子文件夹，再在配置中填写路径。本地模板路径优先于对应的外部模板链接。例如：

```json
"abstract_deadline": "15 February 2027",
"abstract_template": "documents/templates/gd2027-abstract-template.docx"
```

以上日期只是说明填写方式，并非实际截止日期。

4. 运行以下命令，重新生成网站页面和日历文件：

```bash
python3 scripts/build_site.py
```

5. 提交配置、文档和重新生成的网页。标题、介绍、版块内容在 `scripts/build_site.py` 中修改；样式在 `assets/css/style.css` 中修改。生成脚本会覆盖根目录中由它管理的 HTML 文件。

## 发布到 GitHub Pages

本项目无需安装 npm，也不需要构建服务器。

1. 将所有文件推送到本仓库的 `main` 分支。
2. 打开仓库 **Settings → Pages**。
3. Source 选择 **Deploy from a branch**。
4. Branch 选择 **main**，目录选择 **/ (root)**，点击 **Save**。
5. 等待 GitHub 完成发布，网站地址为 https://gd2027.github.io/gd2027/ 。

`.nojekyll` 告诉 GitHub Pages 直接发布这些静态文件。以后推送到 `main`，GitHub Pages 会自动更新网站。

## 内容来源与待补充信息

会议日期为 **2027 年 9 月 12–17 日**。当前征稿、审稿和注册日期见首页的 **Key dates**。2027 年 4 月 30 日为全文投稿截止日期。交通指南见 **Venue** 页面的 **Planning your visit**。会场房间、住宿和详细日程待公布。

首页的 **Abstract submission** 按钮进入 **Abstracts & downloads** 页面。**How to submit** 的第一步提供 GD2027 摘要模板下载，第二步的 **Submit at EasyChair** 按钮打开 EasyChair 投稿页面。作者填写模板后以单个 PDF 提交，EasyChair 地址通过 `content/conference.json` 中的 `abstract_submission_url` 维护。研究范围沿用 GD2026 的主题。委员会和历届会议资料见 GD2023 的历史页面。[GD2026 投稿模板](https://www.gd2026.org.uk/abstract--full-paper-template-format.html) · [GD2026 科学主题](https://www.gd2026.org.uk/scientific-topics.html) · [GD2023 会议档案](https://www.inp-greifswald.de/en/news/events/events-detail/23rd-international-conference-on-gas-discharges-and-their-applications)

首页右侧提供院系介绍、研究页面及利物浦景点的官方链接。这些链接和简短介绍在 `content/conference.json` 的 `department_about_url`、`department_research_url` 和 `local_attractions` 中维护。

顶部导航的 **Registration** 和首页的 **Register** 按钮均进入官网注册页。注册页的 **Register** 按钮在新标签页中打开 Microsoft Forms 的参会者填写页面。表单链接通过 `content/conference.json` 的 `registration_url` 维护。应使用“收集回复 / Collect responses”提供的填写地址，避免使用 `DesignPageV2.aspx` 编辑地址。当前表单已在未登录状态下验证可查看，未填写或提交测试数据。注册信息由 Microsoft Forms 收集，本网站不保存表单回复。

## 摘要状态查询

在 Jisc 选择 **Build → Settings → Show response ID**，让作者在提交成功后看到自己的编号。表单需收集通讯作者邮箱，供组委会发送私人查询码。收到新稿后，在 **Analyse → Overview → Download** 导出 **Uncoded CSV**，勾选 **Include response IDs**。[Jisc 设置](https://onlinesurveys.jisc.ac.uk/helpandsupport/survey/build/build-settings/) · [导出说明](https://onlinesurveys.jisc.ac.uk/helpandsupport/downloading-your-responses/)

在仓库根目录运行以下命令，用假数据试跑。

```bash
gd2027_demo_dir=$(mktemp -d)
printf 'Response ID\nDEMO-001\n' > "$gd2027_demo_dir/demo.csv"
python3 -m abstract_tracking --data-dir "$gd2027_demo_dir" init
python3 -m abstract_tracking --data-dir "$gd2027_demo_dir" import-csv "$gd2027_demo_dir/demo.csv"
python3 -m abstract_tracking --data-dir "$gd2027_demo_dir" set-status DEMO-001 under-review
python3 -m abstract_tracking --data-dir "$gd2027_demo_dir" access-code DEMO-001
python3 -m abstract_tracking --data-dir "$gd2027_demo_dir" serve
```

在 `http://127.0.0.1:8081/` 输入 `DEMO-001` 和上一条 `access-code` 命令输出的查询码。实际使用时，组委会手动导入 Jisc 导出的 CSV，再按编号把查询码发给通讯作者。重复导入会跳过已有编号。`set-status` 可设为 `received`、`under-review`、`accepted` 或 `not-accepted`。

作者查询后会看到当前进度和 **Show status history**。每次状态真正改变才会写入一条历史。升级已有试点时，先用原来的 `--data-dir` 再运行一次 `init`，补上历史表。已有稿件的当前状态会显示为一条无日期的历史记录。

### Cloudflare 托管

GitHub Pages 托管官网，Cloudflare Worker 提供作者查询和进度页。D1 保存投稿编号、状态及状态变更时间。作者邮箱和 PDF 保存在 Jisc。组委会通过 Wrangler 管理 D1。Cloudflare 免费版包含 Worker 和 D1 的用量额度。[Workers 限额](https://developers.cloudflare.com/workers/platform/limits/) · [D1 定价](https://developers.cloudflare.com/d1/platform/pricing/)

首次部署从仓库根目录开始。安装 Node.js 22 或以上版本和 Python 3.9 或以上版本，用组委会的 Cloudflare 账号登录并创建数据库。

```bash
npm ci --prefix cloudflare
(cd cloudflare && npx wrangler login)
(cd cloudflare && npx wrangler d1 create gd2027-abstract-status)
```

将 Cloudflare 返回的数据库 ID 填到 `cloudflare/wrangler.jsonc` 的 `database_id`，再初始化远端表。查询密钥存到仓库外的私有目录。保留同一密钥用于日后生成和补发查询码。

```bash
gd2027_private_dir="$HOME/.gd2027-tracking"
mkdir -m 700 -p "$gd2027_private_dir"
python3 -m abstract_tracking.cloudflare_admin init-key "$gd2027_private_dir/access.key"
(umask 077
 printf 'TRACKING_ACCESS_KEY=%s\n' "$(cat "$gd2027_private_dir/access.key")" > "$gd2027_private_dir/secrets.env")
(cd cloudflare && npx wrangler d1 migrations apply DB --remote)
(cd cloudflare && npx wrangler deploy --secrets-file "$gd2027_private_dir/secrets.env")
```

上线前用测试编号和查询码验证部署返回的 HTTPS 地址，确认目标地区的作者可以打开。查询服务可通过部署后的 HTTPS 地址单独访问。[Cloudflare 部署文档](https://developers.cloudflare.com/workers/configuration/secrets/#upload-secrets-alongside-code)

在 Jisc 下载带 `Response ID` 的 CSV 后，可以在 Excel 加一列 `Status`。在需要更新的稿件旁填 `Received`、`Under review`、`Accepted` 或 `Not accepted`，再保存为 **CSV UTF-8**。CSV 可以留在下载文件夹。

运行一次 `import-csv` 就会导入新编号，并应用表中填写的状态。状态留空或 CSV 没有 `Status` 列时，已有稿件保留当前状态，新稿显示 **Received**。已填写的状态以导入文件为准，重复导入相同状态不会新增历史。

用 `access-codes` 一次导出同一份 CSV 里所有稿件的查询码。它会在原 CSV 旁边生成一份以 `-access-codes.csv` 结尾的私人文件，每行包含投稿编号、通讯作者邮箱、查询码和查询网址。把对应那一行的查询信息单独发给通讯作者，整份表保存在组委会私有目录。

```bash
python3 -m abstract_tracking.cloudflare_admin --remote import-csv "$HOME/Downloads/gd2027-status.csv"
python3 -m abstract_tracking.cloudflare_admin --remote access-codes "$HOME/Downloads/gd2027-status.csv"
```

### 从会议 Gmail 批量发收稿回执

用 `gd2027liv@gmail.com` 打开一份组委会专用的 Google Sheet。首次选择 **扩展程序 → Apps Script**，粘贴 [gd2027_receipts.gs](scripts/gd2027_receipts.gs) 的内容，保存后刷新表格。脚本里的 `RECEIPT_BCC` 可留空，也可以填一个接收密送的地址。

1. 从 Jisc 导出 **Uncoded CSV**，勾选 **Include response IDs**。表格至少需要 `Response ID` 和通讯作者邮箱两列。第一次只选还没发过回执的投稿，以免重发之前手动发过的邮件。
2. 在同一份 Google Sheet 中用 **文件 → 导入** 把 CSV 加入一个工作表，或将这两列粘贴进去。如果要随信发送私人查询码，可以直接使用上面生成的 `-access-codes.csv`。导入时把编号保留为文本。
3. 选中本批工作表，点击 **GD2027 → Preview and send receipts**，核对后点 **Yes**。首次执行时需要在会议 Gmail 账号授权。脚本给每位作者单独发信并记录投稿编号，重复导入会跳过已经记录的编号。

保留 **GD2027 receipt log** 工作表。如果某行显示 **Check Gmail**，在 Gmail 的已发送邮件里按 Response ID 查看是否已发。已发的可保留该行并标为 **Sent**。确认没有发出时，移除这条日志后再运行。

### 在 VS Code 终端用 Python 发回执

从 Jisc 导出带 `Response ID` 和通讯作者邮箱的 **Uncoded CSV**。在 VS Code 打开本仓库，在终端先预览收件人和正文，再运行发送命令。第一次使用只导出还没通过 Gmail 或 Google Sheet 发过回执的投稿。Python 与 Google Sheet 的发送记录各自独立。

```bash
python3 -m abstract_tracking.email_receipts ~/Downloads/gd2027.csv
python3 -m abstract_tracking.email_receipts ~/Downloads/gd2027.csv --send
```

发送时，在终端输入 `SEND`，再输入会议 Gmail 的 [应用专用密码](https://support.google.com/accounts/answer/185833)。该密码需要账号先开启两步验证。Python 会把已处理的 Response ID 保存在 `~/.gd2027-tracking/email-receipts.sqlite3`。如果邮件发送结果不确定，后续运行会跳过该编号，请先在 Gmail 已发送邮件中核对。

如需 Gemini 润色，在 Python 环境安装 `google-genai`，将 [Gemini API 密钥](https://ai.google.dev/gemini-api/docs/api-key) 配置为终端的 `GEMINI_API_KEY`，再在命令后加 `--gemini`。每批只生成一份通用文案，程序会先预览。作者邮箱和 Response ID 由 Python 在本地加入。

### Python WSGI 托管

正式上线时，使用有 HTTPS 的学校托管或获批准的服务。将 `GD2027_TRACKING_DIR` 指向仓库之外的持久化私有目录，通过 WSGI 部署 `abstract_tracking.web:create_app`。组委会通过有权访问该私有目录的服务器账号运行管理命令，同时备份数据库和密钥。查询服务可通过部署后的 HTTPS 地址单独访问。

选择托管服务时，要有持久磁盘和仅供组委会使用的管理终端。例如可在获批准的 Render Python 服务上将磁盘挂载到 `/var/data`，设置 `GD2027_TRACKING_DIR=/var/data/gd2027`，启动 `gunicorn 'abstract_tracking.web:create_app()'`，再从托管终端执行 `init`、`import-csv` 和 `set-status`。服务器重启后同一磁盘上的状态和历史仍可查询。[Render 持久磁盘](https://render.com/docs/disks) · [Render 终端](https://render.com/docs/ssh)

## 图片来源

首页顶部校园照片使用用户提供的 `figure/University-of-Liverpool-Image-Gallery-2.jpg.webp`，图片文件未改动。

`assets/images/liverpool-waterfront.jpg`：**Liverpool skyline from the Mersey Ferry - 2012-05-27.JPG**，作者 **Rept0n1x**，经 Wikimedia Commons 获取，**CC BY-SA 3.0**。

- 来源：https://commons.wikimedia.org/wiki/File:Liverpool_skyline_from_the_Mersey_Ferry_-_2012-05-27.JPG
- 许可：https://creativecommons.org/licenses/by-sa/3.0/
- 网站通过 CSS 裁切和叠加色层以适应版面；图片文件为原始下载文件。署名和许可链接保留在每页页脚。
