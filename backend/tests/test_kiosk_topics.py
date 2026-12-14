import unittest
from kiosk.topics import device_topic

class TopicTests(unittest.TestCase):
    def test_topic_format(self):
        self.assertEqual(device_topic("kiosk-01", "status"), "prism/device/kiosk-01/status")

    def test_rejects_topic_injection(self):
        for value in ("bad/id", "a+", "a#"):
            with self.assertRaises(ValueError):
                device_topic(value, "status")

if __name__ == "__main__":
    unittest.main()
