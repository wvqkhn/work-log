# Work Log

面向开发者的个人工作日志。整套东西跑在 **Cloudflare Pages + D1** 上：不用买服务器、不用前端框架、不用构建。

每天把做了什么写成带 Markdown 语法的文本，按时间轴浏览，可以贴截图；可选地，用一个 Python 脚本把自己在本地仓库的提交自动汇总进来。

> English version: [README.md](README.md)

![时间轴 · 浅色](preview/timeline-light.png)

## 功能

- **密码登录**：一个共享密码，签发 HMAC 令牌放进 HttpOnly Cookie，有效期 30 天。没有用户表、没有注册流程。
- **时间轴 / 卡片两种视图**：按天分组、新的在上，随时切换，选择存在本地。
- **Markdown 渲染**：标题、列表、行内 `代码` 都正常渲染，不引第三方库。
- **日期范围筛选**：选起始和结束日期即可，可与关键词、按月筛选组合。
- **图片附件**：每条最多 6 张，上传前在浏览器里压到 ≤ 800KB，点缩略图看原图。
- **4 套主题**：浅色、深色（Catppuccin Mocha）、Nord、护眼（Solarized Light），默认跟随系统。
- **导出**：把当前筛选结果导出成 Markdown，图片也一并写入。
- **Git 扫描（可选）**：自动发现本机仓库，按作者过滤提交，统计当天未提交改动，并把每日汇总写进站点；支持回溯历史。

## 技术栈

| 层 | 选型 | 说明 |
|---|---|---|
| 托管 | Cloudflare Pages | 静态文件 + Functions |
| 接口 | Pages Functions | `functions/api/*.js` |
| 数据库 | Cloudflare D1（SQLite） | 一张记录表、一张附件表 |
| 前端 | 单个 HTML 文件 | 原生 JS、CSS 变量、零依赖 |
| 鉴权 | 共享密码 → SHA-256 令牌 | 见 `functions/_middleware.js` |

体积只有几百 KB，跑在 Cloudflare 免费额度内，零成本。

## 从零部署

```bash
git clone https://github.com/wvqkhn/work-log.git
cd work-log
npm i -g wrangler        # 或者直接用 npx wrangler
wrangler login
```

### 1. 建数据库

```bash
wrangler d1 create worklog
```

把输出的 `database_id` 填进 `wrangler.toml`：

```toml
[[d1_databases]]
binding = "DB"
database_name = "worklog"
database_id = "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
```

建表（`seed.sql` 是可选的示例数据）：

```bash
wrangler d1 execute worklog --remote --file=./schema.sql
wrangler d1 execute worklog --remote --file=./seed.sql   # 可选
```

### 2. 配置密码

```bash
wrangler pages secret put WORKLOG_PASSWORD --project-name worklog
wrangler pages secret put WORKLOG_SECRET   --project-name worklog
```

`WORKLOG_SECRET` 随便是段随机字符串；改它会让所有已登录会话失效。

### 3. 部署

```bash
wrangler pages deploy public --project-name worklog --branch main
```

首次部署会自动创建项目，并给出 `https://<随机前缀>.worklog.pages.dev`。打开它，用第 2 步的密码登录即可。

### 4. 自定义域名（可选）

最省事的是在 Pages 控制台 → 项目 → **Custom domains** 里绑定。如果你的 API Token 没有 `Zone.DNS:Edit` 权限，Pages 侧会一直卡在 `pending`；这时用 `gateway/` 里的反代 Worker 绕过，因为 Workers 自定义域会在部署时自动创建 DNS 记录：

```bash
cd gateway
# 改 wrangler.toml：routes 换成你的域名
# 改 index.js：    ORIGIN 换成 https://<随机前缀>.worklog.pages.dev
wrangler deploy
```

## 本地调试

```bash
cp .dev.vars.example .dev.vars     # 填入相同的密码
wrangler pages dev public --d1 DB=<database_id>
```

## Git 扫描（可选）

`scanner/` 是独立的 Python 3 脚本，无第三方依赖。配置从 `scanner/config.json` 读（已被 `.gitignore` 忽略）：

```bash
cd scanner
cp config.example.json config.json
# 改 authors（你的提交邮箱 / 名字）、roots（要扫描的目录）、sites（站点地址）

python3 scan_git.py --collect                  # 发现仓库 → repos.json
python3 scan_git.py --since 2026-12-01         # 当天提交 + 未提交改动
./daily_push.sh                                # 同上，并写入站点
python3 scan_git.py --backfill --months 12     # 回溯历史，每天一条
```

具体行为：

- 在 `roots` 下递归查找 `.git`（跳过 `node_modules`、`dist`、`.venv` 等）
- 只保留作者邮箱或名字命中 `authors` 任一字符串的提交（忽略大小写、包含即算）
- 提交带上短 hash 作为版本号；未提交文件只有在文件 mtime 落在统计当天时才列出
- 写 `repos.json` 前会去掉 remote URL 里的账号密码
- 每天写一条标题为 `Git 提交汇总` 的记录（`project = Git 提交`）；`--backfill` 遇到当天已有汇总会跳过，重复跑不会堆积

想每天自动跑，交给 cron：

```cron
30 22 * * * cd /path/to/work-log/scanner && ./daily_push.sh
```

## 接口

除 `/api/login`、`/api/logout` 外，其余都需要 `wl` Cookie。

| 方法 | 路径 | 参数 |
|---|---|---|
| POST | `/api/login` | `{ "password": "..." }` |
| POST | `/api/logout` | — |
| GET | `/api/entries` | `?month=YYYY-MM` 或 `?from=&to=`，可加 `&q=` |
| POST | `/api/entries` | `{ date, title, content, project, tags, images? }` |
| PUT | `/api/entries/{id}` | 同 POST，另加 `keep: [附件id]` |
| DELETE | `/api/entries/{id}` | — |
| GET | `/api/files/{id}` | 返回图片二进制 |

`images` 是 `{ name, mime, data }` 数组，`data` 为不带 `data:` 前缀的 base64。图片存在 D1，单张上限 800KB，截图够用；要存原图得换 R2。

## 主题

颜色都是 `:root` 上的 CSS 变量，一套主题就是 `public/index.html` 里多一段 `html[data-theme="..."]`。加一套 = 复制一段、改 20 来个色值。

## 截图

| 浅色 | 深色 |
|---|---|
| ![](preview/timeline-light.png) | ![](preview/timeline-dark.png) |

| Nord | 护眼 |
|---|---|
| ![](preview/timeline-nord.png) | ![](preview/timeline-sepia.png) |

## 已知限制

- 定位是单人使用：一个密码、一份数据。要多用户得引入账号体系和按行权限。
- 没有离线模式，也不做同步；就是网页直连 D1。
- 图片以 base64 存 D1，存几十张截图没问题，不适合当相册。
- 扫描器在你自己的机器上跑，只上传汇总文本，不上传代码。

## 许可证

MIT
