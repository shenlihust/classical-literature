"""命令行管理入口；网络服务不提供导入或发布写接口。"""
import argparse
import json

from .db import PROJECT_ROOT, database_path, initialize


def main():
    parser = argparse.ArgumentParser(description="古诗文数据库与本地预览")
    parser.add_argument("--db", default=None, help="PostgreSQL URL；默认读取 DATABASE_URL")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init-db", help="使用完整 SQL 初始化空数据库")
    accounts = sub.add_parser("apply-account-schema", help="为已有数据库显式新增账户与收藏表")
    accounts.add_argument("--database", required=True, help="预期数据库名称")
    accounts.add_argument("--schema", required=True, help="预期 schema 名称")
    role = sub.add_parser("set-user-role", help="按 GitHub 数字 ID 设置本站角色")
    role.add_argument("--github-id", required=True, type=int)
    role.add_argument("--role", required=True, choices=["user", "admin"])
    for command in ("import", "verify", "apply-reading-update", "apply-timeline-update"):
        cmd = sub.add_parser(command)
        cmd.add_argument("--input", default=str(PROJECT_ROOT / "data/samples/v1"))
    sub.add_parser("batches", help="查看导入记录")
    life = sub.add_parser("apply-life-context", help="显式增加作品创作阶段表与有据关联")
    life.add_argument("--input", default=str(PROJECT_ROOT / "data/editorial/work-life-context.json"))
    server = sub.add_parser("serve", help="运行内容、账户与收藏 API")
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", type=int, default=3210)
    server.add_argument("--preview", action="store_true", help="限本机，预览未发布内容")
    args = parser.parse_args()
    target = database_path(args.db)
    try:
        if args.command == "init-db":
            result = {"database": "PostgreSQL", **initialize(target)}
        elif args.command == "apply-account-schema":
            from .accounts import apply_account_schema
            result = apply_account_schema(target, args.database, args.schema)
        elif args.command == "set-user-role":
            from .accounts import set_role
            result = set_role(target, args.github_id, args.role)
        elif args.command == "import":
            from pathlib import Path

            from .importer import import_package
            result = import_package(target, Path(args.input))
        elif args.command == "verify":
            from pathlib import Path

            from .verification import verify_database
            result = verify_database(target, Path(args.input))
        elif args.command == "apply-reading-update":
            from pathlib import Path

            from .editorial import apply_reading_update
            result = apply_reading_update(target, Path(args.input))
        elif args.command == "apply-timeline-update":
            from pathlib import Path

            from .editorial import apply_timeline_update
            result = apply_timeline_update(target, Path(args.input))
        elif args.command == "apply-life-context":
            from .life_context import apply_life_context
            result = apply_life_context(target, args.input)
        elif args.command == "batches":
            from .importer import candidate_batches
            result = candidate_batches(target)
        else:
            if args.preview and args.host not in {"127.0.0.1", "::1", "localhost"}:
                parser.error("草稿预览只能绑定本机回环地址")
            import uvicorn

            from .app import create_app
            # OAuth callback query strings contain short-lived authorization codes.
            uvicorn.run(create_app(target, preview=args.preview), host=args.host,
                        port=args.port, access_log=False)
            return
    except (ValueError, OSError) as exc:
        parser.exit(1, f"操作失败：{exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
