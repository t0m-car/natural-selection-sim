"""CLI entry point for the Human Evolution simulation."""

from __future__ import annotations

import argparse
import copy
import random

from config import SimulationConfig
from core.events import EventBus
from core.models import Agent, Position
from engine.reproduction import evaluate_round
from engine.simulation import SimulationEngine
from rendering.base import RendererBase
from rendering.headless import HeadlessRenderer
from rendering.terminal import TerminalRenderer
from stats.collector import StatsCollector


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    default_cfg = SimulationConfig()

    parser = argparse.ArgumentParser(
        description="Human Evolution Selfishness Simulation",
    )
    parser.add_argument(
        "-g", "--generations",
        type=int,
        default=50,
        help="Number of generations to simulate (default: 50)",
    )

    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--fast",
        action="store_true",
        help="Headless mode: no visual output, print stats at end",
    )
    mode_group.add_argument(
        "--visual",
        action="store_true",
        help="Terminal visual mode (default)",
    )

    parser.add_argument(
        "-s", "--speed",
        type=float,
        default=1.0,
        help="Visual speed multiplier (default: 1.0, e.g. 10.0 for 10x)",
    )
    parser.add_argument(
        "-p", "--population",
        type=int,
        default=default_cfg.initial_population,
        help=f"Initial population (default: {default_cfg.initial_population})",
    )
    parser.add_argument(
        "-c", "--carrots",
        type=int,
        default=default_cfg.initial_carrots,
        help=f"Initial carrots (default: {default_cfg.initial_carrots})",
    )
    parser.add_argument(
        "-m", "--map-size",
        type=int,
        default=default_cfg.width,
        help=f"Map size (square, default: {default_cfg.width})",
    )
    parser.add_argument(
        "--greed",
        type=str,
        default="5",
        help="Initial greed: single value (e.g. 5) or comma-separated per agent (e.g. 3,3,7,7,5)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Random seed for reproducible runs",
    )

    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)

    if args.seed is not None:
        random.seed(args.seed)

    # 1. Build config, overriding defaults with CLI args
    config = SimulationConfig(
        width=args.map_size,
        height=args.map_size,
        initial_carrots=args.carrots,
        initial_population=args.population,
    )

    # 2. Create EventBus
    event_bus = EventBus()

    # 3. Create StatsCollector (subscribes to event_bus)
    stats = StatsCollector(event_bus)

    # 4. Create SimulationEngine
    engine = SimulationEngine(config, event_bus)

    # 5. Determine renderer mode (visual is default)
    fast_mode = args.fast

    # 6. Parse greed values and create initial agents
    greed_values = [int(g) for g in args.greed.split(",")]
    # If a list is given, population = len(list). Otherwise repeat for population count.
    if len(greed_values) == 1:
        greed_values = greed_values * config.initial_population
    else:
        config = SimulationConfig(
            width=config.width,
            height=config.height,
            initial_carrots=config.initial_carrots,
            initial_population=len(greed_values),
        )

    first_house = engine.world.create_initial_house()
    home = first_house.position
    agents: list[Agent] = []
    next_agent_id = 0
    for greed_val in greed_values:
        # Assign to current house or create new one if full
        current_house = first_house
        for h in engine.world.houses:
            if len(h.resident_ids) < h.capacity:
                current_house = h
                break
        else:
            current_house = engine.world.create_house_expanding()

        agent = Agent(
            id=next_agent_id,
            position=current_house.position,
            home=current_house.position,
            speed=config.speed,
            vision_radius=config.vision_radius,
            house_id=current_house.id,
            greed=max(1, min(9, greed_val)),
        )
        current_house.resident_ids.append(agent.id)
        agents.append(agent)
        next_agent_id += 1

    # 8. Main loop
    renderer: RendererBase

    for day in range(1, args.generations + 1):
        # a. Set up renderer
        if fast_mode:
            renderer = HeadlessRenderer()
        else:
            renderer = TerminalRenderer(
                speed_multiplier=args.speed,
                generation=day,
                total_generations=args.generations,
            )

        # b. Setup round (emits ROUND_START which resets stats via event handler)
        engine.setup_round(agents)

        # Call start_generation AFTER setup_round so it overwrites the
        # event handler's reset with the correct day and population values.
        stats.start_generation(day, len(agents))

        # c. Run ticks
        for tick in range(config.total_ticks):
            engine.tick(tick)
            renderer.render_tick(engine.world, engine.agents, tick, config)

        # e. Snapshot agents BEFORE evaluate_round (to capture their carrots)
        agents_snapshot = copy.deepcopy(agents)

        # d. Evaluate round -> get next generation
        #    (emits AGENT_DIED, AGENT_SURVIVED, AGENT_BORN events which
        #     populate the stats counters for births/deaths/survivors)
        agents, next_agent_id = evaluate_round(agents, event_bus, config, next_agent_id, engine.world)

        # End generation stats using the pre-evaluate snapshot for carrot data,
        # but after evaluate_round so births/deaths/survivors counters are populated.
        stats.end_generation(agents_snapshot, num_houses=len(engine.world.houses))

        # f. Show generation end summary
        renderer.render_generation_end(stats.history[-1])

        # h. Check for extinction
        if len(agents) == 0:
            print(f"\nPopulation extinct after generation {day}.")
            break

    # 9/10. Final summary
    if fast_mode:
        _print_text_summary(stats.history)
    else:
        final_renderer = TerminalRenderer(
            speed_multiplier=args.speed,
            generation=args.generations,
            total_generations=args.generations,
        )
        final_renderer.render_final_summary(stats.history)


def _print_text_summary(history: list) -> None:
    """Print a simple text summary for fast / headless mode."""
    w = 115
    print("\n" + "=" * w)
    print("SIMULATION SUMMARY")
    print("=" * w)
    print(
        f"{'Day':>5} | {'Pop':>5} | "
        f"{'Gen':>4} {'Neu':>4} {'Sel':>4} | "
        f"{'Greed':>5} | "
        f"{'Cows':>4} {'Chkn':>4} | "
        f"{'Births':>6} {'Deaths':>6} | "
        f"{'Avg Food':>8} | {'Surv':>5}"
    )
    print(
        f"{'':>5} | {'':>5} | "
        f"{'1-3':>4} {'4-6':>4} {'7-9':>4} | "
        f"{'avg':>5} | "
        f"{'kill':>4} {'catch':>4} | "
        f"{'':>6} {'':>6} | "
        f"{'':>8} | {'rate':>5}"
    )
    print("-" * w)
    for s in history:
        greed_str = f"{s.greed_avg:.1f}"
        print(
            f"{s.day:>5} | {s.population_start:>5} | "
            f"{s.generous_count:>4} {s.neutral_count:>4} {s.selfish_count:>4} | "
            f"{greed_str:>5} | "
            f"{s.cow_kills:>4} {s.chicken_catches:>4} | "
            f"{s.births:>6} {s.deaths:>6} | "
            f"{s.carrots_avg:>8.1f} | "
            f"{s.survival_rate * 100:>4.0f}%"
        )
    print("=" * w)

    if history:
        last = history[-1]
        print(f"\nFinal population: {last.population_end}")
        print(f"  Generous (1-3): {last.generous_count}")
        print(f"  Neutral  (4-6): {last.neutral_count}")
        print(f"  Selfish  (7-9): {last.selfish_count}")
        print(f"  Avg greed: {last.greed_avg:.1f}")
        print(f"Total generations: {len(history)}")


if __name__ == "__main__":
    main()
