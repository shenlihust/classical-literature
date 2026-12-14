# Codex 阅读稿并行生成 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 按用户要求将既有串行队列切换为四批并行，继续使用 Codex，保留完整来源、许可和已完成结果。

**Architecture:** 单一调度器将作品分为互不重复的批次，线程池最多同时运行四个文本生成任务。主线程校验生成结果并串行导入；队列锁防止重复启动，状态文件原子更新，停止请求只阻止新批次并等待在途任务。

**Tech Stack:** Python 标准库 concurrent.futures / fcntl / signal，现有 Codex CLI 和 PostgreSQL 导入器。

**Spec:** 用户本次指令，以及 `docs/Codex阅读稿整理流程.md` 的来源、许可和草稿保护约定。

## Global Constraints

- 模型固定 `gpt-6.1-sol`，仅调用 Codex；不使用 GLM。
- 保留逐篇原文哈希、来源、提示词、生成时间、CC BY-SA 4.0 许可和草稿状态。
- 不更改原文、已存在的译注或发布状态；不提交、推送或部署。
- 本次由当前会话直接实现和验证，用户已授权修改与运行，无需再次确认。

## Review Focus

- 在途批次完成顺序不同：每篇仅分配一次，导入在主线程执行。
- 一个批次失败：保留其他批次成果，失败作品进入重试记录。
- 用量限制或停止请求：停止派发，收齐在途结果，状态准确列出未完成数。
- 重复启动：非阻塞进程锁拒绝第二个生成器。
- 进度文件被同时读取：原子替换，运行开始立即更新，避免旧的“完成”状态误导。

## Task 1: 有界并发、切换与验证

**Files:** `scripts/generate_codex_readings.py`、`scripts/run_codex_reading_queue.py`、`tests/test_codex_generation.py`、`docs/Codex阅读稿整理流程.md`。

**Interfaces:** 生成器新增 `--workers`（默认 4），调度函数 `run_batches` 接收作品、并发数与停止事件；控制器传递并发数。

- [x] 添加有界并发、批次不重叠、串行导入、失败收集和停止派发测试。
- [x] 实现线程池调度、进程锁、原子进度、独立批次日志及信号停止处理。
- [x] 运行聚焦测试、后端全套测试及 Ruff；前端未变，不重复构建。50 项测试通过，Ruff 通过。
- [x] 核对并停止旧队列进程，恢复有效缓存，启动四批并行队列。旧队列完成在途批次后切换，75 份已导入生成包均复用。
- [x] 现场确认四个 Codex 调用与至少一个并行批次成功导入，回读来源和许可。首两个完成批次共 24 篇已入库，逐篇确认来源、模型、许可、批次记录、原始生成包及草稿状态；未见失败，调度器继续保持四批在途。
