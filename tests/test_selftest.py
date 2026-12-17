# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from b2s_dmd_placer import selftest


class TestSelfTest(unittest.TestCase):
    def test_worker_pool(self):
        """The 'Apply changes' path: a backglass processed in a worker process."""
        self.assertEqual(selftest.run(), 0)


if __name__ == "__main__":
    unittest.main()
