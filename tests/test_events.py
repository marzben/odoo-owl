"""Tests for the event bus system."""

from odoo_shift.core.events import Event, EventBus, EventType


class TestEventBus:
    def test_specific_handler(self):
        bus = EventBus()
        received = []

        bus.on(EventType.SNAPSHOT_STARTED, lambda e: received.append(e))
        bus.emit(Event(type=EventType.SNAPSHOT_STARTED, message="test"))
        bus.emit(Event(type=EventType.SNAPSHOT_COMPLETED, message="other"))

        assert len(received) == 1
        assert received[0].message == "test"

    def test_global_handler(self):
        bus = EventBus()
        received = []

        bus.on_all(lambda e: received.append(e))
        bus.emit(Event(type=EventType.SNAPSHOT_STARTED, message="a"))
        bus.emit(Event(type=EventType.SNAPSHOT_COMPLETED, message="b"))

        assert len(received) == 2

    def test_handler_exception_does_not_propagate(self):
        bus = EventBus()

        def bad_handler(e):
            raise ValueError("oops")

        bus.on(EventType.SNAPSHOT_STARTED, bad_handler)
        # Should not raise
        bus.emit(Event(type=EventType.SNAPSHOT_STARTED, message="test"))

    def test_clear(self):
        bus = EventBus()
        received = []
        bus.on_all(lambda e: received.append(e))
        bus.clear()
        bus.emit(Event(type=EventType.SNAPSHOT_STARTED, message="test"))
        assert len(received) == 0

    def test_event_data(self):
        bus = EventBus()
        received = []
        bus.on(EventType.EXECUTION_PROGRESS, lambda e: received.append(e))
        bus.emit(Event(
            type=EventType.EXECUTION_PROGRESS,
            message="50%",
            data={"progress": 0.5},
        ))
        assert received[0].data["progress"] == 0.5
