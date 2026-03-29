import math
import random

from config import SimulationConfig
from core.events import Event, EventBus, EventType
from core.models import Agent, AgentState, Carrot, Chicken, Cow, House, Position


class World:
    def __init__(self, config: SimulationConfig, event_bus: EventBus) -> None:
        self.config = config
        self.event_bus = event_bus

        # Carrots
        self.carrot_positions: dict[Position, Carrot] = {}
        self._next_carrot_id: int = 0

        # Houses
        self.houses: list[House] = []
        self._next_house_id: int = 0

        # Cows
        self.cow_positions: dict[Position, Cow] = {}
        self._next_cow_id: int = 0
        self._cow_respawn_queue: list[int] = []

        # Chickens
        self.chicken_positions: dict[Position, Chicken] = {}
        self._next_chicken_id: int = 0
        self._chicken_respawn_queue: list[int] = []

    # ==================================================================
    # House API
    # ==================================================================

    def create_house(self, position: Position) -> House:
        """Create a house at *position*, emit HOUSE_CREATED, and return it."""
        house = House(
            id=self._next_house_id,
            position=position,
            capacity=self.config.house_capacity,
        )
        self._next_house_id += 1
        self.houses.append(house)
        self.event_bus.emit(
            Event(
                event_type=EventType.HOUSE_CREATED,
                tick=0,
                data={"house_id": house.id, "position": house.position},
            )
        )
        return house

    def _center(self) -> tuple[int, int]:
        return self.config.width // 2, self.config.height // 2

    # Minimum radius from center — houses spawn outside this zone.
    # Diameter = 40px, so radius = 20.
    VILLAGE_RADIUS = 20
    RING_STEP = 3

    def create_initial_house(self) -> House:
        """Create the first house just outside the village center radius."""
        return self._place_house_on_ring(self.VILLAGE_RADIUS)

    def create_house_expanding(self) -> House:
        """Create a new house on the closest available ring around the village center.

        Houses never spawn inside the center zone (radius < VILLAGE_RADIUS).
        Starts at VILLAGE_RADIUS and expands outward ring by ring.
        """
        return self._place_house_on_ring(self.VILLAGE_RADIUS)

    def _place_house_on_ring(self, min_radius: int) -> House:
        cx, cy = self._center()
        house_positions = {h.position for h in self.houses}

        radius = min_radius
        while radius <= max(self.config.width, self.config.height):
            for _ in range(72):
                angle = random.uniform(0, 2 * math.pi)
                x = cx + int(round(radius * math.cos(angle)))
                y = cy + int(round(radius * math.sin(angle)))
                pos = Position(x, y)
                if (
                    0 <= x < self.config.width
                    and 0 <= y < self.config.height
                    and pos not in house_positions
                ):
                    return self.create_house(pos)
            radius += self.RING_STEP

        raise RuntimeError("Could not find a valid position for a new house")

    def get_house(self, house_id: int) -> House | None:
        """Find a house by its id, or return None."""
        for house in self.houses:
            if house.id == house_id:
                return house
        return None

    # ==================================================================
    # Cow API
    # ==================================================================

    def _spawn_cow_from_edge(self) -> Cow:
        """Spawn a cow at a random edge position and emit COW_SPAWNED."""
        edge = random.choice(["left", "right", "top", "bottom"])
        if edge == "left":
            pos = Position(0, random.randint(0, self.config.height - 1))
        elif edge == "right":
            pos = Position(self.config.width - 1, random.randint(0, self.config.height - 1))
        elif edge == "top":
            pos = Position(random.randint(0, self.config.width - 1), 0)
        else:  # bottom
            pos = Position(random.randint(0, self.config.width - 1), self.config.height - 1)

        cow = Cow(id=self._next_cow_id, position=pos, speed=self.config.cow_speed)
        self._next_cow_id += 1
        self.cow_positions[pos] = cow
        self.event_bus.emit(
            Event(
                event_type=EventType.COW_SPAWNED,
                tick=0,
                data={"cow_id": cow.id, "position": cow.position},
            )
        )
        return cow

    def move_cows(self, tick: int) -> None:
        """Move each cow 1 step in a random direction (respecting cow speed).

        Cows stay within map bounds and don't move onto house positions.
        """
        house_positions = {h.position for h in self.houses}
        directions = [(0, 1), (0, -1), (1, 0), (-1, 0)]

        # Snapshot the current cows so we can mutate the dict safely
        cows = list(self.cow_positions.values())
        for cow in cows:
            dx, dy = random.choice(directions)
            new_x = cow.position.x + dx * cow.speed
            new_y = cow.position.y + dy * cow.speed
            new_pos = Position(new_x, new_y)

            # Bounds check
            if not (0 <= new_x < self.config.width and 0 <= new_y < self.config.height):
                continue
            # Don't move onto a house or another cow
            if new_pos in house_positions:
                continue
            if new_pos in self.cow_positions and self.cow_positions[new_pos] is not cow:
                continue

            # Update position in dict
            old_pos = cow.position
            del self.cow_positions[old_pos]
            cow.position = new_pos
            self.cow_positions[new_pos] = cow

            self.event_bus.emit(
                Event(
                    event_type=EventType.COW_MOVED,
                    tick=tick,
                    data={"cow_id": cow.id, "old_position": old_pos, "new_position": new_pos},
                )
            )

    def try_hunt(self, agents: list[Agent], tick: int) -> list[tuple[Agent, Agent]]:
        """Check all cow positions for cooperative hunts with greed negotiation.

        Sharing rules (cow_food_value = total, e.g. 10):
        - sum == total  -> each gets their claim
        - sum < total   -> each gets claim + leftover // 2
        - sum > total   -> conflict: each gets claim - overlap - 1 (min 0)
        """
        pairs: list[tuple[Agent, Agent]] = []

        waiting_by_pos: dict[Position, list[Agent]] = {}
        for agent in agents:
            if agent.state == AgentState.WAITING_AT_COW:
                waiting_by_pos.setdefault(agent.position, []).append(agent)

        cows_to_remove: list[Position] = []
        for pos, cow in list(self.cow_positions.items()):
            waiting = waiting_by_pos.get(pos, [])
            if len(waiting) >= 2:
                agent1, agent2 = waiting[0], waiting[1]
                total = self.config.cow_food_value
                claim1, claim2 = agent1.greed, agent2.greed
                claim_sum = claim1 + claim2

                if claim_sum <= total:
                    leftover = total - claim_sum
                    share1 = claim1 + leftover // 2
                    share2 = claim2 + (leftover - leftover // 2)
                else:
                    overlap = claim_sum - total
                    share1 = max(0, claim1 - overlap - 1)
                    share2 = max(0, claim2 - overlap - 1)

                agent1.carrots_collected += share1
                agent2.carrots_collected += share2

                self.event_bus.emit(
                    Event(
                        event_type=EventType.COW_KILLED,
                        tick=tick,
                        data={
                            "cow_id": cow.id,
                            "position": pos,
                            "agent1_id": agent1.id,
                            "agent2_id": agent2.id,
                            "greed1": claim1,
                            "greed2": claim2,
                            "share1": share1,
                            "share2": share2,
                        },
                    )
                )

                cows_to_remove.append(pos)
                self._cow_respawn_queue.append(tick + self.config.cow_respawn_ticks)
                pairs.append((agent1, agent2))

        # Remove killed cows
        for pos in cows_to_remove:
            del self.cow_positions[pos]

        return pairs

    def try_respawn_cows(self, tick: int) -> None:
        """Check the respawn queue and spawn new cows from edge when due."""
        remaining: list[int] = []
        for respawn_tick in self._cow_respawn_queue:
            if tick >= respawn_tick:
                self._spawn_cow_from_edge()
            else:
                remaining.append(respawn_tick)
        self._cow_respawn_queue = remaining

    def get_cows(self) -> list[Cow]:
        """Return all cows currently on the map."""
        return list(self.cow_positions.values())

    # ==================================================================
    # Chicken API
    # ==================================================================

    def _spawn_chicken_from_edge(self) -> Chicken:
        """Spawn a chicken at a random edge position and emit CHICKEN_SPAWNED."""
        edge = random.choice(["left", "right", "top", "bottom"])
        if edge == "left":
            pos = Position(0, random.randint(0, self.config.height - 1))
        elif edge == "right":
            pos = Position(self.config.width - 1, random.randint(0, self.config.height - 1))
        elif edge == "top":
            pos = Position(random.randint(0, self.config.width - 1), 0)
        else:  # bottom
            pos = Position(random.randint(0, self.config.width - 1), self.config.height - 1)

        chicken = Chicken(
            id=self._next_chicken_id, position=pos, speed=self.config.chicken_speed
        )
        self._next_chicken_id += 1
        self.chicken_positions[pos] = chicken
        self.event_bus.emit(
            Event(
                event_type=EventType.CHICKEN_SPAWNED,
                tick=0,
                data={"chicken_id": chicken.id, "position": chicken.position},
            )
        )
        return chicken

    def move_chickens(self, tick: int) -> None:
        """Move each free chicken by chicken_speed steps in a random direction.

        Chickens being caught (caught_by is not None) are frozen and don't move.
        Chickens stay within map bounds and don't move onto house positions.
        """
        house_positions = {h.position for h in self.houses}
        directions = [(0, 1), (0, -1), (1, 0), (-1, 0)]

        # Snapshot the current chickens so we can mutate the dict safely
        chickens = list(self.chicken_positions.values())
        for chicken in chickens:
            # Frozen chickens don't move
            if chicken.caught_by is not None:
                continue

            dx, dy = random.choice(directions)
            new_x = chicken.position.x + dx * chicken.speed
            new_y = chicken.position.y + dy * chicken.speed
            new_pos = Position(new_x, new_y)

            # Bounds check
            if not (0 <= new_x < self.config.width and 0 <= new_y < self.config.height):
                continue
            # Don't move onto a house or another chicken
            if new_pos in house_positions:
                continue
            if new_pos in self.chicken_positions and self.chicken_positions[new_pos] is not chicken:
                continue

            # Update position in dict
            old_pos = chicken.position
            del self.chicken_positions[old_pos]
            chicken.position = new_pos
            self.chicken_positions[new_pos] = chicken

            self.event_bus.emit(
                Event(
                    event_type=EventType.CHICKEN_MOVED,
                    tick=tick,
                    data={
                        "chicken_id": chicken.id,
                        "old_position": old_pos,
                        "new_position": new_pos,
                    },
                )
            )

    def start_catching(self, agent: Agent, tick: int) -> bool:
        """If agent is on a free chicken's position, start catching it.

        Sets chicken.caught_by and chicken.caught_at, returns True on success.
        """
        chicken = self.chicken_positions.get(agent.position)
        if chicken is None or chicken.caught_by is not None:
            return False
        chicken.caught_by = agent.id
        chicken.caught_at = tick
        return True

    def try_resolve_catches(
        self, agents: list[Agent], tick: int
    ) -> list[tuple[Agent, Agent | None]]:
        """Resolve chickens whose catch window has expired.

        For each chicken being caught (caught_by is not None):
        - If tick - caught_at >= chicken_catch_ticks (window expired):
          - Find the original catcher agent
          - Check if any other CATCHING_CHICKEN agent is on the same position
          - If 2 agents: each gets chicken_food_value // 2
          - If 1 agent: gets full chicken_food_value
          - Remove chicken, schedule respawn, emit CHICKEN_CAUGHT
        Returns list of (catcher, helper_or_None) pairs.
        """
        results: list[tuple[Agent, Agent | None]] = []
        agents_by_id: dict[int, Agent] = {a.id: a for a in agents}

        chickens_to_remove: list[Position] = []
        for pos, chicken in list(self.chicken_positions.items()):
            if chicken.caught_by is None or chicken.caught_at is None:
                continue
            if tick - chicken.caught_at < self.config.chicken_catch_ticks:
                continue

            # Window expired — resolve the catch
            catcher = agents_by_id.get(chicken.caught_by)
            if catcher is None:
                # Catcher died or is gone; just remove the chicken
                chickens_to_remove.append(pos)
                self._chicken_respawn_queue.append(tick + self.config.chicken_respawn_ticks)
                continue

            # Find a second CATCHING_CHICKEN agent on the same position
            helper: Agent | None = None
            for agent in agents:
                if (
                    agent.id != catcher.id
                    and agent.state == AgentState.CATCHING_CHICKEN
                    and agent.position == pos
                ):
                    helper = agent
                    break

            total = self.config.chicken_food_value
            if helper is not None:
                share = total // 2
                catcher.carrots_collected += share
                helper.carrots_collected += total - share
            else:
                catcher.carrots_collected += total

            self.event_bus.emit(
                Event(
                    event_type=EventType.CHICKEN_CAUGHT,
                    tick=tick,
                    data={
                        "chicken_id": chicken.id,
                        "position": pos,
                        "agent1_id": catcher.id,
                        "agent2_id": helper.id if helper else None,
                        "share1": total // 2 if helper else total,
                        "share2": (total - total // 2) if helper else 0,
                    },
                )
            )

            chickens_to_remove.append(pos)
            self._chicken_respawn_queue.append(tick + self.config.chicken_respawn_ticks)
            results.append((catcher, helper))

        # Remove caught chickens
        for pos in chickens_to_remove:
            del self.chicken_positions[pos]

        return results

    def try_respawn_chickens(self, tick: int) -> None:
        """Check the respawn queue and spawn new chickens from edge when due."""
        remaining: list[int] = []
        for respawn_tick in self._chicken_respawn_queue:
            if tick >= respawn_tick:
                self._spawn_chicken_from_edge()
            else:
                remaining.append(respawn_tick)
        self._chicken_respawn_queue = remaining

    def get_chickens(self) -> list[Chicken]:
        """Return all chickens currently on the map."""
        return list(self.chicken_positions.values())

    # ==================================================================
    # Carrot API (unchanged)
    # ==================================================================

    def try_collect(self, agent: Agent, tick: int) -> bool:
        """If *agent* stands on a carrot, remove it and emit an event."""
        carrot = self.carrot_positions.pop(agent.position, None)
        if carrot is None:
            return False
        agent.carrots_collected += 1
        self.event_bus.emit(
            Event(
                event_type=EventType.AGENT_COLLECTED,
                tick=tick,
                data={"agent_id": agent.id, "carrot_id": carrot.id, "position": carrot.position},
            )
        )
        return True

    def try_respawn(self, tick: int) -> None:
        """Every *respawn_interval_ticks*, spawn up to *respawn_count* new carrots."""
        if tick == 0 or tick % self.config.respawn_interval_ticks != 0:
            return
        for _ in range(self.config.respawn_count):
            if len(self.carrot_positions) >= self.config.max_carrots:
                break
            carrot = self._spawn_carrot()
            self.event_bus.emit(
                Event(
                    event_type=EventType.CARROT_SPAWNED,
                    tick=tick,
                    data={"carrot_id": carrot.id, "position": carrot.position},
                )
            )

    def get_carrots(self) -> list[Carrot]:
        """Return all carrots currently on the map."""
        return list(self.carrot_positions.values())

    # ==================================================================
    # Setup
    # ==================================================================

    def setup(self) -> None:
        """Spawn initial carrots, cows, and chickens; clear all state."""
        # Clear carrots
        self.carrot_positions.clear()
        self._next_carrot_id = 0

        # Clear cows
        self.cow_positions.clear()
        self._next_cow_id = 0
        self._cow_respawn_queue.clear()

        # Clear chickens
        self.chicken_positions.clear()
        self._next_chicken_id = 0
        self._chicken_respawn_queue.clear()

        # Spawn initial carrots
        count = min(self.config.initial_carrots, self.config.max_carrots)
        for _ in range(count):
            carrot = self._spawn_carrot()
            self.event_bus.emit(
                Event(
                    event_type=EventType.CARROT_SPAWNED,
                    tick=0,
                    data={"carrot_id": carrot.id, "position": carrot.position},
                )
            )

        # Spawn initial cows from edges
        for _ in range(self.config.initial_cows):
            self._spawn_cow_from_edge()

        # Spawn initial chickens from edges
        for _ in range(self.config.initial_chickens):
            self._spawn_chicken_from_edge()

    # ==================================================================
    # Internal helpers
    # ==================================================================

    def _spawn_carrot(self) -> Carrot:
        position = self._random_position()
        carrot = Carrot(id=self._next_carrot_id, position=position)
        self._next_carrot_id += 1
        self.carrot_positions[position] = carrot
        return carrot

    def _random_position(self) -> Position:
        """Return a random grid position not occupied by a house, carrot, cow, or chicken."""
        house_positions = {h.position for h in self.houses}
        max_attempts = self.config.width * self.config.height * 2
        for _ in range(max_attempts):
            pos = Position(
                x=random.randint(0, self.config.width - 1),
                y=random.randint(0, self.config.height - 1),
            )
            if (
                pos not in house_positions
                and pos not in self.carrot_positions
                and pos not in self.cow_positions
                and pos not in self.chicken_positions
            ):
                return pos
        raise RuntimeError("Could not find a free position after max attempts")
