# Flood Evacuation Simulation Engine

A reusable, modular, discrete-time agent-based simulation engine for flood evacuation research on the Maastricht road network. 

This engine simulates the movement of boundedly rational, heterogeneous evacuee agents through a road network constrained by queue-based congestion and stochastic flood disruptions. It is designed to answer specific research questions about integrated evacuation modeling, routing strategies, behavioral sensitivity, and the efficacy of municipal interventions.

## Features

- **Pydantic-Validated Configurations:** Full schema validation for stochastic hazards, heterogeneous behavioral routing, and municipal interventions.
- **Geographic Stochastic Flooding:** Generates localized flood disruption events based on geographic susceptibilities (water proximity, elevation).
- **Heterogeneous Agents:** Agents possess heterogeneous behavioral properties including departure delay, compliance rate, and bounded-rationality parameters for rerouting.
- **Queue-Based Movement Engine:** Simulates realistic transit delay, fractional service-rate discharge, capacity restrictions, and spillback blocking.
- **Pluggable Routing Policies:** Strategy-pattern routing (Static, Adaptive, and Congestion-Aware) mapped precisely to agent behavior configurations.
- **Batch Experiment Runner:** Automates evaluations and outputs cross-simulation metrics (clearance time, agent exposure, bottleneck analysis).

## Geographic Stochastic Flooding & Terrain Topology

The engine utilizes high-resolution terrain data (AHN4 Dutch elevation data) to geographically model flood susceptibility. Rather than relying on arbitrary random failures, the **Stochastic Flood Generator** targets low-elevation roads and intersections nearest to water bodies, generating realistic, localized systemic failures.

Below are visualizations of the merged terrain pipeline output applied to the Maastricht canonical road graph:

<p align="center">
  <img src="docs/assets/terrain_1.jpeg" width="45%" alt="Merged Terrain Node Elevation" />
  <img src="docs/assets/terrain_3.jpeg" width="45%" alt="Merged Terrain Edge Slope" />
</p>
<p align="center">
  <img src="docs/assets/terrain_2.jpeg" width="45%" alt="Merged Terrain Edge Slope (Alternative)" />
  <img src="docs/assets/terrain_4.jpeg" width="45%" alt="Merged Terrain Edge Mean Elevation" />
</p>

## Project Architecture

The core prototype is located in `src/flood_evac/` and divided into specialized modular subsystems:
- `config/`: Configuration parsing and domain models.
- `network/`: Immutable canonical graph compilation and runtime mutable state overlays.
- `hazard/`: Translates stochastic flood events into active network disruptions.
- `demand/`: Transforms origin demand into boundedly rational active agents.
- `routing/`: Core logic for `RoutingPolicy` implementations.
- `engine/`: The 9-phase tick loop and movement engine.
- `experiment/`: Batch execution and metrics mapping.

## Testing & Validation

The prototype is thoroughly validated via **200+ unit and integration tests** proving the functionality of the routing policies, configuration bounds, graph traversal, and queue mapping. 

To run the test suite locally:
```bash
pytest
```

## Running the Simulation

A single instance simulation execution can be run via the CLI entry point using a provided scenario configuration:
```bash
python -m flood_evac --config scenarios/maastricht_baseline.yaml
```
