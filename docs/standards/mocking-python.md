# Mocking in Python: aura rules

aura's additions to the `test-quality` skill's `mocking-python.md` reference, installed as `AGENTS.md` describes. Apply both; where they differ, this file wins.

- mypy checks test bodies and every call they make into production code (ADR-0007), so the reference's **Typing fakes** rules apply to every test.
- Ports are plain base classes (ADR-0012), so a fake of a port subclasses it.
- CircuitPython modules exist only as stubs, so a cast helper for a CircuitPython fake names the type as a string:

  ```python
  def fake_pulse_in(pulses: list[int] | None = None, maxlen: int = 256) -> "pulseio.PulseIn":
      return cast("pulseio.PulseIn", FakePulseIn(pulses, maxlen))
  ```
