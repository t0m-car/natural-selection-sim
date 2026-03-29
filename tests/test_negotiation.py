"""Tests for cow-sharing negotiation logic in World.try_hunt."""

import pytest

from config import SimulationConfig
from core.events import EventBus
from core.models import Agent, AgentState, Cow, Position
from core.world import World


def _make_pair(
    world: World,
    greed1: int,
    greed2: int,
    pos: Position = Position(50, 50),
) -> tuple[Agent, Agent]:
    """Place a cow and two WAITING_AT_COW agents at *pos*, ready for try_hunt."""
    cow = Cow(id=0, position=pos, speed=1)
    world.cow_positions[pos] = cow

    a1 = Agent(
        id=1,
        position=pos,
        home=Position(0, 0),
        speed=2,
        vision_radius=20,
        greed=greed1,
        state=AgentState.WAITING_AT_COW,
    )
    a2 = Agent(
        id=2,
        position=pos,
        home=Position(0, 0),
        speed=2,
        vision_radius=20,
        greed=greed2,
        state=AgentState.WAITING_AT_COW,
    )
    return a1, a2


@pytest.fixture
def world() -> World:
    config = SimulationConfig(cow_food_value=10)
    return World(config, EventBus())


class TestCowNegotiation:
    """Greed negotiation rules (cow_food_value = 10):

    sum <= total  -> each gets claim + share of leftover
    sum >  total  -> conflict: each gets claim - overlap - 1 (min 0)
    """

    def test_equal_split(self, world: World):
        """5 + 5 == 10 -> exact match, each gets their claim."""
        a1, a2 = _make_pair(world, greed1=5, greed2=5)
        world.try_hunt([a1, a2], tick=1)
        assert a1.carrots_collected == 5
        assert a2.carrots_collected == 5

    def test_unequal_no_conflict(self, world: World):
        """7 + 3 == 10 -> exact match, each gets their claim."""
        a1, a2 = _make_pair(world, greed1=7, greed2=3)
        world.try_hunt([a1, a2], tick=1)
        assert a1.carrots_collected == 7
        assert a2.carrots_collected == 3

    def test_leftover_split(self, world: World):
        """2 + 2 = 4, leftover = 6 -> each gets claim + 3 = 5."""
        a1, a2 = _make_pair(world, greed1=2, greed2=2)
        world.try_hunt([a1, a2], tick=1)
        assert a1.carrots_collected == 5
        assert a2.carrots_collected == 5

    def test_odd_leftover(self, world: World):
        """2 + 3 = 5, leftover = 5 -> a1 gets 2+2=4, a2 gets 3+3=6."""
        a1, a2 = _make_pair(world, greed1=2, greed2=3)
        world.try_hunt([a1, a2], tick=1)
        # leftover // 2 == 2 -> a1 gets 2+2=4
        # leftover - leftover // 2 == 3 -> a2 gets 3+3=6
        assert a1.carrots_collected == 4
        assert a2.carrots_collected == 6

    def test_conflict(self, world: World):
        """7 + 6 = 13, overlap = 3 -> a1 gets 7-3-1=3, a2 gets 6-3-1=2."""
        a1, a2 = _make_pair(world, greed1=7, greed2=6)
        world.try_hunt([a1, a2], tick=1)
        assert a1.carrots_collected == 3
        assert a2.carrots_collected == 2

    def test_heavy_conflict(self, world: World):
        """8 + 8 = 16, overlap = 6 -> each gets 8-6-1=1."""
        a1, a2 = _make_pair(world, greed1=8, greed2=8)
        world.try_hunt([a1, a2], tick=1)
        assert a1.carrots_collected == 1
        assert a2.carrots_collected == 1

    def test_extreme_conflict(self, world: World):
        """9 + 9 = 18, overlap = 8 -> each gets max(0, 9-8-1) = 0."""
        a1, a2 = _make_pair(world, greed1=9, greed2=9)
        world.try_hunt([a1, a2], tick=1)
        assert a1.carrots_collected == 0
        assert a2.carrots_collected == 0
