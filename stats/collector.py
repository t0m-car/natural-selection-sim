from __future__ import annotations

from dataclasses import dataclass, field

from core.events import Event, EventBus, EventType
from core.models import Agent, AgentState


@dataclass
class GenerationStats:
    day: int
    population_start: int
    population_end: int
    births: int
    deaths: int
    carrots_collected: int
    carrots_avg: float
    carrots_min: int
    carrots_max: int
    agents_not_home: int
    survival_rate: float
    cow_kills: int
    chicken_catches: int
    houses: int
    greed_avg: float
    greed_min: int
    greed_max: int
    generous_count: int  # greed 1-3
    neutral_count: int   # greed 4-6
    selfish_count: int   # greed 7-9


class StatsCollector:
    def __init__(self, event_bus: EventBus) -> None:
        self._event_bus = event_bus
        self.history: list[GenerationStats] = []

        self._day: int = 0
        self._population_start: int = 0
        self._carrots_collected: int = 0
        self._deaths: int = 0
        self._births: int = 0
        self._survivors: int = 0
        self._agents_not_home: int = 0
        self._cow_kills: int = 0
        self._chicken_catches: int = 0

        self._event_bus.subscribe(EventType.AGENT_COLLECTED, self._on_agent_collected)
        self._event_bus.subscribe(EventType.AGENT_DIED, self._on_agent_died)
        self._event_bus.subscribe(EventType.AGENT_SURVIVED, self._on_agent_survived)
        self._event_bus.subscribe(EventType.AGENT_BORN, self._on_agent_born)
        self._event_bus.subscribe(EventType.COW_KILLED, self._on_cow_killed)
        self._event_bus.subscribe(EventType.CHICKEN_CAUGHT, self._on_chicken_caught)

    # ── Public API ──────────────────────────────────────────────

    def start_generation(self, day: int, population: int) -> None:
        self._day = day
        self._population_start = population
        self._reset_counters()

    def end_generation(self, agents: list[Agent], num_houses: int = 0) -> None:
        alive = [a for a in agents if a.state == AgentState.HOME]
        if alive:
            carrots = [a.carrots_collected for a in alive]
            carrots_avg = sum(carrots) / len(carrots)
            carrots_min = min(carrots)
            carrots_max = max(carrots)
            greeds = [a.greed for a in alive]
            greed_avg = sum(greeds) / len(greeds)
            greed_min = min(greeds)
            greed_max = max(greeds)
            generous_count = sum(1 for g in greeds if g <= 3)
            neutral_count = sum(1 for g in greeds if 4 <= g <= 6)
            selfish_count = sum(1 for g in greeds if g >= 7)
        else:
            carrots_avg = 0.0
            carrots_min = 0
            carrots_max = 0
            greed_avg = 0.0
            greed_min = 0
            greed_max = 0
            generous_count = 0
            neutral_count = 0
            selfish_count = 0

        population_end = self._survivors + self._births
        survival_rate = (
            self._survivors / self._population_start
            if self._population_start > 0
            else 0.0
        )

        stats = GenerationStats(
            day=self._day,
            population_start=self._population_start,
            population_end=population_end,
            births=self._births,
            deaths=self._deaths,
            carrots_collected=self._carrots_collected,
            carrots_avg=round(carrots_avg, 2),
            carrots_min=carrots_min,
            carrots_max=carrots_max,
            agents_not_home=self._agents_not_home,
            survival_rate=round(survival_rate, 4),
            cow_kills=self._cow_kills,
            chicken_catches=self._chicken_catches,
            houses=num_houses,
            greed_avg=round(greed_avg, 2),
            greed_min=greed_min,
            greed_max=greed_max,
            generous_count=generous_count,
            neutral_count=neutral_count,
            selfish_count=selfish_count,
        )
        self.history.append(stats)

    def get_history(self) -> list[GenerationStats]:
        return list(self.history)

    # ── Event handlers ──────────────────────────────────────────

    def _on_agent_collected(self, event: Event) -> None:
        self._carrots_collected += 1

    def _on_agent_died(self, event: Event) -> None:
        self._deaths += 1
        reason = event.data.get("reason", "")
        if reason == "not_home":
            self._agents_not_home += 1

    def _on_agent_survived(self, event: Event) -> None:
        self._survivors += 1

    def _on_agent_born(self, event: Event) -> None:
        self._births += 1

    def _on_cow_killed(self, event: Event) -> None:
        self._cow_kills += 1

    def _on_chicken_caught(self, event: Event) -> None:
        self._chicken_catches += 1

    # ── Internal ────────────────────────────────────────────────

    def _reset_counters(self) -> None:
        self._carrots_collected = 0
        self._deaths = 0
        self._births = 0
        self._survivors = 0
        self._agents_not_home = 0
        self._cow_kills = 0
        self._chicken_catches = 0
