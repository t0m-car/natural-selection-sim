# Architecture

## Principe : Event-Driven + Clean Separation

```
                    ┌─────────────┐
                    │   main.py   │  CLI entry point
                    └──────┬──────┘
                           │
                    ┌──────▼──────┐
                    │   Runner    │  Orchestre generations + mode (fast/visual)
                    └──────┬──────┘
                           │
              ┌────────────┼────────────┐
              │            │            │
       ┌──────▼──────┐    │    ┌───────▼───────┐
       │   Engine     │    │    │   Renderer    │
       │ (simulation) │    │    │  (terminal)   │
       └──────┬──────┘    │    └───────────────┘
              │            │
              │     ┌──────▼──────┐
              │     │    Stats    │
              │     │ (collector) │
              │     └─────────────┘
              │
       ┌──────▼──────┐
       │    Core      │
       │  (models)    │
       └─────────────┘
```

## Structure du projet

```
human_evolution_selfishness/
│
├── main.py                     # CLI : parse args, lance le runner
│
├── core/                       # Domaine pur - ZERO dependance externe
│   ├── __init__.py
│   ├── models.py               # Position, Agent, Carrot, Home
│   ├── world.py                # World : grille, spawn carottes, collision
│   └── events.py               # Systeme d'evenements
│
├── engine/                     # Moteur de simulation
│   ├── __init__.py
│   ├── simulation.py           # SimulationEngine : boucle tick-by-tick
│   ├── behaviors.py            # Logique de decision des agents
│   └── reproduction.py         # Logique fin de round : survie + reproduction
│
├── rendering/                  # Affichage (interchangeable)
│   ├── __init__.py
│   ├── base.py                 # RendererBase (interface abstraite)
│   ├── terminal.py             # TerminalRenderer (rich)
│   └── headless.py             # HeadlessRenderer (mode fast, pas d'affichage)
│
├── stats/                      # Collecte et export de donnees
│   ├── __init__.py
│   ├── collector.py            # StatsCollector : ecoute les events
│   └── display.py              # Affichage final des stats (tableaux, resume)
│
├── config.py                   # Dataclass de configuration
│
├── SIMULATION_DESIGN.md
└── ARCHITECTURE.md
```

## Flux d'une simulation

```
Runner.run(generations=50)
  │
  ├── Pour chaque generation :
  │     │
  │     ├── engine.setup(agents, world)
  │     │
  │     ├── Pour chaque tick (0..600) :
  │     │     │
  │     │     ├── engine.tick()
  │     │     │     ├── Pour chaque agent :
  │     │     │     │     ├── behavior.decide(agent, world, tick)
  │     │     │     │     ├── agent.move()
  │     │     │     │     └── world.try_collect(agent)
  │     │     │     │           └── emit(CarrotCollected)
  │     │     │     │
  │     │     │     └── world.try_respawn(tick)
  │     │     │           └── emit(CarrotSpawned)
  │     │     │
  │     │     ├── renderer.render(world, agents, tick)  # si mode visuel
  │     │     └── stats.on_tick(events)
  │     │
  │     ├── engine.end_round()
  │     │     ├── evaluer survie / mort
  │     │     │     └── emit(AgentDied) / emit(AgentSurvived)
  │     │     └── reproduction
  │     │           └── emit(AgentBorn)
  │     │
  │     └── stats.on_generation_end()
  │           └── print recap tableau
  │
  └── stats.display_final_summary()
```

## Systeme d'evenements

Le coeur de la separation. Le moteur ne fait que emettre, les observateurs ecoutent.

```python
# Evenements possibles
class EventType(Enum):
    TICK             # Nouveau tick
    AGENT_MOVED      # Agent s'est deplace
    AGENT_COLLECTED   # Agent a ramasse une carotte
    AGENT_RETURNING  # Agent rentre a la maison
    AGENT_HOME       # Agent arrive a la maison
    AGENT_DIED       # Agent mort (pas assez de carottes ou pas rentre)
    AGENT_SURVIVED   # Agent survit
    AGENT_BORN       # Nouvel agent (reproduction)
    CARROT_SPAWNED   # Nouvelle carotte apparue
    ROUND_START      # Debut de generation
    ROUND_END        # Fin de generation
```

Avantages :
- On peut ajouter un renderer pygame sans toucher au moteur
- On peut enregistrer tous les events en JSON pour replay
- On peut ajouter des stats sans toucher a rien d'autre
- Le moteur est testable unitairement sans aucun affichage

## Extensibilite pour Phase 2+

### Personnalites
`behaviors.py` contient la logique de decision. Pour ajouter des personnalites :

```python
# Phase 1
class BasicBehavior:
    def decide(self, agent, world, tick) -> Action: ...

# Phase 2
class SageBehavior(BasicBehavior):
    def decide(self, agent, world, tick) -> Action: ...
    # Partage l'info, coopere

class SelfishBehavior(BasicBehavior):
    def decide(self, agent, world, tick) -> Action: ...
    # Vole, bloque

class NormalBehavior(BasicBehavior):
    def decide(self, agent, world, tick) -> Action: ...
    # Comportement standard
```

### Mutations (Phase 2+)
`reproduction.py` gere la creation des enfants. Facile d'ajouter :
- Mutation de la vitesse, du rayon de vision
- Heritage/mutation de la personnalite
- Crossover entre deux parents

### Nouveau renderer
Implementer `RendererBase` et c'est tout :
```python
class PygameRenderer(RendererBase):
    def render(self, world, agents, tick, stats): ...
```
