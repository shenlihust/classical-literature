# 第一优先级内容补齐 Implementation Plan

> **For agentic workers:** 使用原生顺序执行；本次用户已授权核对后导入，不另设批准步骤。

**Goal:** 核对底本、别名及重复作品后，追加第一优先级作者与代表作；孔子仅补人物资料和现有《论语》关系。

**Architecture:** 新建不可变内容批次，复用规范化导入器；导入前执行只读审计和事务回滚演练。孔子与作品采用有出处的非作者关系，不写入作者关联。

**Tech Stack:** Python、FastAPI、PostgreSQL、Next.js。

**Spec:** 当前用户授权与上一轮第一优先级清单。

## Global Constraints

- 不重建数据库；结构变化以直接 SQL 执行并同步 `db/schema.sql`。
- 只追加草稿，不发布、不重启、不提交、不推送；保留原正文、作者、译注和用户数据。
- 新增正文保存可追溯底本，不复制现代译注；不确定生卒、归属和异文明确说明。
- 孔子不是《论语》的独著作者，不建立 `work_authorship` 或作者档案。

## Review Focus

- 同名异篇、别名、简繁及正文相同/包含关系必须拦截或复用。
- 导入失败整批回滚，重复执行不增加数据，已应用包变化拒绝覆盖。
- 孔子关系只指向现有《论语》作品；发布查询继续隐藏草稿。
- 原有规范表逐行快照保持，全文与段落重建一致。
- 底本必须有固定链接或版本、内容哈希和首尾核验。

### Task 1: 底本与候选包

**Files:** `data/editorial/priority-one/`、`docs/第一优先级补齐记录.md`。

- [x] 核对目标数据库；整理元稹、晏几道、曾巩、白朴、张九龄、李之仪、贺铸、刘基、袁宏道、张溥的代表作及人物资料。
- [x] 包含上一轮 P1 单篇《秋夜曲》《哥舒歌》《杂诗》；匿名/传统署名不虚构生平。
- [x] 核对底本、别名、正文重复及选段范围，保存审计清单。

### Task 2: 追加导入与人物关系

**Files:** `src/classical_literature/priority_one.py`、`db/person-work-relation.sql`、`db/schema.sql`、`src/classical_literature/repository.py`、相关前端展示。

- [x] 复用 `Normalizer`，新增包指纹、快照保护、dry-run 与回读验证。
- [x] 新增带证据的非作者人物作品关系；孔子仅创建人物与《论语》关系。
- [x] API 与页面区分创作作品和相关文献。

### Task 3: 验证及本机应用

**Files:** `tests/test_priority_one.py`、实施记录。

- [x] 测试重复、失败回滚、旧数据不变、孔子无作者关联及草稿隔离。
- [x] 后端 pytest、Ruff；如修改前端，执行 typecheck、lint、build 并检查桌面/手机。
- [x] 核对目标后执行关系表 SQL、dry-run、正式导入、幂等重跑和逐项回读，记录实际数量。
