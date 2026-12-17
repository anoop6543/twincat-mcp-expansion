import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ads_client import AdsClient, AdsError, parse_ams_net_id  # noqa: E402
from ads_sim import AdsSimulator  # noqa: E402
from runtime_collect import collect_snapshot, probe_target  # noqa: E402


class AdsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sim = AdsSimulator(port=0)
        cls.port = cls.sim.start()

    @classmethod
    def tearDownClass(cls):
        cls.sim.stop()

    def client(self):
        return AdsClient("127.0.0.1", "127.0.0.1.1.1", port=self.port, timeout=3)

    def test_parse_ams_net_id(self):
        self.assertEqual(parse_ams_net_id("192.168.1.10.1.1"), bytes([192, 168, 1, 10, 1, 1]))
        with self.assertRaises(AdsError):
            parse_ams_net_id("not-an-id")

    def test_read_state_run(self):
        with self.client() as c:
            state = c.read_state()
        self.assertEqual(state["ads_state_name"], "RUN")

    def test_read_device_info(self):
        with self.client() as c:
            info = c.read_device_info()
        self.assertIn("TwinCAT", info["device_name"])
        self.assertEqual(info["major_version"], 3)

    def test_read_symbol_bytes(self):
        with self.client() as c:
            data = c.read(0x4020, 0, 4)  # simulator memory
        self.assertEqual(len(data), 4)

    def test_no_write_method(self):
        self.assertFalse(hasattr(AdsClient, "write"))
        self.assertFalse(hasattr(AdsClient, "write_control"))

    def test_probe_and_collect(self):
        probe = probe_target("127.0.0.1", self.port, timeout=3)
        self.assertTrue(probe["reachable"])
        snap = collect_snapshot("127.0.0.1", "127.0.0.1.1.1", port=self.port)
        self.assertEqual(snap["ads_state"], "RUN")
        self.assertIn("tasks", snap)

    def test_probe_unreachable(self):
        probe = probe_target("127.0.0.1", 1, timeout=1)
        self.assertFalse(probe["reachable"])


if __name__ == "__main__":
    unittest.main()
