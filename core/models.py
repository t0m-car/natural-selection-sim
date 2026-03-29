from dataclasses import dataclass, field
from enum import Enum, auto


@dataclass(frozen=True, slots=True)
class Position:
    x: int
    y: int

    def distance_to(self, other: "Position") -> int:
        """Manhattan distance (suitable for grid movement)."""
        return abs(self.x - other.x) + abs(self.y - other.y)


class AgentState(Enum):
    FORAGING = auto()
    RETURNING = auto()
    WAITING_AT_COW = auto()
    CATCHING_CHICKEN = auto()
    HOME = auto()
    DEAD = auto()


@dataclass
class Agent:
    id: int
    position: Position
    home: Position
    speed: int
    vision_radius: int
    house_id: int = 0
    carrots_collected: int = 0
    greed: int = 5  # 1 (generous) to 9 (selfish) — how much agent claims from cow
    state: AgentState = AgentState.FORAGING
    waiting_since: int | None = None
    catching_since: int | None = None  # tick when started catching a chicken
    has_hunted: bool = False


@dataclass(frozen=True, slots=True)
class Carrot:
    id: int
    position: Position


@dataclass
class Cow:
    id: int
    position: Position
    speed: int


@dataclass
class Chicken:
    id: int
    position: Position
    speed: int
    caught_by: int | None = None  # agent id who started catching, None if free
    caught_at: int | None = None  # tick when catch started


@dataclass
class House:
    id: int
    position: Position
    capacity: int
    resident_ids: list[int] = field(default_factory=list)
