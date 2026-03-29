"""Agent behavior logic: decides WHERE an agent wants to move each tick."""

from __future__ import annotations

import math
import random
from abc import ABC, abstractmethod

from config import SimulationConfig
from core.models import Agent, AgentState, Position
from core.world import World


# ------------------------------------------------------------------
# Behavior protocol (abstract base)
# ------------------------------------------------------------------


class Behavior(ABC):
    """Interface that every behavior strategy must implement."""

    @abstractmethod
    def decide(
        self,
        agent: Agent,
        world: World,
        tick: int,
        config: SimulationConfig,
        agents: list[Agent],
    ) -> Position:
        """Return the target position the agent wants to move toward.

        The engine is responsible for calling :func:`move_toward` to perform
        the actual movement; this method only expresses *intent*.
        """


# ------------------------------------------------------------------
# Phase 1 behavior: identical for all agents
# ------------------------------------------------------------------


class BasicBehavior(Behavior):
    """Simple foraging behavior with cooperative cow hunting and chicken catching.

    Decision order:
    1. HOME or DEAD -> stay put.
    2. Time to return? -> switch to RETURNING, head home.
    3. RETURNING -> head home.
    4. WAITING_AT_COW:
       - patience expired -> back to FORAGING (fall through to 5).
       - patience not expired -> stay put.
    4b. CATCHING_CHICKEN -> stay put (engine handles resolution).
    5. FORAGING:
       Greed-based target selection among cows, chickens, and carrots:
       - greed >= 7 (selfish): chickens first (safe 2pts), fallback cows
       - greed <= 3 (generous): cows first (5pts with cooperation), fallback chickens
       - greed 4-6 (neutral): prefer whichever is closest
       Then fallback to carrots, then random walk.
    """

    def decide(
        self,
        agent: Agent,
        world: World,
        tick: int,
        config: SimulationConfig,
        agents: list[Agent],
    ) -> Position:
        # 1. Inactive agents don't move.
        if agent.state in (AgentState.HOME, AgentState.DEAD):
            return agent.position

        # 2. Should we start heading home?
        remaining_ticks = config.total_ticks - tick
        ticks_to_home = math.ceil(
            agent.position.distance_to(agent.home) / agent.speed
        )
        safety_margin = math.ceil(ticks_to_home * 0.2)

        if remaining_ticks <= ticks_to_home + safety_margin:
            return agent.home

        # 3. Already returning -> keep heading home.
        if agent.state == AgentState.RETURNING:
            return agent.home

        # 4. Waiting at cow -> check patience or if cow left.
        if agent.state == AgentState.WAITING_AT_COW:
            cow_gone = agent.position not in world.cow_positions
            patience_expired = (
                agent.waiting_since is not None
                and tick - agent.waiting_since >= config.cow_patience_ticks
            )
            if cow_gone or patience_expired:
                agent.state = AgentState.FORAGING
                agent.waiting_since = None
            else:
                return agent.position

        # 4b. Catching chicken -> stay put; the engine resolves the catch.
        if agent.state == AgentState.CATCHING_CHICKEN:
            return agent.position

        # 5. Foraging ----------------------------------------------------------

        # 5a. Scan for cows (only if this agent hasn't hunted yet today).
        best_cow_pos: Position | None = None
        best_cow_dist = agent.vision_radius + 1  # sentinel

        if not agent.has_hunted and agent.greed <= 6:
            for cow in world.get_cows():
                dist = agent.position.distance_to(cow.position)
                if dist > agent.vision_radius:
                    continue
                # Check whether at least 1 *other* non-hunted FORAGING/WAITING agent
                # is within 2 * vision_radius of this cow.
                scan_radius = 2 * agent.vision_radius
                has_partner = False
                for other in agents:
                    if other.id == agent.id or other.has_hunted:
                        continue
                    if other.state not in (AgentState.FORAGING, AgentState.WAITING_AT_COW):
                        continue
                    if other.position.distance_to(cow.position) <= scan_radius:
                        has_partner = True
                        break

                if has_partner and dist < best_cow_dist:
                    best_cow_dist = dist
                    best_cow_pos = cow.position

        # 5a-bis. Scan for free chickens within vision radius.
        best_chicken_pos: Position | None = None
        best_chicken_dist = agent.vision_radius + 1  # sentinel

        for chicken in world.chicken_positions.values():
            if chicken.caught_by is not None:
                continue  # already being caught
            dist = agent.position.distance_to(chicken.position)
            if dist <= agent.vision_radius and dist < best_chicken_dist:
                best_chicken_dist = dist
                best_chicken_pos = chicken.position

        # 5a-ter. Choose between cow and chicken based on greed.
        if agent.greed >= 7:
            # Selfish: prefer chickens (safe 2pts, no conflict risk).
            if best_chicken_pos is not None:
                return best_chicken_pos
            if best_cow_pos is not None:
                return best_cow_pos
        elif agent.greed <= 3:
            # Generous: prefer cows (5pts each with cooperation).
            if best_cow_pos is not None:
                return best_cow_pos
            if best_chicken_pos is not None:
                return best_chicken_pos
        else:
            # Neutral (4-6): prefer whichever is closest.
            if best_cow_pos is not None and best_chicken_pos is not None:
                if best_cow_dist <= best_chicken_dist:
                    return best_cow_pos
                else:
                    return best_chicken_pos
            elif best_cow_pos is not None:
                return best_cow_pos
            elif best_chicken_pos is not None:
                return best_chicken_pos

        # 5b. Look for carrots within vision radius (Manhattan distance).
        closest_carrot = None
        closest_dist = agent.vision_radius + 1  # sentinel

        for carrot in world.get_carrots():
            dist = agent.position.distance_to(carrot.position)
            if dist <= agent.vision_radius and dist < closest_dist:
                closest_dist = dist
                closest_carrot = carrot

        if closest_carrot is not None:
            return closest_carrot.position

        # 5c. No visible target -> random walk (pick a target *speed* steps away).
        return _random_target(agent.position, agent.speed, config)


# ------------------------------------------------------------------
# Movement helper
# ------------------------------------------------------------------


def move_toward(
    current: Position,
    target: Position,
    speed: int,
    config: SimulationConfig,
) -> Position:
    """Move up to *speed* steps from *current* toward *target*.

    Movement is Manhattan-style: exhaust the x-axis difference first, then y.
    The result is clamped within the map bounds ``[0, width-1] x [0, height-1]``.
    """
    x, y = current.x, current.y
    remaining = speed

    # --- horizontal ---
    dx = target.x - x
    step_x = min(abs(dx), remaining)
    if dx > 0:
        x += step_x
    elif dx < 0:
        x -= step_x
    remaining -= step_x

    # --- vertical ---
    if remaining > 0:
        dy = target.y - y
        step_y = min(abs(dy), remaining)
        if dy > 0:
            y += step_y
        elif dy < 0:
            y -= step_y

    # Clamp within map bounds.
    x = max(0, min(x, config.width - 1))
    y = max(0, min(y, config.height - 1))

    return Position(x, y)


# ------------------------------------------------------------------
# Internal helpers
# ------------------------------------------------------------------


def _random_target(
    pos: Position, speed: int, config: SimulationConfig
) -> Position:
    """Return a position *speed* steps away in a random cardinal direction, clamped to map bounds."""
    dx, dy = random.choice(((0, 1), (0, -1), (1, 0), (-1, 0)))
    nx = max(0, min(pos.x + dx * speed, config.width - 1))
    ny = max(0, min(pos.y + dy * speed, config.height - 1))
    return Position(nx, ny)
