# CPU Pulse

A small Python command-line tool that uses Python's `multiprocessing` module to
create controlled load across multiple CPU cores while reporting per-CPU
utilization. Each requested CPU gets an independent worker process, allowing
CPU-bound work to run in parallel instead of being constrained by Python's
Global Interpreter Lock (GIL).

CPU Pulse can use one worker for a focused test or fan out across every logical
CPU on the system. It can also adjust each worker's work-unit size toward a
target system utilization.

> [!CAUTION]
> This program intentionally places sustained load on the CPU. Save important
> work first, watch system temperature and power, and begin with a short duration
> and a single worker. Do not run it on systems you do not own or administer.

## Requirements

- Python 3.10 or newer
- A platform supported by [`psutil`](https://psutil.readthedocs.io/)

## Installation

Create and activate a virtual environment, then install the project:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
```

For development tools and tests, install the `dev` extra instead:

```sh
python -m pip install -e '.[dev]'
```

## Usage

After installation:

```sh
cpu-pulse --cpus 1 --duration 10
```

To create parallel load with four worker processes:

```sh
cpu-pulse --cpus 4 --duration 30
```

Omit `--cpus` to start one worker process per available logical CPU:

```sh
cpu-pulse --duration 30
```

Or run the source file directly:

```sh
python cpu_pulse.py --cpus 1 --duration 10
```

Options:

```text
-c, --cpus       Worker processes to start (default: available CPUs)
-d, --duration   Run time in seconds (default: 10; capped at 14400)
-i, --intensity  Initial work-unit size per worker (default: 1000000)
-a, --adjust     Dynamically adjust work-unit size
-t, --target     Target system CPU utilization, 1–100 (default: 75)
```

Dynamic mode uses total system utilization as feedback:

```sh
cpu-pulse --cpus 2 --duration 30 --adjust --target 70
```

The target is approximate. Other processes, operating-system scheduling,
thermal throttling, and the monitoring interval all affect the observed value.

Press `Ctrl-C` to stop the test; the parent process terminates and joins workers
before exiting.

## Multiprocessing design

CPU Pulse deliberately uses processes rather than threads. CPU-heavy Python
threads normally contend for the GIL, while separate processes have independent
interpreters and can execute CPU-bound work concurrently on different cores.

```text
                     +----------------------+
                     |     Parent process   |
                     | CLI + CPU monitoring |
                     +----------+-----------+
                                |
              starts, supervises, and joins workers
                                |
             +------------------+------------------+
             |                  |                  |
      +------v------+     +-----v-------+    +-----v-------+
      |  Worker 1   |     |  Worker 2  |    |  Worker N  |
      | CPU workload|     | CPU workload|    | CPU workload|
      +-------------+     +-------------+    +-------------+
```

The parent process is responsible for command-line handling and reports
per-CPU utilization once per second. The `--cpus` value controls how many worker
processes it starts. Each worker repeatedly performs a numeric workload until
the duration expires.

With `--adjust` enabled, every worker samples total system CPU utilization and
independently changes its work-unit size toward `--target`. CPU Pulse does not
pin workers to particular cores; the operating system decides where each
process runs. Consequently, `--cpus` specifies the number of workers rather than
guaranteeing affinity to that exact number of physical cores.

Worker processes are always joined before the parent exits. If the user presses
`Ctrl-C`, the parent terminates active workers first so they are not left running
in the background.

## Development

Run the automated checks from the repository root:

```sh
pytest
ruff check .
```

The tests mock CPU measurements and worker processes, so they do not generate a
real system load.

## Scope and limitations

This tool is useful for brief operational checks and demonstrations. It is not a
benchmark, a thermal-certification suite, or a substitute for specialist stress
testing software. CPU percentages reported by `psutil` are system-wide samples;
dynamic adjustment is therefore cooperative and approximate.
