"""Run a release shard in two isolated pytest processes on the same runner."""
import json
import os
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path


def verify(reports):
    first, second = reports
    expected = Counter(first['collected'])
    if not expected or expected != Counter(second['collected']):
        raise ValueError('Release workers collected different or empty suites')
    actual = Counter(first['started'] + second['started'])
    if actual != expected or set(first['started']) & set(second['started']):
        raise ValueError('Release workers missed or duplicated tests')
    print(f'Verified {sum(actual.values())} test starts across both workers')


def worker(lane, output, shard):
    import pytest
    collected, started, failures = [], [], []

    class Partition:
        @pytest.hookimpl(trylast=True)
        def pytest_collection_modifyitems(self, config, items):
            collected.extend(item.nodeid for item in items)
            # The longest files each fill a shard. Split even a single parametrized file.
            keep = set(sorted(collected)[lane::2])
            config.hook.pytest_deselected(items=[item for item in items if item.nodeid not in keep])
            items[:] = [item for item in items if item.nodeid in keep]

        def pytest_runtest_logstart(self, nodeid, location):
            started.append(nodeid)

        def pytest_runtest_logreport(self, report):
            if report.failed:
                failures.append((report.nodeid, report.when, len(started)))

    result = pytest.main(['-v', '-p', 'no:cacheprovider', '-o', 'faulthandler_timeout=120', '@'+shard], plugins=[Partition()])
    Path(output).write_text(json.dumps(dict(collected=collected, started=started, failures=failures)), encoding='utf8')
    return result


def failure_context(lane, report):
    for node, phase, end in report['failures']:
        before = report['started'][:end-1]
        files = list(dict.fromkeys(n.split('::', 1)[0] for n in before))
        yield f'Worker {lane} failed {node} ({phase}), previous test: {before[-1] if before else "none"}'
        yield f'Worker {lane} preceding files: {" ".join(files)}'


def run(shard):
    with tempfile.TemporaryDirectory() as d:
        reports = [Path(d)/f'{i}.json' for i in range(2)]
        processes = [subprocess.Popen([sys.executable, '-m', 'tools.release_tests', str(i), str(path), shard],
                                      env={**os.environ, 'PYTHONHASHSEED':'1640'})
                     for i, path in enumerate(reports)]
        codes = [p.wait() for p in processes]
        if any(codes):
            for lane, path in enumerate(reports):
                if codes[lane] and path.exists():
                    for line in failure_context(lane, json.loads(path.read_text(encoding='utf8'))):
                        print(line, flush=True)
            raise SystemExit(f'Release worker failures: {codes}')
        verify([json.loads(path.read_text(encoding='utf8')) for path in reports])


if __name__ == '__main__':
    if len(sys.argv) == 2: run(sys.argv[1])
    else: sys.exit(worker(int(sys.argv[1]), *sys.argv[2:]))
