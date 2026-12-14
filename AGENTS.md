# 项目协作约定

- 本项目是独立古诗文全栈项目。前端 Next.js / React / TypeScript / Tailwind CSS，后端 FastAPI / SQLAlchemy / Psycopg，数据库 PostgreSQL。
- 不使用 Alembic，不创建数据库迁移版本链。结构变更直接执行明确 SQL，先确认数据库和 schema，回读检查，并同步 `db/schema.sql` 作为新环境建库基线。
- `init-db` 仅用于空库。已有内容库不得通过重建、清空后重导来代替结构变更。
- 前端只调用 API；后端只从规范化关系表返回阅读数据，不把原始来源 payload 或后台底本摘录交给前端。
- 原文和句段采用不可变版本，偏移按 Unicode 码点；不能把 JavaScript UTF-16 字符索引当作码点索引。
- AI 校读不等于人工终审。默认查询只返回已发布内容，草稿预览必须显式开启并限本机。
- 遵循 `DESIGN.md` 的既定风格；不把后续 AI、图谱或媒体能力做成无效按钮。
- GitHub 仓库不得包含真实凭据、`.env`、本地数据库、构建产物或调试缓存。用户未要求时不提交、推送或部署。
- 修改后运行与范围相称的检查：后端 `uv run pytest -q`、`uv run ruff check src tests`；前端 `npm run typecheck`、`npm run lint`、`npm run build`。界面变更用真实浏览器检查桌面与手机。
