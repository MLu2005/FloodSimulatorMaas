# Simulation Scenarios

Every `*.yaml` file under this folder is expected to load with
`flood_evac.config.loader.ScenarioLoader` and represent a runnable evacuation
simulation scenario.

Non-runtime model configuration, validation reports, generated experiment
outputs, and archived research-question batches should live outside this folder.
This keeps scenario checks meaningful: a failure here should indicate a
simulation configuration problem, not a mixed-purpose YAML file.

Current active city-scale scenario:

- `maastricht_city_population_weighted.yaml`: Maastricht-wide demand generated
  from the population-weighted origin model in
  `data/models/model3_population_demand/`.

