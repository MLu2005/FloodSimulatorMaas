# Flood Evacuation Simulation Metrics

## Problem Statement: Why Clearance Time Was Inverted with Higher Severity

### The Issue

During the grid sweep analysis (240 YAML configurations × 20 seeds = 4801 scenario runs), we observed a counterintuitive result:

| Hazard Severity | Mean Clearance Time | Mean Trapped |
|-----------------|---------------------|--------------|
| Low (h05, 5%)   | ~185 ticks          | ~0.27        |
| Medium (h10, h20) | ~185 ticks        | ~0.18-0.27   |
| **High (h35, 35%)** | **~175 ticks**    | **~6.94**    |

**Expected behavior:** Higher severity (more flooded roads) → **longer** evacuation time
**Observed behavior:** Higher severity → **shorter** evacuation time

This was clearly illogical - more road damage should make evacuation take longer, not shorter.

### Root Cause Analysis

The bug was in `src/flood_evac/engine/metrics.py`, specifically the `clearance_time` calculation:

**Buggy Code (Before):**
```python
# Clearance time: first tick where evacuated + trapped == total agents
total = len(agents)
clearance_tick: int | None = None
for snap in snapshots:
    if total > 0 and snap.evacuated + snap.trapped == total:
        clearance_tick = snap.tick
        break
```

**What it measured:**
- `clearance_time` = when **all agents reached a final state** (either EVACUATED or TRAPPED)

**Why this was wrong:**
1. The simulation ends when `is_complete()` returns True
2. `is_complete()` checks if all agents are either EVACUATED or TRAPPED
3. With higher severity, **more vehicles get trapped** because flooded roads block all paths
4. If fewer vehicles need to be evacuated (many are already trapped), the simulation ends sooner
5. **Result:** More severity → more trapped → fewer to evacuate → shorter "clearance time"

This metric was measuring **when the simulation ends**, not **how long evacuation takes**.

### The Fix

**Corrected Code (After):**
```python
# Clearance time: first tick where ALL agents are evacuated (not just trapped)
# This measures how long it takes to successfully evacuate everyone
total = len(agents)
clearance_tick: int | None = None
for snap in snapshots:
    if total > 0 and snap.evacuated == total:
        clearance_tick = snap.tick
        break
```

**What it measures now:**
- `clearance_time` = when **all agents are successfully evacuated** (TRAPPED doesn't count!)

### Expected Behavior After Fix

| Hazard Severity | Mean Clearance Time | Mean Trapped |
|-----------------|---------------------|--------------|
| Low (h05, 5%)   | ~185 ticks          | ~0.27        |
| Medium (h10, h20) | ~185 ticks        | ~0.18-0.27   |
| **High (h35, 35%)** | **>185 ticks or N/A** | **~6.94**    |

- Higher severity should now show **higher or equal** clearance times
- If the simulation reaches max_ticks before all are evacuated, `clearance_time` will be `None`
- The simulation will run longer (or until max_ticks) when many agents are trapped

### Key Metrics Explained

| Metric | Definition | Interpretation |
|--------|------------|----------------|
| `clearance_time` | First tick where ALL agents are evacuated | How long evacuation takes (higher = worse) |
| `total_evacuated` | Number of agents who reached an exit | Successful evacuations (higher = better) |
| `total_trapped` | Number of agents who couldn't find a path | Failed evacuations (lower = better) |
| `mean_travel_time` | Average travel time for evacuated agents | Efficiency of evacuation route |

### Visualizations to Generate

After re-running the grid sweep with the fixed code:

1. **Clearance Time by Hazard Severity** - Should show increasing times with higher severity
2. **Trapped Vehicles by Hazard Severity** - Should show increasing trapped with higher severity
3. **Success Rate (0 trapped) by Severity** - Should show decreasing success with higher severity
4. **Heatmap: Clearance Time (Routing × Severity)** - Shows routing strategy effectiveness across severities

### Files Modified

- `src/flood_evac/engine/metrics.py` - Fixed clearance_time calculation (line 111-117)

### Files for Analysis

- `src/flood_evac/experiment/grid_sweep.py` - Grid sweep runner
- `src/flood_evac/experiment/analyze_grid_sweep.py` - Analysis and visualization script
- `results/grid_sweep/scenario_runs_summary.csv` - Raw simulation results (after re-run)
- `results/grid_sweep/*/summary.csv` - Per-run summary files
- `results/grid_sweep/*/*.json` - Godot visualization data

### Running the Grid Sweep with Fixed Code

The fixed code is now in `src/flood_evac/engine/metrics.py`. To regenerate results:

```bash
cd /Users/stuwie/vscode/Uni/Project\ 2.2/project2-2-ambulance

# Regenerate grid sweep with fixed metrics calculation
python -m flood_evac.experiment.grid_sweep --num-seeds 20

# Analyze and visualize results
python -m flood_evac.experiment.analyze_grid_sweep
```

The `analyze_grid_sweep.py` script will read the updated CSV and regenerate visualizations.
