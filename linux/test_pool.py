import tempfile
import time
import unittest
from pathlib import Path

from pool import Miner, GLib, arguments

ZERO = 'nu2eF74vPT2U7r2zB193g9SCsZJ7xFToFUtqso9rgsfhyLz6h'
URL = 'stratum+ssl://pool.example:4444'


class PoolTest(unittest.TestCase):
    def test_args(self):
        for mode in ('CPU', 'GPU', 'CPU + GPU'):
            args = arguments('/mock', URL, ZERO, 'worker', mode, 2, '0,1')
            self.assertEqual('--no-gpu' in args, mode == 'CPU')
            self.assertEqual('--cpu' in args, mode != 'GPU')
            self.assertEqual('--devices' in args, mode != 'CPU')
        local = "stratum+tcp://127.0.0.1:19876"
        self.assertIn(local, arguments("/mock", local, ZERO, "w", "CPU", 1, ""))
        for url, wallet, worker, gpu in [
            ('stratum+tcp://pool.example:4444', ZERO, 'w', '0'),
            ('stratum+tcp://127.0.0.1:65536', ZERO, 'w', '0'),
            ('http://bad', ZERO, 'w', '0'), (URL, ZERO[:-1]+'x', 'w', '0'),
            (URL, ZERO, 'bad worker', '0'), (URL, ZERO, 'w', '0;exit')]:
            with self.assertRaises(ValueError):
                arguments('/mock', url, wallet, worker, 'GPU', 1, gpu)

    def wait_for(self, check):
        end = time.monotonic() + 4
        while not check():
            GLib.MainContext.default().iteration(False)
            time.sleep(.005)
            self.assertLess(time.monotonic(), end)

    def test_controls(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / 'fake'
            fake.write_text('#!/bin/sh\necho "$@"\n[ "$1" = devices ] && exit 0\nexec sleep 10\n')
            fake.chmod(0o700)
            w = Miner()
            w.show_all()
            w.binary.set_filename(str(fake))
            self.wait_for(lambda: w.binary.get_filename())
            w.scan.clicked()
            self.wait_for(lambda: w.proc is None)
            self.assertIn('devices', w.view.get_buffer().props.text)
            w.wallet.set_text(ZERO)
            w.pool.set_text(URL)
            w.start.clicked()
            self.wait_for(lambda: '--no-gpu' in w.view.get_buffer().props.text)
            w.stop.clicked()
            self.wait_for(lambda: w.proc is None)
            w.start.clicked()
            self.assertTrue(w.close_requested())
            self.wait_for(lambda: w.proc is None)


if __name__ == '__main__':
    unittest.main()
