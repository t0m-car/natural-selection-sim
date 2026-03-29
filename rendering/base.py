"""Abstract base class for all renderers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from config import SimulationConfig
    from core.models import Agent
    from core.world import World
    from stats.collector import GenerationStats


class RendererBase(ABC):
    """Interface that every renderer must implement."""

    @abstractmethod
    def render_tick(
        self,
        world: World,
        agents: list[Agent],
        tick: int,
        config: SimulationConfig,
    ) -> None:
        """Render a single simulation tick (called every tick in visual mode)."""

    @abstractmethod
    def render_generation_end(self, stats: GenerationStats) -> None:
        """Render the summary of a completed generation."""

    @abstractmethod
    def render_final_summary(self, history: list[GenerationStats]) -> None:
        """Render the full history table at the end of the simulation."""
