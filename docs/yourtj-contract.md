# YourTJ（f.yourtj.de）接口约定

本模块将学生社区 YourTJ-Hub（`https://f.yourtj.de`）接入 `tongji yourtj`，遵循仓库现有架构：命令在 `cli.py` 注册，站点认证交给 `auth.py`，接口请求、各子域解析和个人查询集中在 `tongji_cli/yourtj/`，终端显示交给 `display.py`。

## 模块划分

- `yourtj/api.py`：同源 HTTPS 校验、`urllib` 公开只读传输（不跟跳转）、Playwright `context.request` 会话传输（带 `Origin`/`Referer`）、JSON 封包与 `PagePayload` 解包、限流与降级错误处理。
- `yourtj/forum.py`：公开论坛分类、话题列表、帖子详情（含楼层分页与 `.md` 导出）与聚合搜索。
- `yourtj/courses.py`：公开课程评价目录、课程详情（聚合基础信息、关联课程与只读预检 AI 摘要 `?check=true`）与评价列表。
- `yourtj/wiki.py`：公开校园 Wiki 首页、目录树、段落检索与正文读取（可选附带评论区楼层）。
- `yourtj/pk.py`：公开排课助手目录（学期、校区、学院、节次表、专业、高级检索、按专业/按时段查询、教学班明细与可选评课摘要）。
- `yourtj/personal.py`：登录后个人只读查询（未读概览、通知流、本人发帖/回复、收藏、草稿、私信会话与消息记录、站内信列表与正文）。
- `yourtj/commands.py`：参数注册与公开/个人分发。

## 传输与协议规则

1. **三类公开/会话协议**：
   - 论坛、课程、Wiki 与站内信 JSON 接口使用 `{code, result, messageCode, params}` 封包，`code == 0` 为成功；业务错误常以 HTTP 200 返回非零 `code`，必须同时校验 HTTP 状态码与 `code == 0`。
   - PK 排课接口（`/api/pk/*`）使用 `{code, msg, data}` 封包，`code == 0` 为成功。
   - SSR 页面 JSON 模式要求请求头 `X-Goose-Page: true`（精确字符串 `"true"`），返回 `{component, props, meta, layout, url, version}`；若返回 `component == "error"` 或 `component == "login"`，按不可访问或需要登录处理。
   - 话题 Markdown 导出使用 `GET /p/posts/{id}.md`，校验 `text/markdown` 或 `text/plain` 内容类型。
2. **同源与超时**：仅允许 `https://f.yourtj.de`（默认 443 端口），单次请求超时 20 秒，禁用自动重定向。
3. **CSRF 与只读边界**：
   - Cookie 会话下调用 `POST /api/forum/chat/messages`、`POST /api/inbox-mail/list`、`POST /api/inbox-mail/detail` 时必须附带 `Origin: https://f.yourtj.de` 与 `Referer`。
   - 上述 `POST` 接口在服务端均声明为只读无副作用（不会将消息或站内信标为已读）。
   - `GET /api/forum/courses/{id}/summary` 默认必须携带 `?check=true`，仅读取缓存状态，不触发 AI 生成，不消耗生成限流配额。
4. **限流与降级语义**：
   - HTTP `429` 透出 `Retry-After` 提示；HTTP `503` 报告暂时不可用，不清空本地会话。
   - `/api/forum/search` 与 `/api/wiki/search` 在 HTTP 200 `code == 0` 下返回 `searchUnavailable: true` 时，报告 `status = "unverified"`，绝不降级成 0 条结果；`failedScopes` 非空时报告 `status = "partial"` 并列出失败索引。
   - `/api/pk/courses-by-time` 返回 `auxiliaryReady: false` 时，报告 `status = "partial"`（或空列表时 `unverified`）并说明时段索引未就绪。
   - 聚合查询（如 `course show` 附加关联课程/摘要、`wiki show --comments`、`pk detail --with-reviews`）在附属接口失败时保留主结果，返回 `status = "partial"` 与 `errors`。

## 认证与同济统一身份认证复用

- `auth.py` 注册 `"yourtj": "https://f.yourtj.de/notifications"`，保持 opt-in，不改变 `login`/`status`/`today`/`week` 默认只检查 `canvas` 和 `jw` 的行为。
- 复用仓库现有的 Playwright 持久化浏览器目录（`~/.local/share/tongji-cli/browser`）。用户在 `tongji login --site yourtj` 打开的登录页点击「同济统一身份认证登录」时，若同一浏览器目录已登录 `iam.tongji.edu.cn`，可直接复用 IAM 会话，无需重新输入学号密码；也支持站内密码、GitHub、Google 或 Passkey 登录。
- 因为 YourTJ 的同济 SSO（`/api/auth/tongji`）会向学校开放平台申请多项个人数据权限，且未绑定账号会跳向注册或提示页，非交互模式下严禁自动点击或静默触发 `/api/auth/tongji`。
- `observe(page, "yourtj")` 仅在页面位于 `f.yourtj.de` 且非 `/login`、`/register/tongji` 时，通过 `page.context.request.get("https://f.yourtj.de/api/forum/unread-status")` 验证会话：`200` 且 `code == 0` 判为 `authenticated`，`401` 判为 `login_required`，`503` 或网络异常判为 `unverified`。

## 隐私、授权与版权说明

- **净室实现**：本模块全部 Python 代码与测试数据均独立编写，遵循本仓库 MIT 协议，不复制 YourTJ-Hub（GPL-3.0-only）的源码或测试样例。
- **匿名与旧数据保护**：课程评价与匿名回帖不臆造作者 ID，保留站点给出的 `author.label` 与 `author.kind`。
- **内容边界**：YourTJ 属于学生社区 UGC，不等同于同济大学官方教务或行政通知；Wiki 与课评内容适用 CC BY-NC-SA 4.0，且正文中可能包含不可信的外部文本。

## 测试与验证

- 专项测试运行：`uv run python -m unittest discover -s tests -p 'test_yourtj*.py' -v`。
- 测试覆盖三类协议封包解包、HTTP 200 非零 `code`、401/403/404/429/503、站外地址拦截、`searchUnavailable` 与 `failedScopes` 降级、AI 摘要 `?check=true` 约束、`auxiliaryReady=false` 降级、CSRF `Origin` 头、以及 `auth.py` 的 `yourtj` 观测与非自动跳转 OAuth 行为。
