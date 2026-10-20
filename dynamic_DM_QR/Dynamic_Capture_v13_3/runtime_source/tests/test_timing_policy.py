"""Exercise the Tcl gate with stub timing values, without running Vivado."""
import unittest
from pathlib import Path
import tkinter

SCRIPT = Path(__file__).resolve().parents[1] / 'hardware/scripts/check_timing.tcl'


def evaluate(setup, hold):
    interpreter = tkinter.Tcl()
    interpreter.eval('proc get_timing_paths {args} {return [lindex $args 1]}')
    interpreter.eval(f'proc get_property {{property path}} {{if {{$path eq "max"}} {{return {setup}}}; return {hold}}}')
    interpreter.eval(SCRIPT.read_text(encoding='utf-8'))


class TimingPolicy(unittest.TestCase):
    def test_previous_log_positive_margin(self):
        evaluate(0.125, 0.055)

    def test_setup_violation_stops(self):
        with self.assertRaises(tkinter.TclError):
            evaluate(-0.01, 0.1)

    def test_hold_violation_stops(self):
        with self.assertRaises(tkinter.TclError):
            evaluate(0.5, -0.01)


if __name__ == '__main__':
    unittest.main(verbosity=2)
