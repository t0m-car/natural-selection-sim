"""Unit tests for core model primitives."""

from core.models import Agent, AgentState, Position


class TestPosition:
    def test_position_distance(self):
        """Manhattan distance: |3-0| + |4-0| == 7."""
        assert Position(0, 0).distance_to(Position(3, 4)) == 7


class TestAgentDefaults:
    def test_agent_defaults(self):
        """A freshly created agent starts with sensible defaults."""
        agent = Agent(
            id=0,
            position=Position(0, 0),
            home=Position(0, 0),
            speed=2,
            vision_radius=20,
        )
        assert agent.carrots_collected == 0
        assert agent.greed == 5
        assert agent.state == AgentState.FORAGING
