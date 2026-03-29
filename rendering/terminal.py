"""Rich-based terminal renderer (Proposition C visual design)."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from rich.console import Console, Group
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from core.models import AgentState
from rendering.base import RendererBase

if TYPE_CHECKING:
    from config import SimulationConfig
    from core.models import Agent
    from core.world import World
    from stats.collector import GenerationStats

# ── Display constants ──────────────────────────────────────────────

# Target display grid size (characters).
GRID_COLS = 50
GRID_ROWS = 50

# Characters
CHAR_EMPTY = "\u00b7"  # middle dot ·
CHAR_AGENT_FORAGING = "\u25b2"  # ▲
CHAR_AGENT_RETURNING = "\u25c4"  # ◄
CHAR_AGENT_WAITING = "\u25cf"  # filled circle ● — agent waiting at cow
CHAR_HOUSE = "\u25a0"  # ■  (was CHAR_HOME)
CHAR_HOME = CHAR_HOUSE  # backward-compat alias
CHAR_CARROT = "\u2666"  # ♦
CHAR_COW = "V"  # cow / bull
CHAR_CHICKEN = "c"  # chicken


def _greed_color(greed: int) -> str:
    """Return a rich color string for the given greed value (1-9).

    Gradient from blue (generous) through white (neutral) to red (selfish).
    """
    greed = max(1, min(9, greed))
    if greed <= 2:
        return "bright_blue"
    if greed <= 4:
        return "cyan"
    if greed == 5:
        return "bright_white"
    if greed <= 7:
        return "yellow"
    return "bright_red"


class TerminalRenderer(RendererBase):
    """Live terminal renderer powered by *rich*.

    Parameters
    ----------
    speed_multiplier:
        Controls the delay between rendered ticks.  At ``1.0`` the renderer
        sleeps ``1 / ticks_per_second`` between frames.  At ``10.0`` it
        sleeps ``1 / (ticks_per_second * 10)``, etc.
    generation:
        Current generation number (1-based), displayed in the header.
    total_generations:
        Total number of generations planned for the run.
    """

    def __init__(
        self,
        speed_multiplier: float = 1.0,
        generation: int = 1,
        total_generations: int = 1,
    ) -> None:
        self.speed_multiplier = max(speed_multiplier, 0.01)
        self.generation = generation
        self.total_generations = total_generations
        self._console = Console()
        self._live: Live | None = None

    # ── RendererBase implementation ────────────────────────────────

    def render_tick(
        self,
        world: World,
        agents: list[Agent],
        tick: int,
        config: SimulationConfig,
    ) -> None:
        renderable = self._build_tick_display(world, agents, tick, config)

        if self._live is None:
            self._live = Live(
                renderable,
                console=self._console,
                refresh_per_second=config.ticks_per_second * self.speed_multiplier,
                transient=True,
            )
            self._live.start()
        else:
            self._live.update(renderable)

        # Pace the simulation so each tick is visible.
        delay = 1.0 / (config.ticks_per_second * self.speed_multiplier)
        time.sleep(delay)

    def render_generation_end(self, stats: GenerationStats) -> None:
        self._stop_live()

        panel = Panel(
            self._generation_end_text(stats),
            title=f"Generation {stats.day} complete",
            border_style="green",
            padding=(1, 2),
        )
        self._console.print(panel)
        # Short pause so the user can read the summary.
        time.sleep(max(0.5, 1.0 / self.speed_multiplier))

    def render_final_summary(self, history: list[GenerationStats]) -> None:
        self._stop_live()

        table = self._build_history_table(history)
        panel = Panel(
            table, title="History", border_style="bright_cyan", padding=(0, 1)
        )
        self._console.print()
        self._console.print(panel)

    # ── Internal: stop live context ────────────────────────────────

    def _stop_live(self) -> None:
        if self._live is not None:
            self._live.stop()
            self._live = None

    # ── Internal: build the main tick display ──────────────────────

    def _build_tick_display(
        self,
        world: World,
        agents: list[Agent],
        tick: int,
        config: SimulationConfig,
    ) -> Panel:
        total_ticks = config.total_ticks
        progress_pct = tick / total_ticks if total_ticks > 0 else 0.0

        # -- Build the scaled-down map grid --
        map_text = self._build_map(world, agents, config)

        # -- Build the stats column --
        alive_agents = [a for a in agents if a.state != AgentState.DEAD]
        returning = sum(1 for a in alive_agents if a.state == AgentState.RETURNING)
        at_home = sum(1 for a in alive_agents if a.state == AgentState.HOME)
        generous = sum(1 for a in alive_agents if a.greed <= 3)
        neutral = sum(1 for a in alive_agents if 4 <= a.greed <= 6)
        selfish = sum(1 for a in alive_agents if a.greed >= 7)
        avg_greed = (
            sum(a.greed for a in alive_agents) / len(alive_agents)
            if alive_agents
            else 0.0
        )

        num_carrots = len(world.carrot_positions)
        num_cows = len(world.cow_positions)
        num_chickens = len(world.chicken_positions)
        catching = sum(
            1 for a in alive_agents if a.state == AgentState.CATCHING_CHICKEN
        )
        waiting = sum(1 for a in alive_agents if a.state == AgentState.WAITING_AT_COW)

        stats_lines: list[Text] = [
            Text.assemble(("Pop: ", "bold"), (str(len(alive_agents)), "bright_white")),
            Text.assemble(("Generous (1-3): ", "bold"), (str(generous), "bright_blue")),
            Text.assemble(("Neutral  (4-6): ", "bold"), (str(neutral), "bright_white")),
            Text.assemble(("Selfish  (7-9): ", "bold"), (str(selfish), "bright_red")),
            Text.assemble(
                ("Avg greed: ", "bold"),
                (f"{avg_greed:.1f}", _greed_color(round(avg_greed))),
            ),
            Text(""),
            Text.assemble(
                ("Food: ", "bold"),
                (f"{num_carrots} ", "bright_white"),
                ("carrots, ", "dim"),
                (f"{num_cows} ", "bright_yellow"),
                ("cows on map", "dim"),
            ),
            Text.assemble(("Cows killed: ", "bold"), (str(waiting), "bright_yellow")),
            Text.assemble(
                ("Chickens: ", "bold"),
                (f"{num_chickens}", "bright_white"),
                ("  Catching: ", "bold"),
                (f"{catching}", "bright_magenta"),
            ),
            Text(""),
            Text.assemble(("Returning: ", "bold"), (str(returning), "yellow")),
            Text.assemble(("Home:      ", "bold"), (str(at_home), "bright_cyan")),
        ]

        # -- Compose map + stats side by side using a Table as layout --
        layout_table = Table.grid(padding=(0, 3))
        layout_table.add_column("map", justify="left", no_wrap=True)
        layout_table.add_column(
            "stats", justify="left", no_wrap=True, vertical="middle"
        )

        stats_text = Text("\n").join(stats_lines)
        layout_table.add_row(map_text, stats_text)

        # -- Progress bar --
        bar_width = 30
        filled = int(bar_width * progress_pct)
        empty = bar_width - filled
        bar_str = "\u2588" * filled + "\u2591" * empty  # ████░░░░
        time_text = Text.assemble(
            ("Time: [", "dim"),
            (bar_str[:filled], "bright_green"),
            (bar_str[filled:], "dim"),
            (f"] {progress_pct:4.0%}", "bold"),
        )

        # -- Combine everything --
        body = Group(
            layout_table,
            Text(""),
            time_text,
        )

        gen_label = f"Day {self.generation}/{self.total_generations}"
        tick_label = f"Tick {tick}/{total_ticks}"
        title = f" Evolution Sim \u2500\u2500 {gen_label} \u2500\u2500 {tick_label} "

        return Panel(
            body,
            title=title,
            border_style="bright_cyan",
            padding=(1, 2),
        )

    # ── Internal: build the scaled map ─────────────────────────────

    def _build_map(
        self,
        world: World,
        agents: list[Agent],
        config: SimulationConfig,
    ) -> Text:
        """Render the world map scaled down to ``GRID_COLS x GRID_ROWS``.

        Each display cell covers a rectangular region of the real map.  If any
        entity falls inside that region, the cell shows the corresponding
        character with priority: agent > carrot > home > empty.
        """
        map_w = config.width
        map_h = config.height

        # Scale factors (how many real cells per display cell).
        sx = max(1, map_w / GRID_COLS)
        sy = max(1, map_h / GRID_ROWS)

        # Pre-compute cell occupancy. We use dicts keyed by (col, row) in
        # display coordinates.  Values are ``(priority, style, char)`` tuples
        # so that each agent can carry its own greed-based colour.
        #   priority: house=1, carrot=2, chicken=3, cow=4,
        #             agent_returning=5, agent_waiting=6,
        #             agent_home=7, agent_foraging=8
        PRIORITY_HOUSE = 1
        PRIORITY_CARROT = 2
        PRIORITY_CHICKEN = 3
        PRIORITY_COW = 4
        PRIORITY_AGENT_RETURNING = 5
        PRIORITY_AGENT_WAITING = 6
        PRIORITY_AGENT_HOME = 7
        PRIORITY_AGENT_FORAGING = 8

        cells: dict[tuple[int, int], tuple[int, str, str]] = {}

        def _set_cell(key: tuple[int, int], prio: int, style: str, char: str) -> None:
            if cells.get(key, (0,))[0] < prio:
                cells[key] = (prio, style, char)

        # Houses (multiple)
        for house in world.houses:
            hx = min(int(house.position.x / sx), GRID_COLS - 1)
            hy = min(int(house.position.y / sy), GRID_ROWS - 1)
            _set_cell((hx, hy), PRIORITY_HOUSE, "bright_blue", CHAR_HOUSE)

        # Carrots
        for carrot in world.carrot_positions.values():
            cx = min(int(carrot.position.x / sx), GRID_COLS - 1)
            cy = min(int(carrot.position.y / sy), GRID_ROWS - 1)
            _set_cell((cx, cy), PRIORITY_CARROT, "bright_red", CHAR_CARROT)

        # Chickens
        for chicken in world.chicken_positions.values():
            chx = min(int(chicken.position.x / sx), GRID_COLS - 1)
            chy = min(int(chicken.position.y / sy), GRID_ROWS - 1)
            if chicken.caught_by is not None:
                _set_cell((chx, chy), PRIORITY_CHICKEN, "bright_magenta", CHAR_CHICKEN)
            else:
                _set_cell((chx, chy), PRIORITY_CHICKEN, "bright_white", CHAR_CHICKEN)

        # Cows
        for cow in world.cow_positions.values():
            cx = min(int(cow.position.x / sx), GRID_COLS - 1)
            cy = min(int(cow.position.y / sy), GRID_ROWS - 1)
            _set_cell((cx, cy), PRIORITY_COW, "bright_yellow", CHAR_COW)

        # Agents (alive only) — colour determined by greed
        for agent in agents:
            if agent.state == AgentState.DEAD:
                continue
            ax = min(int(agent.position.x / sx), GRID_COLS - 1)
            ay = min(int(agent.position.y / sy), GRID_ROWS - 1)
            color = _greed_color(agent.greed)
            if agent.state == AgentState.RETURNING:
                _set_cell((ax, ay), PRIORITY_AGENT_RETURNING, color, CHAR_AGENT_RETURNING)
            elif agent.state == AgentState.WAITING_AT_COW:
                _set_cell((ax, ay), PRIORITY_AGENT_WAITING, color, CHAR_AGENT_WAITING)
            elif agent.state == AgentState.HOME:
                _set_cell((ax, ay), PRIORITY_AGENT_HOME, color, CHAR_AGENT_FORAGING)
            else:
                _set_cell((ax, ay), PRIORITY_AGENT_FORAGING, color, CHAR_AGENT_FORAGING)

        # Build the Text object row by row.
        lines: list[Text] = []
        for row in range(GRID_ROWS):
            line = Text()
            for col in range(GRID_COLS):
                cell = cells.get((col, row))
                if cell is not None:
                    _, style, char = cell
                    line.append(f"{char} ", style=style)
                else:
                    line.append(f"{CHAR_EMPTY} ", style="dim")
            lines.append(line)

        return Text("\n").join(lines)

    # ── Internal: generation end summary ───────────────────────────

    @staticmethod
    def _generation_end_text(stats: GenerationStats) -> Text:
        survival_pct = f"{stats.survival_rate * 100:.0f}%"
        return Text.assemble(
            ("Population: ", "bold"),
            (f"{stats.population_start}", "bright_white"),
            (" -> ", "dim"),
            (f"{stats.population_end}", "bright_white"),
            ("    Births: ", "bold"),
            (f"{stats.births}", "bright_green"),
            ("    Deaths: ", "bold"),
            (f"{stats.deaths}", "bright_red"),
            ("    Survival: ", "bold"),
            (
                survival_pct,
                "bright_green" if stats.survival_rate >= 0.5 else "bright_red",
            ),
            ("\n", ""),
            ("Generous: ", "bold"),
            (f"{stats.generous_count}", "bright_blue"),
            ("  Neutral: ", "bold"),
            (f"{stats.neutral_count}", "bright_white"),
            ("  Selfish: ", "bold"),
            (f"{stats.selfish_count}", "bright_red"),
            ("  |  Avg greed: ", "bold"),
            (
                f"{stats.greed_avg:.1f}",
                _greed_color(round(stats.greed_avg)),
            ),
            ("\n", ""),
            ("Cow kills: ", "bold"),
            (f"{stats.cow_kills}", "bright_yellow"),
            ("  Chicken catches: ", "bold"),
            (f"{stats.chicken_catches}", "bright_magenta"),
            ("  Avg carrots: ", "bold"),
            (f"{stats.carrots_avg:.1f}", "bright_white"),
        )

    # ── Internal: history table ────────────────────────────────────

    @staticmethod
    def _build_history_table(history: list[GenerationStats]) -> Table:
        table = Table(
            show_header=True, header_style="bold bright_cyan", box=None, pad_edge=False
        )
        table.add_column("Day", justify="right", style="bold")
        table.add_column("Pop", justify="right")
        table.add_column("Gen", justify="right", style="bright_blue")
        table.add_column("Neu", justify="right")
        table.add_column("Sel", justify="right", style="bright_red")
        table.add_column("Greed", justify="right")
        table.add_column("Cows", justify="right", style="bright_yellow")
        table.add_column("Chkn", justify="right", style="bright_magenta")
        table.add_column("Survival%", justify="right")

        for s in history:
            survival_style = "bright_green" if s.survival_rate >= 0.5 else "bright_red"
            greed_style = _greed_color(round(s.greed_avg))
            table.add_row(
                str(s.day),
                str(s.population_start),
                str(s.generous_count),
                str(s.neutral_count),
                str(s.selfish_count),
                Text(f"{s.greed_avg:.1f}", style=greed_style),
                str(s.cow_kills),
                str(s.chicken_catches),
                Text(f"{s.survival_rate * 100:.0f}%", style=survival_style),
            )

        return table
