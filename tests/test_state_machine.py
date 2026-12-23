"""Table-driven tests for the pure alert state machine."""

import pytest

from alerts.state_machine import Decision, SiteState, decide


@pytest.mark.parametrize(
    ("before", "ok", "expected"),
    [
        # Healthy check while up: stays up, count stays 0, silent.
        (SiteState("up", 0), True, Decision(SiteState("up", 0), None)),
        # First failure while up: stays up, count becomes 1, silent.
        (SiteState("up", 0), False, Decision(SiteState("up", 1), None)),
        # Fail then pass: resets count to 0, never alerts (kills single-drop noise).
        (SiteState("up", 1), True, Decision(SiteState("up", 0), None)),
        # Second consecutive failure while up: flips down, sends one "down" alert.
        (SiteState("up", 1), False, Decision(SiteState("down", 2), "down")),
        # Third failure while down: stays down, increments count, silent.
        (SiteState("down", 2), False, Decision(SiteState("down", 3), None)),
        # Hundredth failure while down: stays down, increments count, silent.
        (SiteState("down", 99), False, Decision(SiteState("down", 100), None)),
        # First success while down: flips up, resets count to 0, sends one "up" alert.
        (SiteState("down", 3), True, Decision(SiteState("up", 0), "up")),
    ],
)
def test_decide_transitions(before: SiteState, ok: bool, expected: Decision) -> None:
    assert decide(before, ok=ok) == expected
