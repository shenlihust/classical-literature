"""并行运行剩余 Codex 阅读稿队列；串行导入，保留已验证结果，有限重试。"""
import argparse
import json
import os
import subprocess
import sys
import time

from classical_literature.codex_reading import import_codex_readings
from classical_literature.db import PROJECT_ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wait-pid', type=int)
    parser.add_argument('--passes', type=int, default=3)
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    if args.wait_pid:
        print(json.dumps({'status': 'waiting_for_initial_pass', 'pid': args.wait_pid}), flush=True)
        while True:
            try:
                os.kill(args.wait_pid, 0)
            except ProcessLookupError:
                break
            time.sleep(20)
    for number in range(1, args.passes+1):
        # Resume any generated files that passed validation before an interrupted import.
        print(json.dumps({'resume_import': import_codex_readings()}, ensure_ascii=False), flush=True)
        command = [sys.executable, str(PROJECT_ROOT/'scripts/generate_codex_readings.py'),
                   '--import-validated', '--workers', str(args.workers)]
        completed = subprocess.run(command, cwd=PROJECT_ROOT, check=False)
        if completed.returncode:
            print(json.dumps({'status': 'process_failed', 'pass': number, 'exit_code': completed.returncode}), flush=True)
            return
        status = json.loads((PROJECT_ROOT/'var/codex-reading/status.json').read_text())
        if status.get('status') == 'stopped':
            print(json.dumps({'status': 'needs_attention', 'pass': number,
                              'reason': '生成器已停止派发并收齐在途任务；不自动重新启动。'}, ensure_ascii=False), flush=True)
            return
        if not status.get('failures') and status.get('remaining_this_run', 0) == 0:
            print(json.dumps({'status': 'queue_complete', 'pass': number}), flush=True)
            return
        reasons = ' '.join(r['reason'] for r in status.get('failures', []))
        if '用量或速率限制' in reasons or not status.get('saved_this_run'):
            print(json.dumps({'status': 'needs_attention', 'pass': number,
                              'failed_count': len(status.get('failures', [])),
                              'reason': '服务限制或本轮没有进展；保留全部已完成结果，停止自动重试。'}, ensure_ascii=False), flush=True)
            return
    print(json.dumps({'status': 'review_failed_items', 'passes': args.passes}), flush=True)


if __name__ == '__main__':
    main()
