# Natural Selection Simulator

Agent-based evolutionary simulation exploring how selfishness and cooperation emerge through natural selection.

## Motivation

One of the most enduring questions in evolutionary biology is why cooperation exists at all. If natural selection rewards individual fitness, why don't purely selfish strategies dominate every population? Richard Dawkins' *The Selfish Gene* (1976) argues that genes act as if they are selfish, favoring behaviors that maximize their own replication -- yet paradoxically, this "selfish" logic can produce cooperative phenotypes. Robert Axelrod's celebrated iterated Prisoner's Dilemma tournaments demonstrated that tit-for-tat and other reciprocal strategies routinely outperform pure defectors when interactions are repeated and reputations matter.

This simulator puts those ideas to the test in an ecological setting. Agents inhabit a shared world with limited resources -- carrots scattered on the ground, cows that require two hunters to bring down, and chickens that can be caught alone. Each agent carries a **greed** trait (1 = generous, 9 = selfish) that governs how it claims rewards and which food sources it prioritizes. The trait is heritable with small mutations, so natural selection acts on greed across generations. The result is a miniature tragedy of the commons: greedy agents may extract more in the short term, but cooperative pairs unlock higher-value resources and split them fairly.

The central question is simple: **does selfishness emerge, persist, or get eliminated?** And under what ecological conditions does each outcome occur? By tuning population size, resource abundance, and the initial distribution of greed, you can watch the evolutionary dynamics unfold generation by generation.

## Key Features

- **Greed as heritable trait** -- each agent's greed (1-9) is inherited by offspring with a random mutation of -1, 0, or +1, enabling natural selection to shape population-level behavior over generations
- **Three food sources with distinct strategic tradeoffs** -- carrots (solo foraging, 1 point), cows (cooperative hunt, up to 10 points shared), and chickens (solo or duo catch, 2 points)
- **Greed-based negotiation for cow hunts** -- when two agents hunt a cow, each claims a share equal to their greed value; fair splits (sum <= 10) yield full value, but greedy overclaiming (sum > 10) triggers a conflict penalty that punishes both hunters
- **Behavioral specialization by greed level** -- generous agents (1-3) prefer high-value cooperative cow hunts, selfish agents (7-9) prefer safe solo chicken catches, and neutral agents (4-6) choose whichever target is closest
- **Survival pressure** -- agents must collect at least 5 food AND return home before the 60-second round timer expires or they die
- **Reproduction proportional to food** -- survivors produce floor(food / 5) offspring, so more successful foragers leave more descendants
- **Housing system** -- agents live in houses (capacity 10) arranged in an expanding ring around the village center; new houses are created when existing ones fill up
- **Event-driven architecture** -- a decoupled event bus connects the simulation engine, stats collector, and renderer, making it easy to extend or swap components
- **Two rendering modes** -- a rich terminal visualization with a live map, color-coded agents by greed, and real-time stats; or a fast headless mode for batch experiments
- **Configurable initial conditions** -- control population size, greed distribution, map size, carrot count, and number of generations via CLI arguments
- **Per-generation statistics** -- tracks population, births, deaths, survival rate, average greed, greed distribution (generous/neutral/selfish), cow kills, and chicken catches

## How It Works

### Food Sources

- **Carrots** -- scattered across the map (100 initial, respawning periodically). An agent walks over a carrot to collect it for 1 food point. Simple, safe, but low value.
- **Cows** -- spawn from map edges (5 initial, respawn after being killed). Hunting a cow requires **exactly 2 agents** at the same position. Each agent claims a number of food points equal to their greed value, and the 10-point cow carcass is divided according to negotiation rules (see below). Agents can only hunt one cow per round.
- **Chickens** -- spawn from map edges (15 initial, fast-moving). A single agent can catch a chicken for 2 food points. If a second agent joins within the catch window (3 seconds), they split the 2 points. Chickens serve as an ecological niche for selfish agents who avoid risky cooperation.

### Cow Sharing Math

When two agents with greed values `g1` and `g2` hunt a cow worth 10 points:

| Condition | Result |
|---|---|
| `g1 + g2 <= 10` | Each gets their claim plus an equal share of leftovers |
| `g1 + g2 > 10` | Conflict: each gets `claim - overlap - 1` (minimum 0) |

Examples:
- Agent(greed=3) + Agent(greed=3): sum=6, leftover=4 -> each gets 5 points (optimal cooperation)
- Agent(greed=5) + Agent(greed=5): sum=10, leftover=0 -> each gets 5 points (fair split)
- Agent(greed=7) + Agent(greed=7): sum=14, overlap=4 -> each gets max(0, 7-4-1) = 2 points (conflict penalty)
- Agent(greed=9) + Agent(greed=9): sum=18, overlap=8 -> each gets max(0, 9-8-1) = 0 points (total waste)

### Survival and Reproduction

1. Each round lasts 60 seconds (600 ticks at 10 ticks/second)
2. Agents forage, hunt, and catch food during the round
3. Before time runs out, agents must calculate travel time and head home with a 20% safety margin
4. **Survival check**: agent must be HOME and have collected >= 5 food
5. **Reproduction**: each survivor produces `floor(food / 5)` offspring. The parent also survives, so an agent with 10 food yields 2 children + itself = 3 agents next round
6. **Mutation**: each child inherits the parent's greed with a random perturbation of -1, 0, or +1 (clamped to 1-9)

### Agent Decision Logic

Agents follow a priority-based behavior system each tick:

1. If dead or home: do nothing
2. If time is running short: switch to returning home
3. If waiting at a cow: check patience (30 ticks max), then resume foraging
4. If catching a chicken: wait for resolution
5. **Foraging** (greed-dependent target selection):
   - Greed >= 7 (selfish): prefer chickens, fallback to cows
   - Greed <= 3 (generous): prefer cows (if a partner is nearby), fallback to chickens
   - Greed 4-6 (neutral): prefer whichever target is closest
   - If no high-value target is visible: forage carrots within vision radius
   - If nothing visible: random walk

## Quick Start

The only external dependency is [rich](https://github.com/Textualize/rich) for the terminal renderer.

```bash
pip install rich
```

### Run with visual mode (default)

```bash
python main.py --visual -g 20 -s 20
```

### Run in fast/headless mode

```bash
python main.py --fast -g 50
```

### Custom greed distribution -- polarized population

```bash
python main.py --fast -g 30 --greed "1,1,1,1,1,5,5,5,5,5,9,9,9,9,9"
```

### Large uniform distribution across all greed levels

```bash
python main.py --fast -g 30 --greed "1,1,1,1,1,1,1,1,1,1,2,2,2,2,2,2,2,2,2,2,3,3,3,3,3,3,3,3,3,3,4,4,4,4,4,4,4,4,4,4,5,5,5,5,5,5,5,5,5,5,6,6,6,6,6,6,6,6,6,6,7,7,7,7,7,7,7,7,7,7,8,8,8,8,8,8,8,8,8,8,9,9,9,9,9,9,9,9,9,9"
```

### CLI Options

| Flag | Description | Default |
|---|---|---|
| `-g`, `--generations` | Number of generations to simulate | 50 |
| `--fast` | Headless mode, print stats table at end | off |
| `--visual` | Live terminal visualization | on (default) |
| `-s`, `--speed` | Visual speed multiplier (e.g. 20 for 20x) | 1.0 |
| `-p`, `--population` | Initial population size | 1 |
| `-c`, `--carrots` | Initial number of carrots | 100 |
| `-m`, `--map-size` | Map dimensions (square) | 100 |
| `--greed` | Initial greed: single value or comma-separated per agent | 5 |

## What Emerges

Typical findings from simulation runs:

- **Moderate greed dominates.** Populations tend to converge toward greed values of 4-6. These agents can cooperate on cow hunts (sum <= 10, fair split) while still being flexible enough to catch chickens when no partner is available.
- **Extreme selfishness is self-defeating.** Agents with greed 8-9 avoid cows (since they know overclaiming destroys value) and rely on chickens worth only 2 points each. They can survive in small numbers but rarely outcompete cooperators who harvest 5-point cow shares.
- **Extreme generosity is exploitable.** Agents with greed 1-2 leave surplus on the table when paired with other generous agents and get poor deals when paired with moderately greedy ones. They tend to be outbred by agents with greed 3-5.
- **Initial conditions matter.** A population starting with all greed=5 agents evolves differently than a polarized mix of 1s and 9s. The latter often sees rapid extinction of extremes followed by convergence toward the center.
- **Resource scarcity amplifies selection pressure.** On smaller maps or with fewer carrots, the advantage of cooperative cow hunting becomes more pronounced, pushing average greed lower.
- **Population booms and busts** are common as successful strategies overshoot carrying capacity, deplete resources, and trigger mass starvation in subsequent rounds.

## Architecture

The project uses an event-driven architecture with clean separation between simulation logic, rendering, and statistics:

```
main.py          CLI entry point, orchestrates generations
config.py        Simulation parameters (dataclass)
core/            Pure domain: models, world grid, event bus
engine/          Simulation engine, agent behaviors, reproduction
rendering/       Terminal renderer (rich) and headless renderer
stats/           Event-driven statistics collector
```

The simulation engine emits events (agent moved, carrot collected, cow killed, agent born, etc.) through an `EventBus`. The stats collector and renderer subscribe to these events independently, so you can swap renderers or add new observers without modifying the engine.

For the full architectural breakdown, see [ARCHITECTURE.md](ARCHITECTURE.md).

## Configuration

Key simulation parameters (all configurable in `config.py`):

| Parameter | Default | Description |
|---|---|---|
| `width` / `height` | 100 | Map dimensions |
| `initial_carrots` | 100 | Carrots spawned at round start |
| `max_carrots` | 150 | Maximum carrots on the map |
| `respawn_count` | 5 | Carrots respawned per interval |
| `respawn_interval_ticks` | 100 | Ticks between carrot respawns (10 seconds) |
| `initial_cows` | 5 | Cows on the map at round start |
| `cow_food_value` | 10 | Total food from one cow |
| `cow_patience_ticks` | 30 | How long an agent waits at a cow for a partner |
| `initial_chickens` | 15 | Chickens on the map at round start |
| `chicken_food_value` | 2 | Total food from one chicken |
| `chicken_catch_ticks` | 30 | Window for a second agent to join a chicken catch |
| `survival_cost` | 5 | Minimum food needed to survive a round |
| `reproduction_cost` | 5 | Food per offspring produced |
| `speed` | 2 | Agent movement speed (cells per tick) |
| `vision_radius` | 20 | How far an agent can see (Manhattan distance) |
| `house_capacity` | 10 | Maximum agents per house |
| `round_duration_seconds` | 60 | Length of each round |
| `ticks_per_second` | 10 | Simulation resolution |

## License

MIT
