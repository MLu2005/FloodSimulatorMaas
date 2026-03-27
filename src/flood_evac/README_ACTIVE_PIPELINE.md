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
- run_ahn4_dtm_pipeline.py (optional AHN4 DTM augmentation from PDOK ATOM; writes augmented outputs under data/dtm/ahn4/output)
- build_ahn_road_elevation_layer.py (backward-compatible alias of run_ahn4_dtm_pipeline.py)
- run_terrain_merged_pipeline.py (optional merged terrain pipeline: AHN4 DTM + Belgian DTM/MNT under data/dtm/*, with outputs under data/dtm/terrain_merged; includes official Flanders WCS auto-download fallback)

Scripts moved to maintenance_legacy are not part of the normal day-to-day rebuild path.

Authoritative data:
- data/core
- data/layers

Convenience / QA views:
- data/core/nodes_clean.parquet
- data/core/edges_clean.parquet
