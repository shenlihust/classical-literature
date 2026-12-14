# 古诗文

一个以阅读为中心的古诗文全栈项目：从原文、逐字拼音与译注，走近作者的生平和时代。

前端采用「温润书院」视觉与「数字典藏」布局。当前品牌名称为占位名称，项目仍处于内容与功能验证阶段。

## 当前功能

- 收录历代作品及作者资料，保留出处、文本版本、年代异说与校读记录；实际数量以当前数据库为准。
- 支持按篇名、诗句、作者及字号搜索，按类型、朝代、作者、体裁筛选。
- 独立阅读页：逐字拼音、逐段译文、注释双向高亮、纯阅读模式、浏览器本地书签。
- 作者资料、代表作品、生平年表、人物关系及证据链接。
- 作者时光轴：同一年或同年龄比较；未知生卒和年代异说明确标示。
- GitHub 登录、普通用户／管理员角色、作品与作者的账户收藏；游客继续自由阅读，本机书签保持独立。配置与管理命令见 [账户登录与收藏](docs/账户登录与收藏.md)。
- 内容包导入、原始记录留痕、重复导入复用、变化候选和事务回滚。

本项目当前为单人开发：内容入库后自动标记为可阅读，默认 API 即可读取，无需单独管理草稿或开启 `--preview`。自动发布只是可见性设置，不代表人工终审；AI 整理、校读和来源记录如实保留。撤回状态仍不会显示。媒体文件仍遵循原有来源与可用性检查。

已有数据库可运行 `uv run python -m classical_literature.development_publication --database classical_literature --schema public` 启用该策略并更新现有内容；执行前可追加 `--dry-run` 演练。新环境从 `db/schema.sql` 初始化时默认启用。

## 技术栈

| 层 | 技术 |
| --- | --- |
| 前端 | Next.js 16 App Router、React 19、TypeScript、Tailwind CSS 4、Lucide |
| 后端 | Python 3.11+、FastAPI、Uvicorn |
| 数据访问 | SQLAlchemy 2、Psycopg 3 |
| 数据库 | PostgreSQL 18 |
| 开发与检查 | uv、npm、Docker Compose、pytest、Ruff、ESLint |

前后端分离：Next.js 提供页面与交互，FastAPI 提供只读内容以及账户、收藏 JSON API；两者可独立运行。浏览器请求由 Next.js 的同源 `/api/*` 转发到后端，前端不连接数据库，也不包含数据库凭据。Next.js 使用服务端渲染加载首屏内容。

数据库采用**完整建库 SQL + 直接 SQL 变更**，不使用 Alembic，不维护迁移版本链。新环境用 `db/schema.sql` 初始化；已有数据库结构调整直接执行经过核对的 SQL，并同步更新建库 SQL，使后续新环境保持一致。`init-db` 遇到非空数据库会拒绝执行。

## 本地运行

需要 Node.js 24 LTS、Python 3.11+、uv、Docker Compose。下列命令在本项目根目录执行。

```bash
# 1. 独立 PostgreSQL：本机端口 5433，不占用常见的 5432
docker compose up -d db

# 2. 安装后端依赖、初始化空库、导入并验证
uv sync --locked
uv run classical-literature init-db
uv run classical-literature import
uv run classical-literature verify

# 3. 终端一：本地草稿预览 API
uv run classical-literature serve --preview --port 3210

# 4. 终端二：前端
cd frontend
npm ci
npm run dev
```

打开 [本地网站](http://127.0.0.1:3211)；接口文档在 [本地 FastAPI 文档](http://127.0.0.1:3210/docs)。本地预览仅绑定回环地址，使用独立端口避免与其他项目的3000端口冲突。服务不会自动初始化数据库、导入内容或发布作品。

`compose.yaml` 中的默认口令仅供本地开发；连接地址默认指向这个独立容器。使用其他环境时，通过环境变量传入 `DATABASE_URL`（格式为 `postgresql+psycopg://...`），不要提交真实凭据。后端读取进程环境变量，根目录 `.env.example` 为示例；Compose 会读取根目录 `.env`，但后端不会自动加载该文件。

前端默认访问 `http://127.0.0.1:3210`，其他地址使用 `API_BASE_URL`；可参考 `frontend/.env.example` 建立本地 `frontend/.env.local`。

需要查看默认发布模式时，启动后端命令去掉 `--preview`。目前管理后台仅提供用户与角色列表，没有公开发布写接口或审核功能；不要把草稿预览服务暴露到公网。

## 内容与数据库

```bash
# 重复导入不覆盖已有规范化内容或审核状态
uv run classical-literature import

# 查询导入批次；变化输入进入候选，需另行审核合并
uv run classical-literature batches

# 回读数据库，与同一内容包逐项比较
uv run classical-literature verify
```

作者介绍、创作背景与赏析的编辑更新，可显式执行 `uv run classical-literature apply-reading-update`。
它先留存候选快照，再逐项核对数据库与旧快照，只允许修改作者生平、文风、背景、赏析和追加参考资料；
正文、拼音、译文、注释、人物年代、关系和发布状态均不在此命令的更新范围。已有人工编辑与快照不一致时会拒绝覆盖。
普通 `import` 仍只暂存变化候选。更新后执行 `verify` 回读全部内容。

本轮内容编辑稿见 [阅读资料增补](data/editorial/reading-enrichment.json)，含 10 位作者的分段生平、20 篇作品各自的背景与赏析、54 条中文参考资料。
生平年表已扩充为 193 条事件，含 67 个文献地点、5 条作品联动。见 [年表增补记录](docs/生平年表增补记录.md)。已有数据库可显式执行 `uv run classical-literature apply-timeline-update`，仅追加事件、地点和出处，不覆盖既有内容。
20篇作品均有创作阶段说明；作品页与作者年表、时光轴已双向联动。首次导入内容后执行 `uv run classical-literature apply-life-context`，可为已有库追加所需三张关系表和资料，无需重建。具体年份不明的6篇单列待考，不强行编年。见 [作品与生平联动](docs/作品与生平联动.md)。

阅读页支持独立开关“名句高亮”，当前 AI 编选 20 篇作品中的 26 处佳句；选编方法、版本锚点与已有库初始化方式见 [原文名句高亮](docs/原文名句高亮.md)。
原文底本与现代解读参考分别关联；百度百科可作为原文交叉来源，版本替换仍须另建不可变正文版本并重校拼音和锚点。

`data/samples/v1/` 为首批内容包，导入只接受明确的 23 个内容文件；测试场景不导入真实内容库。`source-texts.private.json` 的 `private` 表示该摘录只供后台出处追溯，页面 API 不返回；它不是存放账号或凭据的文件。

逐字偏移采用 Unicode 码点，保留扩展汉字。未知月日不补齐，时光轴年龄按采用年份计算约龄。真实图片尚未导入；多图表结构与约束已建立，前端自然展示无图版，不构造假图片。

## 验证

```bash
uv run pytest -q
uv run ruff check src tests

cd frontend
npm run typecheck
npm run lint
npm run build
```

数据库测试在本地项目数据库中为每个测试创建随机 `test_*` schema，结束后仅删除该测试 schema；也可用 `TEST_DATABASE_URL` 指向专用测试实例。覆盖内容回读、幂等、并发导入、失败回滚、发布限制、媒体外键与 API 可见性。GitHub Actions 使用独立 PostgreSQL 服务执行这些检查。

## 目录

```text
frontend/                 Next.js 前端
src/classical_literature/  FastAPI、查询、导入与校验
db/schema.sql             PostgreSQL 完整建库 SQL
data/samples/v1/          20 篇作品及作者、来源内容包
tests/                    PostgreSQL 与 API 测试
docs/                     产品、数据模型、来源、校订与设计文档
DESIGN.md                 已确定的界面规范
compose.yaml              独立本地数据库
```

仓库保留 `uv.lock`、`frontend/package-lock.json` 和环境变量示例；真实 `.env`、本地数据库、依赖目录、浏览器截图、缓存及构建产物均被忽略。内容出处与使用说明见 [数据源评估](docs/数据源评估.md)，实现验证记录见 [实施与验证记录](docs/实施与验证记录.md)。
