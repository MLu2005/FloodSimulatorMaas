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
- 5 seeds, 1500 agents, 1800 max ticks, 120-tick departure window.
- 10-tick rerouting interval, congestion weight 1.0.
- Full reroute compliance and willingness for the routing-stress run.
- Stochastic hazard severity 0.16 with 240 max events.
- Unreachable exit nodes are filtered before generating the run files.

Outputs:

- `results/information_routing_agents1500_v7/`
- `results/information_routing_agents1500_v7_analysis/summary.csv`
- `results/information_routing_agents1500_v7_analysis/summary.md`
