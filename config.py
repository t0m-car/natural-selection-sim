from dataclasses import dataclass


@dataclass
class SimulationConfig:
    # Map
    width: int = 100
    height: int = 100

    # Carrots
    initial_carrots: int = 100
    respawn_interval_ticks: int = 100  # 10s * 10 ticks/s
    respawn_count: int = 5
    max_carrots: int = 150

    # Agents
    initial_population: int = 1
    speed: int = 2
    vision_radius: int = 20
    survival_cost: int = 5
    reproduction_cost: int = 5

    # Houses
    house_capacity: int = 10

    # Cows
    initial_cows: int = 5
    cow_speed: int = 1
    cow_respawn_ticks: int = 10
    cow_food_value: int = 10
    cow_patience_ticks: int = 30

    # Chickens
    initial_chickens: int = 15
    chicken_speed: int = 3
    chicken_food_value: int = 2
    chicken_catch_ticks: int = 30  # 3s window for 2nd agent to join
    chicken_respawn_ticks: int = 20  # 2s respawn

    # Time
    round_duration_seconds: int = 60
    ticks_per_second: int = 10

    @property
    def total_ticks(self) -> int:
        return self.round_duration_seconds * self.ticks_per_second
