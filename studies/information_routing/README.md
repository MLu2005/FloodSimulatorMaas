# Information Routing Study

Run the full simulation:
```bash
python3 studies/information_routing/run_experiment.py --workers 4
```

Analyze the results:

```bash
python3 studies/information_routing/analyze_results.py --strict
```

Default settings:

- 12 conditions: `information_access` 0/1 x `local_knowledge_baseline` 0.15/1.0 x 3 routers.
- 5 seeds, 1000 agents, 3500 max ticks, 720-tick departure window.
- 600-tick rerouting interval, congestion weight 0.75.
- Stochastic hazard severity 0.1 with 120 max events.
- Unreachable exit nodes are filtered before generating the run files.

Outputs:

- `results/information_routing_agents1000_v3/`
- `results/information_routing_agents1000_v3_analysis/summary.csv`
- `results/information_routing_agents1000_v3_analysis/summary.md`
