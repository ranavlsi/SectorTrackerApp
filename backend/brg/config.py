"""
Configuration and lightweight YAML persistence for the BRG (RRG_SMA) engine.
All strategy, breadth, normalization, backtest, and leader parameters live in YAML.
"""

import copy
import os

DEFAULT_CONFIG = {
    "universe": {
        "min_price": 3.0,
        "min_adv_dollar_20d": 1_000_000.0,
        "min_history_bars": 200,
        "exclude_etf": True,
        "exclude_adr": True,
        "min_group_size": 8,
    },
    "metrics": {
        "ma_type": "SMA",
        "ma_short": 20,
        "ma_mid": 50,
        "ma_long": 200,
        "k_short": 5,
        "k_mid": 10,
        "k_long": 20,
    },
    "scoring": {
        "level_weights": {
            "pct_20": 0.15,
            "pct_50": 0.25,
            "pct_200": 0.25,
            "rise_50": 0.15,
            "rise_200": 0.10,
            "med_spread": 0.10,
        },
        "momentum_weights": {
            "d_level": 0.30,
            "d_pct20": 0.20,
            "d_pct50": 0.20,
            "med_accel": 0.15,
            "med_spread_chg": 0.15,
        },
        "norm_window": 252,
        "mom_window": 10,
        "ema_smooth": 4,
        "z_scale": 2.0,
    },
    "signals": {
        "thrust_low": 30.0,
        "thrust_high": 70.0,
        "thrust_window": 10,
        "washout_50": 15.0,
        "overbought_50": 85.0,
        "market_bottom_rally_6m": 0.15,
        "market_top_drop_6m": 0.10,
        "sector_bottom_rally_6m": 0.20,
        "sector_top_drop_6m": 0.15,
        "top_prob_threshold": 0.30,
        "bottom_prob_threshold": 0.44,
        "require_ma200_decel_for_top": False,
        "require_thrust_or_curl_for_bottom": False,
        "quadrant_conf_min": 1.25,
        "l2_reg": 3.0,
        "knn_k": 25,
        "knn_purge_days": 252,
    },
    "splits": {
        "dev_start": "1976-01-02",
        "dev_end": "2009-12-31",
        "val_start": "2010-07-05",
        "val_end": "2018-12-31",
        "holdout_start": "2019-07-03",
        "embargo_weeks": 26,
    },
    "backtest": {
        "tx_cost_bps": 10.0,
        "small_cap_tx_bps": 25.0,
        "top_n_sectors": 3,
        "rebalance_freq": "W",
        "horizon_weeks_quadrant": 8,
        "horizon_weeks_signal": 13,
        "signal_rally_target": 0.10,
        "signal_max_adverse": -0.07,
    },
    "leaders": {
        "min_price": 10.0,
        "min_adv50_dollar": 10_000_000.0,
        "max_top_prob_exclude": 70.0,
        "overextension_pct50": 25.0,
        "top_per_group": 8,
        "top_overall": 20,
        "score_weights": {
            "trend": 0.25,
            "expansion": 0.15,
            "rs": 0.30,
            "high52w": 0.12,
            "accum": 0.10,
            "consistency": 0.08,
        },
    },
}


def _to_yaml_lines(obj, indent=0):
    pad = "  " * indent
    lines = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, (dict, list)):
                lines.append(f"{pad}{k}:")
                lines.extend(_to_yaml_lines(v, indent + 1))
            elif isinstance(v, bool):
                lines.append(f"{pad}{k}: {'true' if v else 'false'}")
            elif v is None:
                lines.append(f"{pad}{k}: null")
            elif isinstance(v, str):
                lines.append(f"{pad}{k}: \"{v}\"")
            else:
                lines.append(f"{pad}{k}: {v}")
    elif isinstance(obj, list):
        for item in obj:
            if isinstance(item, (dict, list)):
                lines.append(f"{pad}-")
                lines.extend(_to_yaml_lines(item, indent + 1))
            else:
                lines.append(f"{pad}- {item}")
    return lines


def save_yaml(cfg, path):
    """Persist configuration dictionary cleanly to YAML format."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    header = [
        "# BRG (RRG_SMA) Reproducible Parameter Configuration",
        "# Generated automatically by backend.brg.config",
        "",
    ]
    with open(path, "w") as f:
        f.write("\n".join(header + _to_yaml_lines(cfg)) + "\n")


def _parse_scalar(val):
    s = val.strip()
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        return s[1:-1]
    if s.lower() == "true":
        return True
    if s.lower() == "false":
        return False
    if s.lower() == "null":
        return None
    try:
        return int(s) if "." not in s and "e" not in s.lower() else float(s)
    except ValueError:
        return s


def load_yaml(path):
    """Parse indentation-based YAML produced by `save_yaml` back into a dict."""
    if not os.path.exists(path):
        return copy.deepcopy(DEFAULT_CONFIG)
    root = {}
    stack = [(-1, root)]
    with open(path, "r") as f:
        for raw in f:
            line = raw.rstrip("\n")
            if not line.strip() or line.strip().startswith("#"):
                continue
            indent = len(line) - len(line.lstrip(" "))
            stripped = line.strip()
            if ":" not in stripped:
                continue
            k, v = stripped.split(":", 1)
            k = k.strip()
            v = v.strip()
            while stack and stack[-1][0] >= indent:
                stack.pop()
            parent = stack[-1][1]
            if v == "":
                child = {}
                parent[k] = child
                stack.append((indent, child))
            else:
                parent[k] = _parse_scalar(v)
    return root
