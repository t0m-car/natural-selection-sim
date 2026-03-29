"""Tests for end-of-round evaluation and reproduction logic."""

import pytest

from config import SimulationConfig
from core.events import EventBus
from core.models import Agent, AgentState, Position
from core.world import World
from engine.reproduction import evaluate_round


def _make_config(**overrides) -> SimulationConfig:
    defaults = dict(survival_cost=5, reproduction_cost=5, house_capacity=100)
    defaults.update(overrides)
    return SimulationConfig(**defaults)


def _make_world(config: SimulationConfig, event_bus: EventBus) -> World:
    world = World(config, event_bus)
    world.create_house(Position(0, 0))
    return world


def _make_agent(
    *,
    carrots: int = 0,
    state: AgentState = AgentState.HOME,
    greed: int = 5,
    agent_id: int = 1,
    house_id: int = 0,
) -> Agent:
    return Agent(
        id=agent_id,
        position=Position(0, 0),
        home=Position(0, 0),
        speed=2,
        vision_radius=20,
        house_id=house_id,
        carrots_collected=carrots,
        greed=greed,
        state=state,
    )


class TestSurvival:
    def test_agent_starves(self):
        """An agent with food < survival_cost (3 < 5) dies."""
        config = _make_config()
        bus = EventBus()
        world = _make_world(config, bus)
        agent = _make_agent(carrots=3)

        survivors, _ = evaluate_round([agent], bus, config, next_agent_id=100, world=world)
        assert agent.state == AgentState.DEAD
        assert all(a.id != agent.id for a in survivors)

    def test_agent_survives(self):
        """An agent with food == survival_cost (5) survives."""
        config = _make_config()
        bus = EventBus()
        world = _make_world(config, bus)
        agent = _make_agent(carrots=5)

        survivors, _ = evaluate_round([agent], bus, config, next_agent_id=100, world=world)
        assert agent.state == AgentState.FORAGING  # reset after surviving
        assert agent in survivors

    def test_not_home_dies(self):
        """An agent still FORAGING (not HOME) at round end dies."""
        config = _make_config()
        bus = EventBus()
        world = _make_world(config, bus)
        agent = _make_agent(carrots=20, state=AgentState.FORAGING)

        survivors, _ = evaluate_round([agent], bus, config, next_agent_id=100, world=world)
        assert agent.state == AgentState.DEAD
        assert all(a.id != agent.id for a in survivors)


class TestReproduction:
    def test_offspring_count(self):
        """food=15, reproduction_cost=5 -> 3 offspring (plus the surviving parent)."""
        config = _make_config()
        bus = EventBus()
        world = _make_world(config, bus)
        agent = _make_agent(carrots=15)

        survivors, _ = evaluate_round([agent], bus, config, next_agent_id=100, world=world)
        # Parent + 3 children
        assert len(survivors) == 4

    def test_greed_mutation(self):
        """Over 100 runs, every child's greed is within parent +/- 1 and clamped to [1, 9]."""
        for _ in range(100):
            config = _make_config()
            bus = EventBus()
            world = _make_world(config, bus)
            parent = _make_agent(carrots=10, greed=5)

            survivors, _ = evaluate_round([parent], bus, config, next_agent_id=100, world=world)
            children = [a for a in survivors if a.id != parent.id]

            for child in children:
                assert 1 <= child.greed <= 9, f"greed {child.greed} out of [1,9]"
                assert abs(child.greed - 5) <= 1, (
                    f"child greed {child.greed} too far from parent greed 5"
                )
