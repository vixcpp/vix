# Vix benchmark method

These sources define an initial reproducible measurement set. They do not contain official performance results or comparisons. Official results require a controlled, publicly described machine, fixed software versions, repeated runs, raw files, and review of variance and environmental effects.

The runner measures a fresh Release build of a plain source file, a warm Release build of the same file, and a Files Domain executable reading a 1 MiB input 64 times. It verifies the published executable and the Files byte count. The Files workload is deliberately small enough to be influenced by the operating-system page cache; it measures this specific cached-read scenario, not storage-device throughput. Build timings include CLI startup, planning, compiler, linker, and output publication. They are not compiler-only timings.

On a qualified Linux host with an installed Vix CLI and matching SDK:

```sh
python3 benchmarks/run.py --vix "$(command -v vix)" --output-dir /tmp/vix-benchmark-local --warmups 2 --repeats 5
```

The runner uses isolated temporary projects and writes `environment.json` plus one JSON object per execution to `results.jsonl`. Each result records the workload name, iteration, argv, working directory, status, wall time in nanoseconds, child CPU time, Linux child peak RSS, and captured output. `environment.json` records the host, compiler, Vix version and executable digest, run counts, and relevant environment overrides. The source files and runner revision identify the workload implementation.

For an official campaign, additionally record CPU model, memory, storage, power policy, kernel, compiler target and flags, filesystem, background load, and whether caches were cold or warm. Repeat experiments across fresh process instances and publish the raw files. The local runner does not control CPU frequency, page cache, or concurrent host activity; its output must not be presented as an authoritative product benchmark.
