"""Simulation engine: tick-by-tick loop for one round."""

from __future__ import annotations

from config import SimulationConfig
from core.events import Event, EventBus, EventType
from core.models import Agent, AgentState
from core.world import World
from engine.behaviors import BasicBehavior, move_toward


class SimulationEngine:
    """Runs a single round of the simulation tick by tick."""

    def __init__(self, config: SimulationConfig, event_bus: EventBus) -> None:
        self.config = config
        self.event_bus = event_bus
        self.world = World(config, event_bus)
        self.behavior = BasicBehavior()
        self.agents: list[Agent] = []

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def setup_round(self, agents: list[Agent]) -> None:
        """Prepare a new round: store agents, reset the world, emit ROUND_START."""
        self.agents = agents
        for agent in self.agents:
            agent.has_hunted = False
            agent.catching_since = None
        self.world.setup()
        self.event_bus.emit(
            Event(
                event_type=EventType.ROUND_START,
                tick=0,
                data={"num_agents": len(agents)},
            )
        )

    def tick(self, current_tick: int) -> None:
        """Advance the simulation by one tick."""
        # 1. Emit TICK event.
        self.event_bus.emit(
            Event(event_type=EventType.TICK, tick=current_tick)
        )

        # 2. Move cows and chickens before agent decisions.
        self.world.move_cows(current_tick)
        self.world.move_chickens(current_tick)

        # 3. Process each alive agent (not DEAD, not HOME).
        for agent in self.agents:
            if agent.state in (AgentState.DEAD, AgentState.HOME):
                continue

            # 3a. Foraging: try to pick up a carrot on current position BEFORE deciding.
            if agent.state == AgentState.FORAGING:
                self.world.try_collect(agent, current_tick)

            # 3b. Decide where the agent wants to go.
            target = self.behavior.decide(
                agent, self.world, current_tick, self.config, self.agents
            )

            # 3c. Engine detects return-home intent and sets the state.
            if target == agent.home and agent.state in (
                AgentState.FORAGING,
                AgentState.CATCHING_CHICKEN,
                AgentState.WAITING_AT_COW,
            ):
                # Abandon any in-progress activity to head home.
                agent.state = AgentState.RETURNING
                agent.waiting_since = None
                agent.catching_since = None
                self.event_bus.emit(
                    Event(
                        event_type=EventType.AGENT_RETURNING,
                        tick=current_tick,
                        data={"agent_id": agent.id},
                    )
                )

            # 3d. Move toward the target.
            old_position = agent.position
            agent.position = move_toward(
                agent.position, target, agent.speed, self.config
            )

            # 3e. If foraging and arrived on a cow position -> wait at cow.
            if (
                agent.state == AgentState.FORAGING
                and agent.position in self.world.cow_positions
            ):
                agent.state = AgentState.WAITING_AT_COW
                agent.waiting_since = current_tick

            # 3e-bis. If foraging and on a free chicken -> start catching.
            if (
                agent.state == AgentState.FORAGING
                and agent.position in self.world.chicken_positions
            ):
                if self.world.start_catching(agent, current_tick):
                    agent.state = AgentState.CATCHING_CHICKEN
                    agent.catching_since = current_tick

            # 3f. Emit AGENT_MOVED if the agent actually moved.
            if agent.position != old_position:
                self.event_bus.emit(
                    Event(
                        event_type=EventType.AGENT_MOVED,
                        tick=current_tick,
                        data={
                            "agent_id": agent.id,
                            "old_position": old_position,
                            "new_position": agent.position,
                        },
                    )
                )

            # 3g. Returning: check if the agent arrived home.
            if (
                agent.state == AgentState.RETURNING
                and agent.position == agent.home
            ):
                agent.state = AgentState.HOME
                self.event_bus.emit(
                    Event(
                        event_type=EventType.AGENT_HOME,
                        tick=current_tick,
                        data={
                            "agent_id": agent.id,
                            "carrots": agent.carrots_collected,
                        },
                    )
                )

        # 4. Try cooperative cow hunts; reset successful hunters to FORAGING.
        hunt_pairs = self.world.try_hunt(self.agents, current_tick)
        for agent1, agent2 in hunt_pairs:
            agent1.state = AgentState.FORAGING
            agent1.waiting_since = None
            agent1.has_hunted = True
            agent2.state = AgentState.FORAGING
            agent2.waiting_since = None
            agent2.has_hunted = True

        # 4-bis. Resolve chicken catches after catch_ticks have elapsed.
        resolved = self.world.try_resolve_catches(self.agents, current_tick)
        for catcher, _partner in resolved:
            catcher.state = AgentState.FORAGING
            catcher.catching_since = None
            if _partner is not None:
                _partner.state = AgentState.FORAGING
                _partner.catching_since = None

        # 5. Respawn carrots on schedule.
        self.world.try_respawn(current_tick)

        # 6. Respawn cows on schedule.
        self.world.try_respawn_cows(current_tick)

        # 7. Respawn chickens on schedule.
        self.world.try_respawn_chickens(current_tick)

    def run_round(self, agents: list[Agent]) -> list[Agent]:
        """Execute a full round: setup, all ticks, emit ROUND_END, return agents."""
        self.setup_round(agents)

        for t in range(self.config.total_ticks):
            self.tick(t)

        self.event_bus.emit(
            Event(
                event_type=EventType.ROUND_END,
                tick=self.config.total_ticks - 1,
                data={"num_agents": len(self.agents)},
            )
        )

        return self.agents
