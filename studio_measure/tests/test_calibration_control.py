"""Regression for actual REW Play/Stop asynchronous startup race; no audio access."""
import unittest
from unittest.mock import patch

from calibration_tone import stop_and_confirm, wait_for_playing


class FakeClock:
    def __init__(self): self.value = 0.
    def monotonic(self): return self.value
    def sleep(self, seconds): self.value += seconds


class FakeGenerator:
    def __init__(self, states): self.states=iter(states); self.last=False; self.stops=0
    def _get(self, path):
        self.last=next(self.states,self.last)
        return {'playing':self.last}
    def _post(self, path, payload):
        if payload=={'command':'Stop'}: self.stops+=1


class CalibrationControlTests(unittest.TestCase):
    def test_waits_for_delayed_play_instead_of_aborting_on_initial_false(self):
        c=FakeGenerator([False,False,False,True]);clock=FakeClock()
        with patch('calibration_tone.time',clock): wait_for_playing(c)
        self.assertTrue(c.last)
        self.assertGreaterEqual(clock.value,.3)

    def test_stop_does_not_accept_idle_before_a_pending_play_starts(self):
        c=FakeGenerator([False,False,True,True,False]);clock=FakeClock()
        with patch('calibration_tone.time',clock): stop_and_confirm(c,pending_start=True)
        self.assertFalse(c.last)
        self.assertGreaterEqual(clock.value,3)
        self.assertGreater(c.stops,5)


if __name__=='__main__': unittest.main()
