import fcntl
import runpy
import sys
import threading
from copy import deepcopy
from pathlib import Path

import pytest

generation = runpy.run_path(str(Path(__file__).resolve().parents[1]/'scripts/generate_codex_readings.py'))
validate = generation['validate']


def test_generated_reading_rejects_missing_paragraphs_and_unanchorable_notes():
    work = {'id': 'example', 'display_text': '𠀀山有木，清泉流石。\n月照远人，归舟入暮。',
            'paragraphs': [{'id': 'p1', 'text': '𠀀山有木，清泉流石。'},
                           {'id': 'p2', 'text': '月照远人，归舟入暮。'}]}
    row = {'work_id': 'example', 'translations': [
        {'paragraph_id': 'p1', 'text': '高高的山上长着树木，清澈的泉水在石头上流过。'},
        {'paragraph_id': 'p2', 'text': '月光照着远行的人，归来的小舟驶入暮色之中。'}],
        'annotations': [{'term': '清泉', 'content': '清澈的泉水。'},
                        {'term': '归舟', 'content': '返回的小船。'}],
        'background': '此诗以山中泉水和月下归舟构成场景，正文由山林转向行旅者；具体作年和人物身份不能仅由所给原文确定。',
        'appreciation': '前半以树木与泉水展开山林近景，后半转入月光照着的远行人和小船，视线由静物移向行旅。清泉流动与归舟前行彼此呼应，月光和暮色又共同标示时间的推进。诗没有直接说明归人心情，而让读者从舟入暮色的形象中体会旅途将尽的感受。'}
    assert validate(work, row) is row
    missing = deepcopy(row)
    missing['translations'].pop()
    with pytest.raises(ValueError, match='coverage/order'):
        validate(work, missing)
    switched = deepcopy(row)
    switched['translations'].reverse()
    with pytest.raises(ValueError, match='coverage/order'):
        validate(work, switched)
    bad_note = deepcopy(row)
    bad_note['annotations'][0]['term'] = '只在标题中的词'
    with pytest.raises(ValueError, match='missing from body'):
        validate(work, bad_note)
    abridged = deepcopy(row)
    abridged['translations'][0]['text'] = '山中有清澈泉水，以下省略其他原文的翻译。'
    with pytest.raises(ValueError, match='Abridged'):
        validate(work, abridged)


def scheduler(tmp_path, monkeypatch, generate, importer=None):
    run = generation['run_batches']
    monkeypatch.setitem(run.__globals__, 'RUNS', tmp_path)
    monkeypatch.setitem(run.__globals__, 'generate', generate)
    if importer:
        monkeypatch.setitem(run.__globals__, 'import_codex_readings', importer)
    return run


def jobs(count):
    return [{'id': str(i), 'display_text': '山水'} for i in range(count)]


def test_parallel_batches_are_bounded_disjoint_and_imported_on_main_thread(tmp_path, monkeypatch):
    barrier = threading.Barrier(2, timeout=5)
    lock = threading.Lock()
    active, maximum = 0, 0
    generated, imported = [], []

    def generate(batch, number, *, timeout):
        nonlocal active, maximum
        with lock:
            active += 1
            maximum = max(maximum, active)
            generated.extend(w['id'] for w in batch)
        barrier.wait()
        with lock:
            active -= 1
        return {'saved': [w['id'] for w in batch], 'failed': [], 'usage': {}}

    def importer(*, files):
        assert threading.current_thread() is threading.main_thread()
        imported.extend(p.stem for p in files)
        return {'works_updated': len(files)}

    run = scheduler(tmp_path, monkeypatch, generate, importer)
    report = run(jobs(8), workers=2, batch_size=2, batch_chars=100,
                 timeout=10, import_validated=True, stop_event=threading.Event())
    assert maximum == 2
    assert sorted(generated) == sorted(imported) == [str(i) for i in range(8)]
    assert report['saved_this_run'] == report['imported_this_run'] == 8
    assert report['remaining_this_run'] == 0
    assert report['active_batches'] == report['failures'] == []
    assert report['status'] == 'generation_pass_finished'
    assert (tmp_path/'status.json').exists()
    assert not (tmp_path/'status.json.tmp').exists()


def test_failed_batch_does_not_discard_other_batches(tmp_path, monkeypatch):
    def generate(batch, number, *, timeout):
        if number == 2:
            raise ValueError('invalid paragraph coverage')
        return {'saved': [w['id'] for w in batch], 'failed': [], 'usage': {}}

    run = scheduler(tmp_path, monkeypatch, generate)
    report = run(jobs(6), workers=2, batch_size=2, batch_chars=100,
                 timeout=10, import_validated=False, stop_event=threading.Event())
    assert report['saved_this_run'] == 4
    assert report['remaining_this_run'] == 2
    assert {r['work_id'] for r in report['failures']} == {'2', '3'}
    assert report['active_batches'] == []


@pytest.mark.parametrize('quota', [False, True])
def test_stop_or_quota_drains_inflight_without_dispatching_more(tmp_path, monkeypatch, quota):
    barrier = threading.Barrier(2, timeout=5)
    stop = threading.Event()
    dispatched = []

    def generate(batch, number, *, timeout):
        dispatched.append(number)
        barrier.wait()
        if number == 1:
            if quota:
                raise RuntimeError('Codex 当前用量或速率限制')
            stop.set()
        else:
            # A stopping task can finish before or after another in-flight task.
            assert stop.wait(5)
        return {'saved': [w['id'] for w in batch], 'failed': [], 'usage': {}}

    run = scheduler(tmp_path, monkeypatch, generate)
    report = run(jobs(10), workers=2, batch_size=2, batch_chars=100,
                 timeout=10, import_validated=False, stop_event=stop)
    assert sorted(dispatched) == [1, 2]
    assert report['status'] == 'stopped'
    assert report['queued_works'] == 6
    assert report['active_batches'] == []
    assert report['saved_this_run'] == (2 if quota else 4)
    assert report['service_limited'] is quota


def test_batch_partition_preserves_long_work_without_overlap():
    work = jobs(5)
    work[2]['display_text'] = '山'*20
    batches = list(generation['partition_batches'](work, batch_size=2, batch_chars=5))
    assert [[w['id'] for w in b] for b in batches] == [['0', '1'], ['2'], ['3', '4']]


def test_second_generator_refuses_an_existing_queue_lock(tmp_path, monkeypatch, capsys):
    main = generation['main']
    monkeypatch.setitem(main.__globals__, 'RUNS', tmp_path)
    monkeypatch.setitem(main.__globals__, 'OUT', tmp_path/'generated')
    monkeypatch.setattr(sys, 'argv', ['generate_codex_readings.py', '--limit', '0'])
    with (tmp_path/'queue.lock').open('a') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(SystemExit) as error:
            main()
    assert error.value.code == 2
    assert 'already running' in capsys.readouterr().err
