#!/usr/bin/env python3
"""Deterministic tests for the interface-counter traffic monitor."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.traffic_monitor import (
    default_interface,
    format_bytes,
    format_rate,
    initial_interface,
    list_interfaces,
    rates,
    read_counters,
    sparkline,
)


class TrafficMonitorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "net"
        self.root.mkdir()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def create_interface(self, name: str, **values: int) -> None:
        stats = self.root / name / "statistics"
        stats.mkdir(parents=True)
        defaults = {
            "rx_bytes": 1000, "tx_bytes": 2000,
            "rx_packets": 10, "tx_packets": 20,
            "rx_errors": 0, "tx_errors": 0,
            "rx_dropped": 0, "tx_dropped": 0,
        }
        defaults.update(values)
        for key, value in defaults.items():
            (stats / key).write_text(f"{value}\n", encoding="ascii")

    def test_reads_counters_and_lists_interfaces(self) -> None:
        self.create_interface("eth-test", rx_bytes=12345)
        self.assertEqual(list_interfaces(self.root), ["eth-test"])
        self.assertEqual(read_counters("eth-test", self.root)["rx_bytes"], 12345)

    def test_rejects_path_traversal_as_interface_name(self) -> None:
        with self.assertRaises(ValueError):
            read_counters("../etc", self.root)

    def test_missing_interface_reports_readable_error(self) -> None:
        with self.assertRaisesRegex(OSError, "Contadores indisponíveis"):
            read_counters("missing", self.root)

    def test_rates_use_elapsed_time_and_clamp_counter_resets(self) -> None:
        before = {"rx_bytes": 100, "tx_bytes": 200, "rx_packets": 10, "tx_packets": 20}
        after = {"rx_bytes": 500, "tx_bytes": 100, "rx_packets": 14, "tx_packets": 18}
        self.assertEqual(rates(before, after, 2), {
            "rx_bytes": 200, "tx_bytes": 0, "rx_packets": 2, "tx_packets": 0,
        })
        self.assertEqual(rates(before, after, 0)["rx_bytes"], 0)

    def test_selects_lowest_metric_active_ipv4_default_route(self) -> None:
        routes = self.root / "route"
        routes.write_text(
            "Iface Destination Gateway Flags RefCnt Use Metric Mask\n"
            "eth0 00000000 0102A8C0 0001 0 0 100 00000000\n"
            "eth1 00000000 0102A8C0 0003 0 0 20 00000000\n"
            "down0 00000000 0102A8C0 0000 0 0 1 00000000\n",
            encoding="ascii",
        )
        self.assertEqual(default_interface(routes), "eth1")
        self.assertEqual(initial_interface(["eth0", "eth1"], routes), "eth1")

    def test_falls_back_to_ipv6_default_route(self) -> None:
        routes = self.root / "route"
        routes.write_text("Iface Destination Gateway Flags RefCnt Use Metric Mask\n", encoding="ascii")
        ipv6 = self.root / "ipv6_route"
        ipv6.write_text(
            f"{'0' * 32} 00 {'0' * 32} 00 {'0' * 32} 0000000a 00 00000000 00000001 wlan-test\n",
            encoding="ascii",
        )
        self.assertEqual(default_interface(routes, ipv6), "wlan-test")

    def test_formats_rates_totals_and_empty_sparkline(self) -> None:
        self.assertEqual(format_rate(1024), "1.0 KiB/s")
        self.assertEqual(format_bytes(1536), "1.5 KiB")
        self.assertEqual(len(sparkline([0, 1], 5)), 5)
        self.assertEqual(sparkline([], 4), "····")


if __name__ == "__main__":
    unittest.main()
