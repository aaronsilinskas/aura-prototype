"""Behaviour-driven tests for RadioTransceiver (hardware/shared/radio_transceiver.py).

Each test runs a real RadioTransceiver over the shared ``ScriptedRadioTransport`` fake, so
these tests run without radio hardware.
"""

from hardware.shared.radio_transceiver import RadioTransceiver
from hardware.shared.tests.recording_parts import ScriptedRadioTransport


def test_received_and_last_sender_are_none_when_the_transport_has_nothing_waiting():
    transceiver = RadioTransceiver(ScriptedRadioTransport())

    transceiver.update(0.0)

    assert transceiver.received is None
    assert transceiver.last_sender is None


def test_received_and_last_sender_are_set_together_on_a_receiving_tick():
    transceiver = RadioTransceiver(ScriptedRadioTransport([(42, b"\xab\xcd")]))

    transceiver.update(0.0)

    assert transceiver.received == b"\xab\xcd"
    assert transceiver.last_sender == 42


def test_received_and_last_sender_reset_to_none_on_the_tick_after_a_receive():
    transceiver = RadioTransceiver(ScriptedRadioTransport([(3, b"\xab")]))

    transceiver.update(0.0)
    transceiver.update(0.0)

    assert transceiver.received is None
    assert transceiver.last_sender is None


def test_received_payload_passes_through_untouched():
    payload = b"\xab\xcd\xef"
    transceiver = RadioTransceiver(ScriptedRadioTransport([(3, payload)]))

    transceiver.update(0.0)

    assert transceiver.received == payload


def test_last_sender_holds_the_from_byte_at_its_upper_boundary():
    transceiver = RadioTransceiver(ScriptedRadioTransport([(254, b"\x01")]))

    transceiver.update(0.0)

    assert transceiver.last_sender == 254


def test_last_sender_holds_the_from_byte_at_its_lower_boundary():
    transceiver = RadioTransceiver(ScriptedRadioTransport([(0, b"\x01")]))

    transceiver.update(0.0)

    assert transceiver.last_sender == 0


def test_update_polls_the_transport_receive_exactly_once_per_tick():
    transport = ScriptedRadioTransport()
    transceiver = RadioTransceiver(transport)

    transceiver.update(0.0)
    transceiver.update(0.0)

    assert transport.receive_calls == 2


def test_send_routes_the_payload_to_the_transport():
    transport = ScriptedRadioTransport()
    transceiver = RadioTransceiver(transport)

    transceiver.send(b"\xab\xcd")

    assert transport.sent == [b"\xab\xcd"]


def test_received_is_the_raw_payload_not_a_network_event():
    payload = b"\xab"
    transceiver = RadioTransceiver(ScriptedRadioTransport([(3, payload)]))

    transceiver.update(0.0)

    # The raw decoded payload is handed back verbatim, with no game
    # vocabulary wrapped around it: it equals the transport's bytes exactly,
    # not a NetworkEvents.RadioReceived (or any object carrying a .payload).
    assert transceiver.received == payload
    assert not hasattr(transceiver.received, "payload")
