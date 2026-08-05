"""CPU Pulse: a CPU load generator with optional dynamic adjustment.

The program starts one worker process per requested CPU and monitors per-CPU
utilization from the parent process. It is intended for short, controlled load
tests—not hardware validation or benchmarking.
"""

from __future__ import annotations

import argparse
import multiprocessing
import os
import time
from collections.abc import Sequence

import psutil

MAX_DURATION = 14_400  # Four hours, in seconds.
DEFAULT_INTENSITY = 10**6
MIN_INTENSITY = 10_000
ADJUSTMENT_TOLERANCE = 10


def positive_int(value: str) -> int:
    """Return *value* as a positive integer for ``argparse``."""
    parsed = int(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("must be greater than zero")
    return parsed


def percentage(value: str) -> int:
    """Return *value* as a percentage between 1 and 100."""
    parsed = int(value)
    if not 1 <= parsed <= 100:
        raise argparse.ArgumentTypeError("must be between 1 and 100")
    return parsed


def stress_cpu(
    duration: int,
    initial_intensity: int,
    adjust: bool,
    target_usage: int,
) -> None:
    """Generate CPU work for ``duration`` seconds.

    When ``adjust`` is true, the size of each work unit is adjusted when total
    system CPU utilization differs from ``target_usage`` by more than ten
    percentage points. The minimum work-unit size prevents rapid oscillation
    into extremely small, inefficient loops.
    """
    deadline = time.monotonic() + duration
    intensity = initial_intensity

    while time.monotonic() < deadline:
        sum(number * number for number in range(intensity))

        if adjust:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            cpu_load = psutil.cpu_percent(interval=min(1.0, remaining))

            if cpu_load < target_usage - ADJUSTMENT_TOLERANCE:
                intensity = int(intensity * 1.2)
            elif cpu_load > target_usage + ADJUSTMENT_TOLERANCE:
                intensity = max(MIN_INTENSITY, int(intensity * 0.7))


def monitor_cpu(duration: int) -> None:
    """Print per-CPU utilization once per second for ``duration`` seconds."""
    print("\nMonitoring CPU usage:")
    for remaining in range(duration, 0, -1):
        usage = psutil.cpu_percent(interval=1, percpu=True)
        print(f"CPU usage: {usage} (time left: {remaining}s)")
    print("\nCPU stress test completed.")


def build_parser() -> argparse.ArgumentParser:
    """Build and return the command-line argument parser."""
    available_cpus = os.cpu_count() or 1
    parser = argparse.ArgumentParser(
        description="Generate controlled CPU load with utilization monitoring."
    )
    parser.add_argument(
        "-c",
        "--cpus",
        type=positive_int,
        default=available_cpus,
        help=f"worker processes to start (default: {available_cpus})",
    )
    parser.add_argument(
        "-d",
        "--duration",
        type=positive_int,
        default=10,
        help="test duration in seconds (default: 10; maximum: 14400)",
    )
    parser.add_argument(
        "-i",
        "--intensity",
        type=positive_int,
        default=DEFAULT_INTENSITY,
        help=f"initial work-unit size per worker (default: {DEFAULT_INTENSITY})",
    )
    parser.add_argument(
        "-a",
        "--adjust",
        action="store_true",
        help="adjust work-unit size toward the target utilization",
    )
    parser.add_argument(
        "-t",
        "--target",
        type=percentage,
        default=75,
        help="target system CPU utilization percentage (default: 75)",
    )
    return parser


def run(args: argparse.Namespace) -> int:
    """Run the configured stress test and return a process exit code."""
    available_cpus = os.cpu_count() or 1
    if args.cpus > available_cpus:
        raise ValueError(
            f"requested {args.cpus} workers, but only {available_cpus} CPUs are available"
        )

    duration = min(args.duration, MAX_DURATION)
    if args.duration > MAX_DURATION:
        print(f"Warning: duration exceeds four hours; capping it at {MAX_DURATION} seconds.")

    print(f"\nStress testing {args.cpus} CPU(s) for {duration} seconds")
    print(f"  Initial intensity: {args.intensity}")
    print(f"  Dynamic adjustment: {'enabled' if args.adjust else 'disabled'}")
    if args.adjust:
        print(f"  Target CPU usage: {args.target}%")

    processes: list[multiprocessing.Process] = []
    interrupted = False
    try:
        for _ in range(args.cpus):
            process = multiprocessing.Process(
                target=stress_cpu,
                args=(duration, args.intensity, args.adjust, args.target),
            )
            process.start()
            processes.append(process)
        monitor_cpu(duration)
    except KeyboardInterrupt:
        interrupted = True
        print("\nStress test interrupted; stopping workers.")
        for process in processes:
            if process.is_alive():
                process.terminate()
    finally:
        for process in processes:
            process.join()

    if interrupted:
        return 130

    failed_workers = [process.pid for process in processes if process.exitcode != 0]
    if failed_workers:
        print(f"Error: worker process(es) failed: {failed_workers}")
        return 1
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Parse command-line arguments and run the stress test."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return run(args)
    except ValueError as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
