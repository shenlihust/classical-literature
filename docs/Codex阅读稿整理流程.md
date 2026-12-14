# Codex 阅读稿整理流程

本流程按用户指定使用 **Codex** 整理剩余阅读资料。GLM 仅进行过连接探测，没有用于生成或导入阅读稿。

## 内容与来源

- 输入是本库已收录的完整古代原文、题目、作者与原文出处，不把第三方现代译注改写后冒充项目原创。
- 使用已登录的 Codex 非交互文本调用，模型为 `gpt-6.1-sol`；每次只要求结构化阅读稿。工具调用、文件修改与多代理功能关闭，生成事件中若出现非文字工具活动即拒绝结果。
- 生成进程移除 `ANTHROPIC_*` 环境变量，避免使用其他模型服务；凭据不写入提示词、结果文件、仓库或日志。
- 海棠用于古代底本核对及事实线索参考；百度百科用于可核实事实与参考文献线索。未经授权的现代译文、注释和赏析不整段转载。
- 无法从提供材料确定的具体作年、作地或人物身份，在背景中保留不确定性。

## 逐篇保存与许可

通过结构检查的稿件保存于 `data/editorial/codex-reading/generated/<work_id>.json`，每篇记录：

- 目标作品和不可变版本 ID、原文 SHA-256。
- 全部原文段落的对应译文、正文实存词语注释、背景与赏析。
- Codex 模型、提示词版本与哈希、生成时间、原文来源、原始结果哈希。
- `method: codex_original_reading`、`review_status: draft` 及 CC BY-SA 4.0 内容许可。

自有内容许可见 `CONTENT_LICENSE.md`。数据库保留完整生成包作为不可变来源记录，网站只返回规范化阅读内容及精选来源、署名和许可信息。

## 校验与保护

1. 每篇的段落 ID 与顺序必须全部对应，译文不得缺段或用省略代替全文。
2. 注释词必须实际出现在正文；以 Unicode 码点定位，不能只在标题中出现。
3. 译文长度、注释数量、背景与赏析长度做基本检查；未通过的稿件列入失败记录，不自动落库。
4. 导入前核对目标版本与原文哈希，只追加缺少的资料类型。
5. 导入前后比较已有作品、版本、作者及阅读内容，保留原资料；按导入指纹拒绝静默覆盖。
6. 新稿保持草稿，在本地预览中标记“Codex 独立整理 · 待校订”。结构检查不等于语义正确或人工终审。

## 运行与续跑

```bash
# 只生成指定数量，供检查（单批）
uv run python scripts/generate_codex_readings.py --limit 12 --workers 1

# 生成并把通过校验的新稿作为草稿追加
uv run python scripts/generate_codex_readings.py --limit 48 --workers 4 --import-validated

# 继续整个剩余队列，有限重试失败项
uv run python scripts/run_codex_reading_queue.py --workers 4

# 独立检查与导入已经生成的稿件
uv run python -m classical_literature.codex_reading --dry-run
uv run python -m classical_literature.codex_reading

# 当前实际覆盖与许可统计
uv run python scripts/audit_reading_completeness.py --output data/editorial/reading-expansion/coverage-current.json
```

默认最多四个批次同时生成，每批最多十二篇，并按原文总字数限制批量大小。作品只分配到一个批次；每个批次单独保存提示词、原始结果与事件日志，逐篇记录 `batch_run`。模型、来源、许可及校验规则与串行版本一致。

只有主线程执行数据库导入与状态更新，避免多个生成任务同时修改同一份导入快照。进程锁拒绝重复启动生成器。线程池不会提前提交全部队列，只维持至多 `--workers` 个在途批次。

运行记录位于被 Git 忽略的 `var/codex-reading/`；`status.json` 原子更新，记录实际运行状态、并发数、在途批次、待派发数量、生成及入库数量和失败项。已生成的有效稿件可续跑，已导入内容不会重复追加。收到生成器的 SIGTERM/SIGINT，或遇到服务用量限制、连续失败时，停止派发新批次并等待在途任务完成；控制器不会自动重启已停止的生成器。整个队列只有在状态中的未完成数和失败列表均为空时才算完成。

三篇试跑覆盖叙事诗《卖炭翁》、词《声声慢·寻寻觅觅》及古文《石钟山记》，逐段译文、词语锚点与开放许可已通过导入检查。批量运行期间应以覆盖审计的实际输出为准，不以队列启动或模型生成成功宣称全库已经补齐。
