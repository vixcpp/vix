#!/usr/bin/env python3
"""Local raw measurements for the Vix benchmark sources. No official results."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import resource
import shutil
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parent


def identity(command):
    result = subprocess.run(command, text=True, capture_output=True, check=True)
    return result.stdout.strip().splitlines()[0]


def measure(argv, cwd):
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        start = time.monotonic_ns()
        process = subprocess.Popen(argv, cwd=cwd, stdout=out, stderr=err)
        _, status, usage = os.wait4(process.pid, 0)
        process.returncode = os.waitstatus_to_exitcode(status)
        end = time.monotonic_ns()
        out.seek(0)
        err.seek(0)
        stdout = out.read().decode('utf-8', 'replace')
        stderr = err.read().decode('utf-8', 'replace')
    return {
        'argv': [str(x) for x in argv],
        'cwd': str(cwd),
        'exit_status': os.waitstatus_to_exitcode(status),
        'wall_ns': end - start,
        'user_cpu_s': usage.ru_utime,
        'system_cpu_s': usage.ru_stime,
        'peak_child_rss_kib_linux': usage.ru_maxrss if platform.system() == 'Linux' else None,
        'stdout': stdout,
        'stderr': stderr,
    }


def require_success(record):
    if record['exit_status'] != 0:
        raise RuntimeError(f"failed: {record['argv']}\n{record['stderr'][-4000:]}")
    return record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--vix', default=shutil.which('vix'))
    parser.add_argument('--output-dir', required=True, type=Path)
    parser.add_argument('--repeats', type=int, default=5)
    parser.add_argument('--warmups', type=int, default=2)
    args = parser.parse_args()
    if not args.vix or args.repeats < 1 or args.warmups < 0:
        parser.error('supply an installed Vix executable and nonnegative run counts')
    vix = Path(args.vix).resolve()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    metadata = {
        'schema': 1,
        'created_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'host': platform.uname()._asdict(),
        'python': platform.python_version(),
        'vix_path': str(vix),
        'vix_sha256': hashlib.sha256(vix.read_bytes()).hexdigest(),
        'vix_version': identity([vix, '--version']),
        'compiler': identity([os.environ.get('CXX', 'c++'), '--version']),
        'repeats': args.repeats,
        'warmups': args.warmups,
        'files_input_bytes': 1048576,
        'files_read_count': 64,
        'environment_overrides': {k: os.environ[k] for k in ('CXX', 'CC', 'VIX_SELECTED_SDK_PREFIX') if k in os.environ},
    }
    (args.output_dir / 'environment.json').write_text(json.dumps(metadata, indent=2) + '\n')
    with tempfile.TemporaryDirectory(prefix='vix-bench-') as workspace, (args.output_dir / 'results.jsonl').open('w') as raw:
        base = Path(workspace)
        def record(name, index, argv, cwd):
            result = require_success(measure(argv, cwd))
            result.update(workload=name, iteration=index)
            raw.write(json.dumps(result) + '\n')
            raw.flush()
            return result
        for index in range(args.warmups + args.repeats):
            project = base / f'plain-cold-{index}'
            project.mkdir()
            shutil.copy(ROOT / 'src/plain.cpp', project / 'main.cpp')
            result = record('plain_cold_release_build', index, [vix, 'build', 'main.cpp', '-r', '-o', 'main'], project)
            if index < args.warmups:
                continue
            if not (project / 'main').is_file():
                raise RuntimeError('cold build did not publish main')
        warm = base / 'plain-warm'
        warm.mkdir()
        shutil.copy(ROOT / 'src/plain.cpp', warm / 'main.cpp')
        require_success(measure([vix, 'build', 'main.cpp', '-r', '-o', 'main'], warm))
        for index in range(args.warmups + args.repeats):
            record('plain_warm_release_build', index, [vix, 'build', 'main.cpp', '-r', '-o', 'main'], warm)
        files = base / 'files'
        files.mkdir()
        shutil.copy(ROOT / 'src/files.cpp', files / 'files.cpp')
        (files / 'payload.txt').write_bytes(b'v' * 1048576)
        payload = files / 'payload.txt'
        require_success(measure([vix, 'build', 'files.cpp', '-r', '-o', 'files-app'], files))
        for index in range(args.warmups + args.repeats):
            result = record('files_cached_read_64x1mib', index, [files / 'files-app', payload], files)
            if result['stdout'].strip() != '67108864':
                raise RuntimeError('Files workload produced unexpected byte count')
    print(args.output_dir / 'results.jsonl')


if __name__ == '__main__':
    main()
