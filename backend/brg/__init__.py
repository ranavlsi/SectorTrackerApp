"""
Breadth Rotation Graph (BRG / RRG_SMA) Quantitative Engine Package.

Modular pipeline covering:
  - Survivorship-free 50-year CRSP historical breadth & cycle modeling (1976-present)
  - Live point-in-time constituent breadth & leader extraction (2021-present DuckDB/Parquet)
  - RRG-style Breadth Ratio (X) & Breadth Momentum (Y) quadrant scoring
  - k-NN historical analog engine & walk-forward monotone-constrained top/bottom probability
  - Honest Dev (1976-2009) / Val (2010-2018) / Locked Holdout (2019-present) feedback loop
"""

from .config import DEFAULT_CONFIG, load_yaml, save_yaml

__all__ = ["DEFAULT_CONFIG", "load_yaml", "save_yaml"]
