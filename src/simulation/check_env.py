from __future__ import annotations
import importlib

mods = ["osmnx", "networkx", "pandas", "yaml"]
for m in mods:
    try:
        importlib.import_module(m)
        print(f"[OK] {m}")
    except Exception as e:
        print(f"[FAIL] {m}: {e}")
