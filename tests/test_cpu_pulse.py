"""Tests for the CPU Pulse command-line program."""

from __future__ import annotations

import argparse
from unittest.mock import Mock, call, patch

import pytest

import cpu_pulse as cpu_stress


@pytest.mark.parametrize("value", ["0", "-1"])
def test_positive_int_rejects_non_positive_values(value: str) -> None:
    with pytest.raises(argparse.ArgumentTypeError):
        cpu_stress.positive_int(value)


@pytest.mark.parametrize("value", ["0", "101", "-20"])
def test_percentage_rejects_out_of_range_values(value: str) -> None:
    with pytest.raises(argparse.ArgumentTypeError):
        cpu_stress.percentage(value)


def test_parser_accepts_valid_options() -> None:
    args = cpu_stress.build_parser().parse_args(
        ["--cpus", "2", "--duration", "5", "--intensity", "20000", "--adjust", "--target", "80"]
    )

    assert vars(args) == {
        "cpus": 2,
        "duration": 5,
        "intensity": 20_000,
        "adjust": True,
        "target": 80,
    }


def test_monitor_cpu_reports_each_sample(capsys: pytest.CaptureFixture[str]) -> None:
    with patch.object(
        cpu_stress.psutil, "cpu_percent", side_effect=[[10.0], [20.0]]
    ) as cpu_percent:
        cpu_stress.monitor_cpu(2)

    assert cpu_percent.call_args_list == [
        call(interval=1, percpu=True),
        call(interval=1, percpu=True),
    ]
    output = capsys.readouterr().out
    assert "CPU usage: [10.0] (time left: 2s)" in output
    assert "CPU usage: [20.0] (time left: 1s)" in output


def test_stress_cpu_adjusts_and_stops_at_deadline() -> None:
    monotonic_values = iter([0.0, 0.0, 0.5, 0.5, 1.0])
    with (
        patch.object(cpu_stress.time, "monotonic", side_effect=monotonic_values),
        patch.object(cpu_stress.psutil, "cpu_percent", return_value=10) as cpu_percent,
    ):
        cpu_stress.stress_cpu(1, 1, True, 75)

    cpu_percent.assert_called_once_with(interval=0.5)


def test_run_caps_duration_and_starts_processes(
    capsys: pytest.CaptureFixture[str],
) -> None:
    processes = [Mock(pid=101, exitcode=0), Mock(pid=102, exitcode=0)]
    args = argparse.Namespace(
        cpus=2,
        duration=cpu_stress.MAX_DURATION + 1,
        intensity=25_000,
        adjust=False,
        target=75,
    )

    with (
        patch.object(cpu_stress.os, "cpu_count", return_value=4),
        patch.object(cpu_stress.multiprocessing, "Process", side_effect=processes) as process_class,
        patch.object(cpu_stress, "monitor_cpu") as monitor,
    ):
        result = cpu_stress.run(args)

    assert result == 0
    assert process_class.call_count == 2
    process_class.assert_any_call(
        target=cpu_stress.stress_cpu,
        args=(cpu_stress.MAX_DURATION, 25_000, False, 75),
    )
    monitor.assert_called_once_with(cpu_stress.MAX_DURATION)
    for process in processes:
        process.start.assert_called_once_with()
        process.join.assert_called_once_with()
    assert "capping it" in capsys.readouterr().out


def test_run_rejects_more_workers_than_available_cpus() -> None:
    args = argparse.Namespace(cpus=3, duration=1, intensity=1, adjust=False, target=75)

    with (
        patch.object(cpu_stress.os, "cpu_count", return_value=2),
        pytest.raises(ValueError, match="only 2 CPUs"),
    ):
        cpu_stress.run(args)


def test_run_terminates_workers_after_keyboard_interrupt() -> None:
    process = Mock(pid=101, exitcode=-15)
    process.is_alive.return_value = True
    args = argparse.Namespace(cpus=1, duration=1, intensity=1, adjust=False, target=75)

    with (
        patch.object(cpu_stress.os, "cpu_count", return_value=1),
        patch.object(cpu_stress.multiprocessing, "Process", return_value=process),
        patch.object(cpu_stress, "monitor_cpu", side_effect=KeyboardInterrupt),
    ):
        result = cpu_stress.run(args)

    assert result == 130
    process.terminate.assert_called_once_with()
    process.join.assert_called_once_with()


def test_run_reports_failed_worker() -> None:
    process = Mock(pid=101, exitcode=2)
    args = argparse.Namespace(cpus=1, duration=1, intensity=1, adjust=False, target=75)

    with (
        patch.object(cpu_stress.os, "cpu_count", return_value=1),
        patch.object(cpu_stress.multiprocessing, "Process", return_value=process),
        patch.object(cpu_stress, "monitor_cpu"),
    ):
        assert cpu_stress.run(args) == 1
