from collections import defaultdict
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any, Callable


class EventType(Enum):
    TICK = auto()
    AGENT_MOVED = auto()
    AGENT_COLLECTED = auto()
    AGENT_RETURNING = auto()
    AGENT_HOME = auto()
    AGENT_DIED = auto()
    AGENT_SURVIVED = auto()
    AGENT_BORN = auto()
    CARROT_SPAWNED = auto()
    COW_SPAWNED = auto()
    COW_KILLED = auto()
    COW_MOVED = auto()
    CHICKEN_SPAWNED = auto()
    CHICKEN_CAUGHT = auto()
    CHICKEN_MOVED = auto()
    HOUSE_CREATED = auto()
    ROUND_START = auto()
    ROUND_END = auto()


@dataclass
class Event:
    event_type: EventType
    tick: int
    data: dict[str, Any] = field(default_factory=dict)


class EventBus:
    def __init__(self) -> None:
        self._subscribers: dict[EventType, list[Callable[[Event], None]]] = defaultdict(list)

    def subscribe(self, event_type: EventType, callback: Callable[[Event], None]) -> None:
        self._subscribers[event_type].append(callback)

    def emit(self, event: Event) -> None:
        for callback in self._subscribers[event.event_type]:
            callback(event)

    def clear(self) -> None:
        self._subscribers.clear()
