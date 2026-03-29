"""End-of-round evaluation: survival check and reproduction."""

from __future__ import annotations

import random

from config import SimulationConfig
from core.events import Event, EventBus, EventType
from core.models import Agent, AgentState

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.world import World


def evaluate_round(
    agents: list[Agent],
    event_bus: EventBus,
    config: SimulationConfig,
    next_agent_id: int,
    world: "World",
) -> tuple[list[Agent], int]:
    """Evaluate survival and reproduction for every agent after a round.

    For each agent:
    - Not HOME -> dies (reason: not_home)
    - HOME but carrots < survival_cost -> dies (reason: starved)
    - HOME and carrots >= survival_cost -> survives + produces offspring

    Offspring count = floor(carrots / reproduction_cost).
    The parent survives *separately*, so with 5 carrots the agent survives
    and produces 1 child (2 agents total).

    Returns the next generation (surviving agents reset + offspring) and the
    updated ``next_agent_id`` counter.
    """
    # Rebuild house resident_ids from scratch to avoid stale data.
    for house in world.houses:
        house.resident_ids.clear()
    for agent in agents:
        house = world.get_house(agent.house_id)
        if house is not None:
            house.resident_ids.append(agent.id)

    next_generation: list[Agent] = []

    for agent in agents:
        # --- Death: did not return home ---
        if agent.state != AgentState.HOME:
            agent.state = AgentState.DEAD
            # Remove from house resident list.
            parent_house = world.get_house(agent.house_id)
            if parent_house is not None and agent.id in parent_house.resident_ids:
                parent_house.resident_ids.remove(agent.id)
            event_bus.emit(
                Event(
                    event_type=EventType.AGENT_DIED,
                    tick=0,
                    data={"agent_id": agent.id, "reason": "not_home"},
                )
            )
            continue

        # --- Death: starved ---
        if agent.carrots_collected < config.survival_cost:
            agent.state = AgentState.DEAD
            # Remove from house resident list.
            parent_house = world.get_house(agent.house_id)
            if parent_house is not None and agent.id in parent_house.resident_ids:
                parent_house.resident_ids.remove(agent.id)
            event_bus.emit(
                Event(
                    event_type=EventType.AGENT_DIED,
                    tick=0,
                    data={
                        "agent_id": agent.id,
                        "reason": "starved",
                        "carrots": agent.carrots_collected,
                    },
                )
            )
            continue

        # --- Survival ---
        carrots = agent.carrots_collected  # snapshot before reset
        parent_house = world.get_house(agent.house_id)

        event_bus.emit(
            Event(
                event_type=EventType.AGENT_SURVIVED,
                tick=0,
                data={"agent_id": agent.id, "carrots": carrots},
            )
        )

        # Reset surviving parent for the next round.
        # Parent stays in their house; reset position to home (house position).
        agent.carrots_collected = 0
        agent.state = AgentState.FORAGING
        agent.has_hunted = False
        agent.waiting_since = None
        if parent_house is not None:
            agent.home = parent_house.position
        agent.position = agent.home
        next_generation.append(agent)

        # --- Reproduction: create offspring ---
        offspring_count = carrots // config.reproduction_cost
        for _ in range(offspring_count):
            # Determine house for the child.
            if (
                parent_house is not None
                and len(parent_house.resident_ids) < parent_house.capacity
            ):
                child_house = parent_house
            else:
                child_house = world.create_house_expanding()

            child_greed = max(1, min(9, agent.greed + random.choice([-1, 0, 1])))
            child = Agent(
                id=next_agent_id,
                position=child_house.position,
                home=child_house.position,
                house_id=child_house.id,
                speed=agent.speed,
                vision_radius=agent.vision_radius,
                greed=child_greed,
                carrots_collected=0,
                state=AgentState.FORAGING,
            )
            child_house.resident_ids.append(child.id)
            next_agent_id += 1
            next_generation.append(child)

            event_bus.emit(
                Event(
                    event_type=EventType.AGENT_BORN,
                    tick=0,
                    data={
                        "agent_id": child.id,
                        "parent_id": agent.id,
                        "house_id": child_house.id,
                        "greed": child_greed,
                    },
                )
            )

    # --- House compaction: remove empty houses, reassign sparse ones ---
    _compact_houses(next_generation, world)

    return next_generation, next_agent_id


def _compact_houses(agents: list[Agent], world: "World") -> None:
    """Remove empty houses and consolidate agents into fewer houses."""
    # Remove houses with no residents
    occupied = [h for h in world.houses if h.resident_ids]
    world.houses = occupied

    # Reassign agents to fill houses sequentially (avoids sprawl)
    for house in world.houses:
        house.resident_ids.clear()

    house_idx = 0
    for agent in agents:
        # Find a house with space
        while house_idx < len(world.houses) and len(world.houses[house_idx].resident_ids) >= world.houses[house_idx].capacity:
            house_idx += 1
        if house_idx >= len(world.houses):
            break
        house = world.houses[house_idx]
        agent.house_id = house.id
        agent.home = house.position
        agent.position = house.position
        house.resident_ids.append(agent.id)
