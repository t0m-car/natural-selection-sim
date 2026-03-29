"""Headless renderer -- does nothing.  Used in fast / batch mode."""

from __future__ import annotations

from typing import TYPE_CHECKING

from rendering.base import RendererBase

if TYPE_CHECKING:
    from config import SimulationConfig
    from core.models import Agent
    from core.world import World
    from stats.collector import GenerationStats


class HeadlessRenderer(RendererBase):
    """Silent renderer for headless / fast-mode runs."""

    def render_tick(
        self,
        world: World,
        agents: list[Agent],
        tick: int,
        config: SimulationConfig,
    ) -> None:
        pass

    def render_generation_end(self, stats: GenerationStats) -> None:
        pass

    def render_final_summary(self, history: list[GenerationStats]) -> None:
        pass
