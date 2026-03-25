# Active Pipeline

Use these scripts as the active working pipeline:
- detect_road_water_crossings.py
- detect_topological_intersections.py
- sync_authoritative_core.py
- rebuild_clean_final_core.py
- qa_check_data_consistency.py
- rebuild_all_data.py
- maintenance_cleanup_pass.py
- maintenance_cleanup_pass_v2.py

Scripts moved to maintenance_legacy are not part of the normal day-to-day rebuild path.

Authoritative data:
- data/core
- data/layers

Convenience / QA views:
- data/core/nodes_clean.parquet
- data/core/edges_clean.parquet
