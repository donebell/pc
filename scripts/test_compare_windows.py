"""Synthetic checks for the offline experiment, not an accuracy benchmark."""
import unittest

from compare_windows import detect, powers, RATE


def run(spans, amplitude=200):
    samples = [([amplitude, amplitude, -amplitude, -amplitude][n % 4]
                if any(a <= n / RATE < b for a, b in spans) else 0)
               for n in range(36000)]
    return detect(powers(samples, 128, 32), 32, 3, True)


class ExperimentTests(unittest.TestCase):
    def test_silence_and_dc(self):
        for value in (0, 300):
            rows, pulses, events = detect(powers([value] * 8000, 128, 32), 32, 3, True)
            self.assertTrue(all(r[1] == 0 for r in rows))
            self.assertEqual((pulses, events), ([], []))

    def test_cooking(self):
        _, pulses, events = run([(1, 1.5), (2, 2.5), (3, 3.5)])
        self.assertEqual(len(pulses), 3)
        self.assertEqual([kind for kind, _ in events], ['cooking'])

    def test_reminder_at_multiple_amplitudes(self):
        for amplitude in (10, 50, 200, 400):
            _, pulses, events = run([(1, 1.1), (1.15, 1.25), (1.3, 1.4)], amplitude)
            self.assertEqual(len(pulses), 3)
            self.assertEqual([kind for kind, _ in events], ['reminder'])

    def test_isolated_pulses(self):
        self.assertEqual(run([(1, 1.1), (2, 2.1), (3, 3.1)])[2], [])

    def test_mixed_lengths(self):
        self.assertEqual(run([(1, 1.5), (1.55, 1.65), (1.7, 1.8)])[2], [])

    def test_two_pulses(self):
        self.assertEqual(run([(1, 1.1), (1.15, 1.25)])[2], [])


if __name__ == '__main__':
    unittest.main()
