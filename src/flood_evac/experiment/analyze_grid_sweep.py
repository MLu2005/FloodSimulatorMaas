#!/usr/bin/env python3
"""
Grid Sweep Analysis Script

Analyzes results from 240 YAML configurations x 20 seeds = 4801 scenario runs.
Provides visualizations for:
- Outlier detection within seed variations
- Differences between YAML configurations (hazard severity, routing, behavior)
- Correlations between metrics
"""

import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np
from pathlib import Path
import re
import warnings
warnings.filterwarnings('ignore')

# Set style for publication-quality plots
plt.style.use('seaborn-v0_8-whitegrid')
sns.set_context("paper", font_scale=1.2)
plt.rcParams['figure.dpi'] = 150
plt.rcParams['savefig.dpi'] = 300

# Paths
CSV_PATH = Path("results/grid_sweep/scenario_runs_summary.csv")
OUTPUT_DIR = Path("results/grid_sweep/visualizations")


def load_data():
    """Load and preprocess the scenario runs summary CSV."""
    df = pd.read_csv(CSV_PATH)
    
    # Extract configuration components from scenario name
    # Format: grid_XXX_DEMAND_hSEVERITY_rSTRATEGY_bBEHAVIOR
    # Note: STRATEGY and BEHAVIOR may contain underscores (e.g., congestion_aware, delayed_departure)
    def parse_scenario_name(row):
        scenario = row['scenario']
        
        # Pattern: grid_XXX_DEMAND_hSEVERITY_rSTRATEGY_bBEHAVIOR
        # Extract components using regex to handle underscores in strategy/behavior names
        pattern = r'^grid_(\d+)_(.+)_h(\d+)_r(.+)_b(.+)$'
        match = re.match(pattern, scenario)
        
        if match:
            idx = match.group(1)
            demand = match.group(2)
            severity = match.group(3)
            routing = match.group(4)
            behavior = match.group(5)
            
            return pd.Series({
                'demand': demand,
                'severity': severity,
                'routing': routing,
                'behavior': behavior
            })
        else:
            # Fallback for unexpected formats
            return pd.Series({
                'demand': 'unknown',
                'severity': '0',
                'routing': 'unknown',
                'behavior': 'unknown'
            })
    
    config_df = df.apply(parse_scenario_name, axis=1)
    df = pd.concat([df, config_df], axis=1)
    
    return df


def identify_outliers(df):
    """Identify outliers within each scenario's 20 seeds."""
    outliers = []
    
    for (scenario, seed_group) in df.groupby('scenario'):
        if len(seed_group) < 20:
            continue  # Skip incomplete scenarios
        
        for metric in ['clearance_time', 'mean_travel_time', 'total_evacuated']:
            values = seed_group[metric].dropna()
            if len(values) < 2:
                continue
            
            # Z-score based outlier detection
            mean = values.mean()
            std = values.std()
            if std == 0:
                continue
            
            z_scores = np.abs((values - mean) / std)
            threshold = 2.5
            outlier_indices = values[z_scores > threshold].index.tolist()
            
            for idx in outlier_indices:
                seed = seed_group.loc[idx, 'seed']
                z_score = z_scores.loc[idx]
                original_value = values.loc[idx]
                
                outliers.append({
                    'scenario': scenario,
                    'seed': seed,
                    'metric': metric,
                    'value': original_value,
                    'z_score': z_score,
                    'deviation_pct': abs(original_value - mean) / mean * 100
                })
    
    return pd.DataFrame(outliers)


def create_summary_plots(df, outliers_df):
    """Create comprehensive summary visualizations."""
    
    OUTPUT_DIR.mkdir(exist_ok=True)
    
    # 1. Boxplot by Configuration Category
    fig, axes = plt.subplots(2, 3, figsize=(16, 10))
    
    # Clearance Time by Routing
    routing_order = ['adaptive', 'congestion_aware', 'static']
    df_sorted = df.copy()
    df_sorted['routing'] = pd.Categorical(df_sorted['routing'], categories=routing_order, ordered=True)
    sns.boxplot(data=df_sorted, x='routing', y='clearance_time', ax=axes[0, 0])
    axes[0, 0].set_title('Clearance Time by Routing Strategy')
    axes[0, 0].set_xlabel('Routing Strategy')
    axes[0, 0].set_ylabel('Clearance Time (ticks)')
    
    # Clearance Time by Hazard Severity
    severity_order = ['5', '10', '20', '35']
    df_sorted['severity'] = pd.Categorical(df_sorted['severity'], categories=severity_order, ordered=True)
    sns.boxplot(data=df_sorted, x='severity', y='clearance_time', ax=axes[0, 1])
    axes[0, 1].set_title('Clearance Time by Hazard Severity')
    axes[0, 1].set_xlabel('Hazard Severity (level)')
    axes[0, 1].set_ylabel('Clearance Time (ticks)')
    
    # Clearance Time by Behavior
    behavior_order = ['delayed_departure', 'full_compliance', 'low_compliance', 'low_information']
    df_sorted['behavior'] = pd.Categorical(df_sorted['behavior'], categories=behavior_order, ordered=True)
    sns.boxplot(data=df_sorted, x='behavior', y='clearance_time', ax=axes[0, 2])
    axes[0, 2].set_title('Clearance Time by Behavior Mode')
    axes[0, 2].set_xlabel('Behavior Mode')
    axes[0, 2].set_ylabel('Clearance Time (ticks)')
    
    # Total Evacuated by Routing
    sns.boxplot(data=df_sorted, x='routing', y='total_evacuated', ax=axes[1, 0])
    axes[1, 0].set_title('Total Evacuated by Routing Strategy')
    axes[1, 0].set_xlabel('Routing Strategy')
    axes[1, 0].set_ylabel('Total Evacuated')
    
    # Total Trapped by Routing
    sns.boxplot(data=df_sorted, x='routing', y='total_trapped', ax=axes[1, 1])
    axes[1, 1].set_title('Total Trapped by Routing Strategy')
    axes[1, 1].set_xlabel('Routing Strategy')
    axes[1, 1].set_ylabel('Total Trapped')
    
    # Mean Travel Time by Routing
    sns.boxplot(data=df_sorted, x='routing', y='mean_travel_time', ax=axes[1, 2])
    axes[1, 2].set_title('Mean Travel Time by Routing Strategy')
    axes[1, 2].set_xlabel('Routing Strategy')
    axes[1, 2].set_ylabel('Mean Travel Time (ticks)')
    
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / 'boxplots_by_category.png', dpi=300, bbox_inches='tight')
    plt.close()
    
    # 2. Heatmap: Clearance Time by Routing x Hazard
    heatmap_data = df_sorted.groupby(['routing', 'severity'])['clearance_time'].mean().unstack()
    
    fig, ax = plt.subplots(figsize=(10, 6))
    sns.heatmap(heatmap_data, annot=True, fmt='.1f', cmap='YlOrRd', ax=ax,
                cbar_kws={'label': 'Average Clearance Time (ticks)'})
    ax.set_title('Heatmap: Average Clearance Time\n(Routing vs Hazard Severity)')
    plt.savefig(OUTPUT_DIR / 'heatmap_routing_severity.png', dpi=300, bbox_inches='tight')
    plt.close()
    
    # 3. Violin plots for distribution analysis
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    
    # Clearance time distribution by routing
    sns.violinplot(data=df_sorted, x='routing', y='clearance_time', ax=axes[0, 0], inner='quartile')
    axes[0, 0].set_title('Clearance Time Distribution by Routing Strategy')
    
    # Clearance time distribution by behavior
    sns.violinplot(data=df_sorted, x='behavior', y='clearance_time', ax=axes[0, 1], inner='quartile')
    axes[0, 1].set_title('Clearance Time Distribution by Behavior Mode')
    
    # Total evacuated distribution
    sns.violinplot(data=df_sorted, x='routing', y='total_evacuated', ax=axes[1, 0], inner='quartile')
    axes[1, 0].set_title('Total Evacuated Distribution by Routing Strategy')
    
    # Total trapped distribution
    sns.violinplot(data=df_sorted, x='behavior', y='total_trapped', ax=axes[1, 1], inner='quartile')
    axes[1, 1].set_title('Total Trapped Distribution by Behavior Mode')
    
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / 'violin_distributions.png', dpi=300, bbox_inches='tight')
    plt.close()
    
    # 4. Scatter plot: Evacuated vs Trapped
    fig, ax = plt.subplots(figsize=(8, 6))
    
    # Color by routing strategy
    scatter = ax.scatter(df_sorted['total_evacuated'], df_sorted['total_trapped'],
                        c=pd.factorize(df_sorted['routing'])[0], 
                        cmap='viridis', alpha=0.6, s=30)
    
    ax.set_xlabel('Total Evacuated')
    ax.set_ylabel('Total Trapped')
    ax.set_title('Evacuation Outcome Scatter Plot\n(Colored by Routing Strategy)')
    
    # Add colorbar with routing labels
    cbar = plt.colorbar(scatter, ax=ax)
    cbar.set_label('Routing Strategy')
    
    # Add diagonal line for perfect evacuation (trapped = 0)
    ax.plot([0, max(df_sorted['total_evacuated'].max(), df_sorted['total_trapped'].max())],
            [0, 0], 'r--', alpha=0.5, label='No Trapped')
    ax.legend()
    
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / 'scatter_evacuated_trapped.png', dpi=300, bbox_inches='tight')
    plt.close()
    
    # 5. Outlier analysis
    if len(outliers_df) > 0:
        fig, axes = plt.subplots(1, 2, figsize=(14, 5))
        
        # Top outliers by z-score
        top_outliers = outliers_df.nlargest(15, 'z_score')
        
        # Plot 1: Z-scores by scenario
        ax1 = axes[0]
        top_outliers_plot = top_outliers.groupby(['scenario', 'metric'])['z_score'].max().reset_index()
        scenarios = top_outliers_plot['scenario'].unique()[:10]
        
        for scenario in scenarios:
            data = top_outliers_plot[top_outliers_plot['scenario'] == scenario]
            ax1.bar(range(len(data)), data['z_score'], label=scenario, alpha=0.7)
        
        ax1.set_xlabel('Scenario-Metric Pair')
        ax1.set_ylabel('Z-Score')
        ax1.set_title(f'Top {len(scenarios)} Scenarios by Outlier Z-Score')
        ax1.legend(bbox_to_anchor=(1.05, 1), loc='upper left')
        
        # Plot 2: Outliers by metric type
        ax2 = axes[1]
        outlier_counts = outliers_df.groupby('metric').size()
        ax2.bar(outlier_counts.index, outlier_counts.values)
        ax2.set_xlabel('Metric Type')
        ax2.set_ylabel('Number of Outliers')
        ax2.set_title(f'Outlier Distribution by Metric (Total: {len(outliers_df)})')
        
        plt.tight_layout()
        plt.savefig(OUTPUT_DIR / 'outlier_analysis.png', dpi=300, bbox_inches='tight')
        plt.close()
    
    # 6. Demand level analysis
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    
    demand_order = ['baseline', 'half', 'double', 'high', 'staggered']
    df_sorted['demand'] = pd.Categorical(df_sorted['demand'], categories=demand_order, ordered=True)
    
    # Clearance time by demand
    sns.boxplot(data=df_sorted, x='demand', y='clearance_time', ax=axes[0, 0])
    axes[0, 0].set_title('Clearance Time by Demand Level')
    axes[0, 0].tick_params(axis='x', rotation=15)
    
    # Evacuated by demand
    sns.boxplot(data=df_sorted, x='demand', y='total_evacuated', ax=axes[0, 1])
    axes[0, 1].set_title('Total Evacuated by Demand Level')
    axes[0, 1].tick_params(axis='x', rotation=15)
    
    # Trapped by demand
    sns.boxplot(data=df_sorted, x='demand', y='total_trapped', ax=axes[1, 0])
    axes[1, 0].set_title('Total Trapped by Demand Level')
    axes[1, 0].tick_params(axis='x', rotation=15)
    
    # Success rate by demand
    success_rate = df_sorted.groupby('demand')['total_trapped'].apply(
        lambda x: (x == 0).mean() * 100
    ).reset_index()
    sns.barplot(data=success_rate, x='demand', y='total_trapped', ax=axes[1, 1])
    axes[1, 1].set_title('Success Rate (% with 0 trapped) by Demand Level')
    axes[1, 1].set_ylabel('Success Rate (%)')
    axes[1, 1].tick_params(axis='x', rotation=15)
    
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / 'demand_analysis.png', dpi=300, bbox_inches='tight')
    plt.close()
    
    # 8. Additional heatmap: Behavior x Demand
    demand_order = ['baseline', 'half', 'double', 'high', 'staggered']
    df_sorted['demand'] = pd.Categorical(df_sorted['demand'], categories=demand_order, ordered=True)
    
    heatmap_data_demand_behavior = df_sorted.groupby(['behavior', 'demand'])['clearance_time'].mean().unstack()
    
    fig, ax = plt.subplots(figsize=(10, 6))
    sns.heatmap(heatmap_data_demand_behavior, annot=True, fmt='.1f', cmap='Blues', ax=ax,
                cbar_kws={'label': 'Average Clearance Time (ticks)'})
    ax.set_title('Heatmap: Average Clearance Time\n(Behavior vs Demand Level)')
    plt.savefig(OUTPUT_DIR / 'heatmap_behavior_demand.png', dpi=300, bbox_inches='tight')
    plt.close()
    
    # 9. Additional heatmap: Routing x Demand
    heatmap_data_routing_demand = df_sorted.groupby(['routing', 'demand'])['clearance_time'].mean().unstack()
    
    fig, ax = plt.subplots(figsize=(10, 6))
    sns.heatmap(heatmap_data_routing_demand, annot=True, fmt='.1f', cmap='Greens', ax=ax,
                cbar_kws={'label': 'Average Clearance Time (ticks)'})
    ax.set_title('Heatmap: Average Clearance Time\n(Routing vs Demand Level)')
    plt.savefig(OUTPUT_DIR / 'heatmap_routing_demand.png', dpi=300, bbox_inches='tight')
    plt.close()
    
    # 10. Additional heatmap: Hazard x Behavior (for static routing)
    static_df = df_sorted[df_sorted['routing'] == 'static']
    heatmap_static_behavior_hazard = static_df.groupby(['behavior', 'severity'])['clearance_time'].mean().unstack()
    
    fig, ax = plt.subplots(figsize=(10, 6))
    sns.heatmap(heatmap_static_behavior_hazard, annot=True, fmt='.1f', cmap='Oranges', ax=ax,
                cbar_kws={'label': 'Average Clearance Time (ticks)'})
    ax.set_title('Heatmap: Static Routing - Behavior vs Hazard\n(Average Clearance Time)')
    plt.savefig(OUTPUT_DIR / 'heatmap_static_behavior_hazard.png', dpi=300, bbox_inches='tight')
    plt.close()
    
    # 11. Additional heatmap: Severity x Demand (for adaptive routing)
    adaptive_df = df_sorted[df_sorted['routing'] == 'adaptive']
    heatmap_adaptive_severity_demand = adaptive_df.groupby(['severity', 'demand'])['clearance_time'].mean().unstack()
    
    fig, ax = plt.subplots(figsize=(10, 6))
    sns.heatmap(heatmap_adaptive_severity_demand, annot=True, fmt='.1f', cmap='Purples', ax=ax,
                cbar_kws={'label': 'Average Clearance Time (ticks)'})
    ax.set_title('Heatmap: Adaptive Routing - Severity vs Demand\n(Average Clearance Time)')
    plt.savefig(OUTPUT_DIR / 'heatmap_adaptive_severity_demand.png', dpi=300, bbox_inches='tight')
    plt.close()
    
    # 12. Additional heatmap: Congestion-aware routing by Severity x Behavior
    congestion_df = df_sorted[df_sorted['routing'] == 'congestion_aware']
    heatmap_cong_severity_behavior = congestion_df.groupby(['severity', 'behavior'])['clearance_time'].mean().unstack()
    
    fig, ax = plt.subplots(figsize=(10, 6))
    sns.heatmap(heatmap_cong_severity_behavior, annot=True, fmt='.1f', cmap='Reds', ax=ax,
                cbar_kws={'label': 'Average Clearance Time (ticks)'})
    ax.set_title('Heatmap: Congestion-Aware Routing - Severity vs Behavior\n(Average Clearance Time)')
    plt.savefig(OUTPUT_DIR / 'heatmap_congestion_severity_behavior.png', dpi=300, bbox_inches='tight')
    plt.close()
    
    # 13. Additional heatmap: Total Trapped by Routing x Severity
    heatmap_trapped = df_sorted.groupby(['routing', 'severity'])['total_trapped'].mean().unstack()
    
    fig, ax = plt.subplots(figsize=(10, 6))
    sns.heatmap(heatmap_trapped, annot=True, fmt='.2f', cmap='Reds', ax=ax,
                cbar_kws={'label': 'Average Trapped Vehicles'})
    ax.set_title('Heatmap: Average Total Trapped\n(Routing vs Hazard Severity)')
    plt.savefig(OUTPUT_DIR / 'heatmap_trapped_routing_severity.png', dpi=300, bbox_inches='tight')
    plt.close()
    
    # 14. Violin plots: Clearance time by all factors combined
    fig, axes = plt.subplots(2, 3, figsize=(18, 10))
    
    # Clearance time by demand
    sns.violinplot(data=df_sorted, x='demand', y='clearance_time', ax=axes[0, 0], inner='quartile')
    axes[0, 0].set_title('Clearance Time by Demand Level')
    axes[0, 0].tick_params(axis='x', rotation=15)
    
    # Clearance time by severity
    sns.violinplot(data=df_sorted, x='severity', y='clearance_time', ax=axes[0, 1], inner='quartile')
    axes[0, 1].set_title('Clearance Time by Hazard Severity')
    
    # Mean travel time by routing
    sns.violinplot(data=df_sorted, x='routing', y='mean_travel_time', ax=axes[0, 2], inner='quartile')
    axes[0, 2].set_title('Mean Travel Time by Routing Strategy')
    
    # Mean travel time by behavior
    sns.violinplot(data=df_sorted, x='behavior', y='mean_travel_time', ax=axes[1, 0], inner='quartile')
    axes[1, 0].set_title('Mean Travel Time by Behavior Mode')
    
    # Mean travel time by demand
    sns.violinplot(data=df_sorted, x='demand', y='mean_travel_time', ax=axes[1, 1], inner='quartile')
    axes[1, 1].set_title('Mean Travel Time by Demand Level')
    axes[1, 1].tick_params(axis='x', rotation=15)
    
    # Num ticks distribution
    sns.violinplot(data=df_sorted, x='routing', y='num_ticks', ax=axes[1, 2], inner='quartile')
    axes[1, 2].set_title('Num Ticks by Routing Strategy')
    
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / 'violin_all_metrics.png', dpi=300, bbox_inches='tight')
    plt.close()
    
    # 15. Violin plots: Success rate analysis
    success_df = df_sorted.copy()
    success_df['success'] = (success_df['total_trapped'] == 0).astype(int)
    
    fig, axes = plt.subplots(2, 3, figsize=(18, 10))
    
    # Success rate by demand
    success_by_demand = success_df.groupby('demand')['success'].mean() * 100
    success_by_demand.plot(kind='bar', ax=axes[0, 0])
    axes[0, 0].set_title('Success Rate by Demand Level')
    axes[0, 0].set_ylabel('Success Rate (%)')
    axes[0, 0].tick_params(axis='x', rotation=15)
    
    # Success rate by routing
    success_by_routing = success_df.groupby('routing')['success'].mean() * 100
    success_by_routing.plot(kind='bar', ax=axes[0, 1])
    axes[0, 1].set_title('Success Rate by Routing Strategy')
    axes[0, 1].set_ylabel('Success Rate (%)')
    
    # Success rate by behavior
    success_by_behavior = success_df.groupby('behavior')['success'].mean() * 100
    success_by_behavior.plot(kind='bar', ax=axes[0, 2])
    axes[0, 2].set_title('Success Rate by Behavior Mode')
    axes[0, 2].set_ylabel('Success Rate (%)')
    
    # Success rate by severity
    success_by_severity = success_df.groupby('severity')['success'].mean() * 100
    success_by_severity.plot(kind='bar', ax=axes[1, 0])
    axes[1, 0].set_title('Success Rate by Hazard Severity')
    axes[1, 0].set_ylabel('Success Rate (%)')
    
    # Evacuation rate by routing
    evacuation_by_routing = df_sorted.groupby('routing')['total_evacuated'].mean()
    evacuation_by_routing.plot(kind='bar', ax=axes[1, 1])
    axes[1, 1].set_title('Average Evacuated by Routing Strategy')
    axes[1, 1].set_ylabel('Average Evacuated')
    
    # Wallclock time by routing
    wallclock_by_routing = df_sorted.groupby('routing')['wallclock_sec'].mean()
    wallclock_by_routing.plot(kind='bar', ax=axes[1, 2])
    axes[1, 2].set_title('Average Wallclock Time by Routing Strategy')
    axes[1, 2].set_ylabel('Wallclock Time (sec)')
    
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / 'violin_success_rates.png', dpi=300, bbox_inches='tight')
    plt.close()
    
    # 16. Multi-panel violin: All metrics by routing
    fig, axes = plt.subplots(2, 3, figsize=(18, 10))
    
    sns.violinplot(data=df_sorted, x='routing', y='clearance_time', ax=axes[0, 0], inner='quartile')
    axes[0, 0].set_title('Clearance Time Distribution by Routing')
    
    sns.violinplot(data=df_sorted, x='routing', y='total_evacuated', ax=axes[0, 1], inner='quartile')
    axes[0, 1].set_title('Total Evacuated Distribution by Routing')
    
    sns.violinplot(data=df_sorted, x='routing', y='total_trapped', ax=axes[0, 2], inner='quartile')
    axes[0, 2].set_title('Total Trapped Distribution by Routing')
    
    sns.violinplot(data=df_sorted, x='routing', y='mean_travel_time', ax=axes[1, 0], inner='quartile')
    axes[1, 0].set_title('Mean Travel Time Distribution by Routing')
    
    sns.violinplot(data=df_sorted, x='routing', y='num_ticks', ax=axes[1, 1], inner='quartile')
    axes[1, 1].set_title('Num Ticks Distribution by Routing')
    
    sns.violinplot(data=df_sorted, x='routing', y='wallclock_sec', ax=axes[1, 2], inner='quartile')
    axes[1, 2].set_title('Wallclock Time Distribution by Routing')
    
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / 'violin_routing_metrics.png', dpi=300, bbox_inches='tight')
    plt.close()
    
    # 17. Multi-panel violin: All metrics by behavior
    fig, axes = plt.subplots(2, 3, figsize=(18, 10))
    
    sns.violinplot(data=df_sorted, x='behavior', y='clearance_time', ax=axes[0, 0], inner='quartile')
    axes[0, 0].set_title('Clearance Time Distribution by Behavior')
    
    sns.violinplot(data=df_sorted, x='behavior', y='total_evacuated', ax=axes[0, 1], inner='quartile')
    axes[0, 1].set_title('Total Evacuated Distribution by Behavior')
    
    sns.violinplot(data=df_sorted, x='behavior', y='total_trapped', ax=axes[0, 2], inner='quartile')
    axes[0, 2].set_title('Total Trapped Distribution by Behavior')
    
    sns.violinplot(data=df_sorted, x='behavior', y='mean_travel_time', ax=axes[1, 0], inner='quartile')
    axes[1, 0].set_title('Mean Travel Time Distribution by Behavior')
    
    sns.violinplot(data=df_sorted, x='behavior', y='num_ticks', ax=axes[1, 1], inner='quartile')
    axes[1, 1].set_title('Num Ticks Distribution by Behavior')
    
    sns.violinplot(data=df_sorted, x='behavior', y='wallclock_sec', ax=axes[1, 2], inner='quartile')
    axes[1, 2].set_title('Wallclock Time Distribution by Behavior')
    
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / 'violin_behavior_metrics.png', dpi=300, bbox_inches='tight')
    plt.close()
    
    # 18. Multi-panel violin: All metrics by demand
    fig, axes = plt.subplots(2, 3, figsize=(18, 10))
    
    sns.violinplot(data=df_sorted, x='demand', y='clearance_time', ax=axes[0, 0], inner='quartile')
    axes[0, 0].set_title('Clearance Time Distribution by Demand')
    axes[0, 0].tick_params(axis='x', rotation=15)
    
    sns.violinplot(data=df_sorted, x='demand', y='total_evacuated', ax=axes[0, 1], inner='quartile')
    axes[0, 1].set_title('Total Evacuated Distribution by Demand')
    axes[0, 1].tick_params(axis='x', rotation=15)
    
    sns.violinplot(data=df_sorted, x='demand', y='total_trapped', ax=axes[0, 2], inner='quartile')
    axes[0, 2].set_title('Total Trapped Distribution by Demand')
    axes[0, 2].tick_params(axis='x', rotation=15)
    
    sns.violinplot(data=df_sorted, x='demand', y='mean_travel_time', ax=axes[1, 0], inner='quartile')
    axes[1, 0].set_title('Mean Travel Time Distribution by Demand')
    axes[1, 0].tick_params(axis='x', rotation=15)
    
    sns.violinplot(data=df_sorted, x='demand', y='num_ticks', ax=axes[1, 1], inner='quartile')
    axes[1, 1].set_title('Num Ticks Distribution by Demand')
    axes[1, 1].tick_params(axis='x', rotation=15)
    
    sns.violinplot(data=df_sorted, x='demand', y='wallclock_sec', ax=axes[1, 2], inner='quartile')
    axes[1, 2].set_title('Wallclock Time Distribution by Demand')
    axes[1, 2].tick_params(axis='x', rotation=15)
    
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / 'violin_demand_metrics.png', dpi=300, bbox_inches='tight')
    plt.close()
    
    # 19. Multi-panel violin: All metrics by severity
    fig, axes = plt.subplots(2, 3, figsize=(18, 10))
    
    sns.violinplot(data=df_sorted, x='severity', y='clearance_time', ax=axes[0, 0], inner='quartile')
    axes[0, 0].set_title('Clearance Time Distribution by Severity')
    
    sns.violinplot(data=df_sorted, x='severity', y='total_evacuated', ax=axes[0, 1], inner='quartile')
    axes[0, 1].set_title('Total Evacuated Distribution by Severity')
    
    sns.violinplot(data=df_sorted, x='severity', y='total_trapped', ax=axes[0, 2], inner='quartile')
    axes[0, 2].set_title('Total Trapped Distribution by Severity')
    
    sns.violinplot(data=df_sorted, x='severity', y='mean_travel_time', ax=axes[1, 0], inner='quartile')
    axes[1, 0].set_title('Mean Travel Time Distribution by Severity')
    
    sns.violinplot(data=df_sorted, x='severity', y='num_ticks', ax=axes[1, 1], inner='quartile')
    axes[1, 1].set_title('Num Ticks Distribution by Severity')
    
    sns.violinplot(data=df_sorted, x='severity', y='wallclock_sec', ax=axes[1, 2], inner='quartile')
    axes[1, 2].set_title('Wallclock Time Distribution by Severity')
    
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / 'violin_severity_metrics.png', dpi=300, bbox_inches='tight')
    plt.close()
    
    # 7. Seed variation analysis (within-scenario variance)
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    
    # Coefficient of variation by scenario
    cv_by_scenario = df_sorted.groupby('scenario')['clearance_time'].agg(
        mean=lambda x: x.mean(),
        std=lambda x: x.std(),
        cv=lambda x: x.std() / x.mean() * 100 if x.mean() > 0 else 0
    ).reset_index()
    
    # Top 15 scenarios by CV (highest seed variation)
    top_cv = cv_by_scenario.nlargest(15, 'cv')
    
    sns.barplot(data=top_cv, x='scenario', y='cv', ax=axes[0, 0])
    axes[0, 0].set_title('Top 15 Scenarios by Coefficient of Variation (Clearance Time)')
    axes[0, 0].tick_params(axis='x', rotation=45)
    
    # Bottom 15 scenarios by CV (most consistent)
    bottom_cv = cv_by_scenario.nsmallest(15, 'cv')
    
    sns.barplot(data=bottom_cv, x='scenario', y='cv', ax=axes[0, 1])
    axes[0, 1].set_title('Bottom 15 Scenarios by Coefficient of Variation (Most Consistent)')
    axes[0, 1].tick_params(axis='x', rotation=45)
    
    # Distribution of CV values
    sns.histplot(cv_by_scenario['cv'], bins=30, ax=axes[1, 0])
    axes[1, 0].set_xlabel('Coefficient of Variation (%)')
    axes[1, 0].set_ylabel('Number of Scenarios')
    axes[1, 0].set_title(f'Distribution of Seed Variation (CV)\nMean CV: {cv_by_scenario["cv"].mean():.1f}%')
    
    # Summary statistics
    axes[1, 1].axis('off')
    summary_text = f"""
Seed Variation Analysis Summary
{'='*40}

Total Scenarios: {len(cv_by_scenario)}
Mean CV (Clearance Time): {cv_by_scenario['cv'].mean():.2f}%
Median CV (Clearance Time): {cv_by_scenario['cv'].median():.2f}%
Max CV (Clearance Time): {cv_by_scenario['cv'].max():.2f}%
Min CV (Clearance Time): {cv_by_scenario['cv'].min():.2f}%

Key Insights:
- scenarios with highest seed variation
- most consistent scenarios (lowest CV)
- overall stability of results across seeds
"""
    axes[1, 1].text(0.1, 0.95, summary_text, transform=axes[1, 1].transAxes,
                   fontsize=9, verticalalignment='top', fontfamily='monospace')
    
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / 'seed_variation_analysis.png', dpi=300, bbox_inches='tight')
    plt.close()


def print_summary_statistics(df):
    """Print key statistics to console."""
    print("\n" + "="*60)
    print("GRID SWEEP ANALYSIS SUMMARY")
    print("="*60)
    
    # Basic counts
    num_scenarios = df['scenario'].nunique()
    seeds_per_scenario = df.groupby('scenario').size().iloc[0]
    
    print(f"\nData Overview:")
    print(f"  Total Scenario Runs: {len(df)}")
    print(f"  Unique Scenarios: {num_scenarios}")
    print(f"  Seeds per Scenario: {seeds_per_scenario}")
    
    # Overall metrics
    print(f"\nOverall Metrics:")
    print(f"  Mean Clearance Time: {df['clearance_time'].mean():.1f} ticks")
    print(f"  Median Clearance Time: {df['clearance_time'].median():.1f} ticks")
    print(f"  Max Clearance Time: {df['clearance_time'].max():.1f} ticks")
    print(f"  Mean Total Evacuated: {df['total_evacuated'].mean():.1f}")
    print(f"  Mean Total Trapped: {df['total_trapped'].mean():.2f}")
    
    # By routing strategy
    print(f"\nBy Routing Strategy:")
    for routing in df['routing'].unique():
        routing_data = df[df['routing'] == routing]
        print(f"  {routing}:")
        print(f"    Clearance Time: {routing_data['clearance_time'].mean():.1f} ticks")
        print(f"    Evacuated: {routing_data['total_evacuated'].mean():.1f}")
        print(f"    Trapped: {routing_data['total_trapped'].mean():.2f}")
    
    # By hazard severity
    print(f"\nBy Hazard Severity:")
    for severity in sorted(df['severity'].unique()):
        sev_data = df[df['severity'] == severity]
        print(f"  h{severity}:")
        print(f"    Clearance Time: {sev_data['clearance_time'].mean():.1f} ticks")
        print(f"    Evacuated: {sev_data['total_evacuated'].mean():.1f}")
        print(f"    Trapped: {sev_data['total_trapped'].mean():.2f}")
    
    # Success rate
    total_with_zero_trapped = (df['total_trapped'] == 0).sum()
    total_scenarios = df['scenario'].nunique()
    
    print(f"\nSuccess Analysis:")
    print(f"  Scenarios with at least one run with 0 trapped: {total_with_zero_trapped}")
    print(f"  Overall success rate: {(total_with_zero_trapped / len(df) * 100):.1f}%")
    
    # Outliers
    print(f"\nOutlier Detection:")
    print(f"  Total outliers detected: {df.isna().sum().sum()}")
    
    print("\n" + "="*60)
    print(f"Visualizations saved to: {OUTPUT_DIR}")
    print("="*60 + "\n")


def main():
    """Main analysis function."""
    print("Loading data...")
    df = load_data()
    
    print("Identifying outliers...")
    outliers_df = identify_outliers(df)
    
    print("\nGenerating visualizations...")
    create_summary_plots(df, outliers_df)
    
    print_summary_statistics(df)
    
    print(f"\nAnalysis complete! Check the {OUTPUT_DIR} directory for plots.")
    print("\nGenerated Plots:")
    print("  - boxplots_by_category.png: Key metrics by configuration category")
    print("  - heatmap_routing_severity.png: Clearance time (Routing vs Hazard)")
    print("  - heatmap_behavior_demand.png: Clearance time (Behavior vs Demand)")
    print("  - heatmap_routing_demand.png: Clearance time (Routing vs Demand)")
    print("  - heatmap_static_behavior_hazard.png: Static routing (Behavior vs Hazard)")
    print("  - heatmap_adaptive_severity_demand.png: Adaptive routing (Severity vs Demand)")
    print("  - heatmap_congestion_severity_behavior.png: Congestion-aware (Severity vs Behavior)")
    print("  - heatmap_trapped_routing_severity.png: Trapped vehicles (Routing vs Hazard)")
    print("  - violin_distributions.png: Distribution analysis")
    print("  - violin_all_metrics.png: All metrics by factor")
    print("  - violin_routing_metrics.png: All metrics by routing")
    print("  - violin_behavior_metrics.png: All metrics by behavior")
    print("  - violin_demand_metrics.png: All metrics by demand")
    print("  - violin_severity_metrics.png: All metrics by severity")
    print("  - violin_success_rates.png: Success rate analysis")
    print("  - scatter_evacuated_trapped.png: Outcome scatter plot")
    print("  - demand_analysis.png: Demand level effects")
    print("  - outlier_analysis.png: Outlier detection analysis")
    print("  - seed_variation_analysis.png: Within-scenario variation (CV)")


if __name__ == "__main__":
    main()