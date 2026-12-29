"""
Group & Membership Definitions for BRG (RRG_SMA):
  1. Survivorship-free CRSP 49-Industry -> 11 GICS-style Sector mapping (1976-present)
  2. Live GICS sector normalization from ticker fundamentals/industry metadata
  3. 8 Custom Thematic Groups (multi-membership, flagged limited_history)
  4. 4 Size Buckets (Mega/Large, Mid, Small, Micro) + ADR/non-common heuristics
"""

import re

# Documented CRSP Fama-French 49-Industry -> 11 GICS-Style Sector Mapping (pre-1999 & full 50Y)
FF49_TO_GICS_SECTOR = {
    "Energy": ["Oil", "Coal"],
    "Materials": ["Chems", "Steel", "Gold", "Mines", "Paper", "Boxes", "BldMt"],
    "Industrials": ["Aero", "Ships", "Guns", "Mach", "ElcEq", "FabPr", "Cnstr", "Trans", "Other"],
    "Consumer Discretionary": ["Autos", "Toys", "Fun", "Books", "Clths", "Rtail", "Meals", "PerSv"],
    "Consumer Staples": ["Agric", "Food", "Soda", "Beer", "Smoke", "Hshld"],
    "Healthcare": ["Hlth", "MedEq", "Drugs"],
    "Financials": ["Banks", "Insur", "Fin"],
    "Information Technology": ["Hardw", "Softw", "Chips", "LabEq", "BusSv"],
    "Communication Services": ["Telcm"],
    "Utilities": ["Util"],
    "Real Estate": ["RlEst"],
    # Rubbr/Txtls/Whlsl mapped transparently into Materials/Discretionary/Industrials below:
}
FF49_TO_GICS_SECTOR["Materials"].extend(["Rubbr"])
FF49_TO_GICS_SECTOR["Consumer Discretionary"].extend(["Txtls"])
FF49_TO_GICS_SECTOR["Industrials"].extend(["Whlsl"])

GICS_SECTORS = list(FF49_TO_GICS_SECTOR.keys())

GICS_SECTOR_ETF = {
    "Information Technology": "XLK",
    "Financials": "XLF",
    "Energy": "XLE",
    "Healthcare": "XLV",
    "Industrials": "XLI",
    "Consumer Discretionary": "XLY",
    "Consumer Staples": "XLP",
    "Utilities": "XLU",
    "Materials": "XLB",
    "Real Estate": "XLRE",
    "Communication Services": "XLC",
}

YAHOO_TO_GICS = {
    "Technology": "Information Technology",
    "Information Technology": "Information Technology",
    "Healthcare": "Healthcare",
    "Health Care": "Healthcare",
    "Financial Services": "Financials",
    "Financials": "Financials",
    "Consumer Cyclical": "Consumer Discretionary",
    "Consumer Discretionary": "Consumer Discretionary",
    "Consumer Defensive": "Consumer Staples",
    "Consumer Staples": "Consumer Staples",
    "Industrials": "Industrials",
    "Energy": "Energy",
    "Basic Materials": "Materials",
    "Materials": "Materials",
    "Communication Services": "Communication Services",
    "Utilities": "Utilities",
    "Real Estate": "Real Estate",
}

# All 16 RRG Model Theme ETFs (from sector_data_api.py) + 4 Core Institutional Themes = 20 Theme ETFs
CUSTOM_THEMES = {
    "SMH · Semiconductors": {
        "etf": "SMH",
        "is_rrg_theme": True,
        "parent_sector": "Information Technology",
        "tickers": {
            "NVDA", "AVGO", "AMD", "TSM", "ASML", "KLAC", "LRCX", "AMAT", "MU",
            "QCOM", "TXN", "ADI", "MRVL", "ARM", "ON", "NXPI", "MPWR", "TER",
            "COHR", "ALAB", "CRDO", "SMTC", "SLAB", "INTC", "MCHP", "GFS",
        },
        "keywords": ["semiconductor"],
    },
    "IGV · Software": {
        "etf": "IGV",
        "is_rrg_theme": True,
        "parent_sector": "Information Technology",
        "tickers": {
            "MSFT", "ORCL", "CRM", "NOW", "ADBE", "INTU", "PANW", "CRWD", "SNPS",
            "CDNS", "PLTR", "DDOG", "SNOW", "FTNT", "ZS", "TEAM", "HUBS", "WDAY",
            "VEEV", "PTC", "APP", "DOCU", "MDB", "NET", "ANSS",
        },
        "keywords": ["software - application", "software - infrastructure", "cloud software"],
    },
    "IBB · Biotechnology": {
        "etf": "IBB",
        "is_rrg_theme": True,
        "parent_sector": "Healthcare",
        "tickers": {
            "AMGN", "GILD", "VRTX", "REGN", "BIIB", "MRNA", "ALNY", "ARGX",
            "INSM", "EXEL", "NBIX", "IONS", "SRPT", "PCVX", "RXRX", "BBIO",
            "KRYS", "RARE", "HALO", "UTHR", "ASND", "XENE", "VKTX", "BNTX", "MDGL",
        },
        "keywords": ["biotechnology"],
    },
    "KRE · Regional Banks": {
        "etf": "KRE",
        "is_rrg_theme": True,
        "parent_sector": "Financials",
        "tickers": {
            "MTB", "FITB", "HBAN", "KEY", "RF", "CFG", "ZION", "CMA", "EWBC",
            "WAL", "FHN", "BOKF", "SNV", "CBSH", "WTFC", "ONB", "FFIN", "UMBF",
            "GBCI", "VLY", "WBS", "BPOP", "COLB",
        },
        "keywords": ["banks - regional"],
    },
    "ITB · Homebuilders": {
        "etf": "ITB",
        "is_rrg_theme": True,
        "parent_sector": "Consumer Discretionary",
        "tickers": {
            "DHI", "LEN", "PHM", "NVR", "TOL", "KBH", "MTH", "TMHC", "CCS",
            "LGIH", "GRBK", "DFH", "SKY", "CVCO", "IBP", "BLD", "HD", "LOW",
            "FND", "TREX", "MAS", "SWK", "SHW",
        },
        "keywords": ["residential construction", "home improvement", "building products"],
    },
    "XRT · Retail": {
        "etf": "XRT",
        "is_rrg_theme": True,
        "parent_sector": "Consumer Discretionary",
        "tickers": {
            "WMT", "COST", "AMZN", "TGT", "TJX", "ROST", "BURL", "FIVE", "DG",
            "DLTR", "ULTA", "DECK", "LULU", "NKE", "ANF", "GAP", "AEO", "URBN",
            "BBY", "DKS", "KSS", "M", "WSM", "CHWY", "CVNA", "W",
        },
        "keywords": ["specialty retail", "apparel retail", "discount stores", "department stores", "internet retail"],
    },
    "ICLN · Clean Energy": {
        "etf": "ICLN",
        "is_rrg_theme": True,
        "parent_sector": "Utilities",
        "tickers": {
            "FSLR", "ENPH", "SEDG", "RUN", "NEE", "AES", "CWEN", "BEP", "PLUG",
            "BE", "FLNC", "NXT", "ARRY", "SHLS", "CSIQ", "ORA", "GEV", "CEG",
        },
        "keywords": ["utilities - renewable", "solar", "clean energy"],
    },
    "ARKK · Innovation": {
        "etf": "ARKK",
        "is_rrg_theme": True,
        "parent_sector": "Information Technology",
        "tickers": {
            "TSLA", "COIN", "ROKU", "XYZ", "SQ", "HOOD", "PLTR", "PATH", "RBLX",
            "U", "ZM", "DKNG", "CRSP", "NTLA", "BEAM", "TDOC", "SOFI", "JOBY",
            "RKLB", "ASTS", "TEM", "CRWD",
        },
        "keywords": ["artificial intelligence", "genomic", "fintech"],
    },
    "IYT · Transportation": {
        "etf": "IYT",
        "is_rrg_theme": True,
        "parent_sector": "Industrials",
        "tickers": {
            "UNP", "UPS", "FDX", "UBER", "CSX", "NSC", "ODFL", "JBHT", "XPO",
            "SAIA", "KNX", "CHRW", "EXPD", "LSTR", "KEX", "MATX", "CP", "CNI",
            "DAL", "UAL",
        },
        "keywords": ["railroads", "trucking", "integrated freight & logistics", "marine shipping"],
    },
    "JETS · Airlines": {
        "etf": "JETS",
        "is_rrg_theme": True,
        "parent_sector": "Industrials",
        "tickers": {
            "DAL", "UAL", "AAL", "LUV", "ALK", "JBLU", "ULCC", "ALGT", "SKYW",
            "SNCY", "RYAAY", "CPA", "SATS", "MMYT",
        },
        "keywords": ["airlines"],
    },
    "URNM · Uranium": {
        "etf": "URNM",
        "is_rrg_theme": True,
        "parent_sector": "Energy",
        "tickers": {
            "CCJ", "UEC", "NXE", "UUUU", "DNN", "URG", "LEU", "OKLO", "SMR",
            "BWXT", "LTBR", "CEG", "VST",
        },
        "keywords": ["uranium"],
    },
    "BOTZ · Robotics & AI": {
        "etf": "BOTZ",
        "is_rrg_theme": True,
        "parent_sector": "Information Technology",
        "tickers": {
            "NVDA", "ISRG", "SYM", "PATH", "SERV", "RR", "TER", "CGNX",
            "ROK", "HON", "EMR", "PLTR", "SOUN", "AI", "IRBT", "KTOS", "AVAV",
            "PTC", "TRMB",
        },
        "keywords": ["automation", "robotics", "medical instruments"],
    },
    "GDX · Gold Miners": {
        "etf": "GDX",
        "is_rrg_theme": True,
        "parent_sector": "Materials",
        "tickers": {
            "NEM", "AEM", "GOLD", "WPM", "FNV", "RGLD", "KGC", "AU", "GFI",
            "AGI", "HMY", "EGO", "BTG", "HL", "PAAS", "CDE", "SSRM", "IAG", "NGD", "OR",
        },
        "keywords": ["gold", "silver", "precious metals"],
    },
    "XME · Metals & Mining": {
        "etf": "XME",
        "is_rrg_theme": True,
        "parent_sector": "Materials",
        "tickers": {
            "FCX", "SCCO", "AA", "CENX", "NUE", "STLD", "RS", "CLF", "CMC",
            "ATI", "CRS", "MP", "LAC", "ALB", "SQM", "TECK", "VALE", "BHP",
            "RIO", "BTU", "AMR", "ARCH", "HCC",
        },
        "keywords": ["steel", "copper", "aluminum", "other industrial metals & mining", "thermal coal", "coking coal"],
    },
    "QTUM · Quantum": {
        "etf": "QTUM",
        "is_rrg_theme": True,
        "parent_sector": "Information Technology",
        "tickers": {
            "IONQ", "QBTS", "RGTI", "QUBT", "IBM", "GOOGL", "MSFT", "HON",
            "NVDA", "AMD", "ARQQ", "LAES", "TER", "KLAC", "SNPS", "COHR",
        },
        "keywords": ["quantum", "semiconductor equipment"],
    },
    "TAN · Solar": {
        "etf": "TAN",
        "is_rrg_theme": True,
        "parent_sector": "Utilities",
        "tickers": {
            "FSLR", "ENPH", "SEDG", "RUN", "NXT", "ARRY", "SHLS", "CSIQ",
            "DQ", "JKS", "MAXN",
        },
        "keywords": ["solar"],
    },
    "ITA · Defense & Aero": {
        "etf": "ITA",
        "is_rrg_theme": False,
        "parent_sector": "Industrials",
        "tickers": {
            "LMT", "RTX", "NOC", "GD", "LHX", "TDG", "HWM", "KTOS", "AVAV",
            "RKLB", "ACHR", "JOBY", "PLTR", "HEI", "AXON", "DRS", "LDOS",
            "CACI", "BAH", "SAIC", "TXT", "BA", "GE",
        },
        "keywords": ["aerospace & defense"],
    },
    "HACK · Cybersecurity": {
        "etf": "HACK",
        "is_rrg_theme": False,
        "parent_sector": "Information Technology",
        "tickers": {
            "CRWD", "PANW", "FTNT", "ZS", "S", "OKTA", "CYBR", "TENB", "RPD",
            "VRNS", "QLYS", "SAIL", "CHKP", "GEN", "BB", "NTSK", "AKAM", "FFIV",
        },
        "keywords": ["cybersecurity", "security software"],
    },
    "WGMI · Crypto Miners": {
        "etf": "WGMI",
        "is_rrg_theme": False,
        "parent_sector": "Financials",
        "tickers": {
            "COIN", "MSTR", "MARA", "RIOT", "CLSK", "IREN", "CIFR", "WULF",
            "BTDR", "HUT", "BITF", "CORZ", "BTBT", "HOOD", "HIVE",
        },
        "keywords": ["crypto", "bitcoin", "blockchain"],
    },
    "NLR · Nuclear & Power": {
        "etf": "NLR",
        "is_rrg_theme": False,
        "parent_sector": "Utilities",
        "tickers": {
            "CEG", "VST", "NRG", "TLN", "CCJ", "UEC", "NXE", "OKLO", "SMR",
            "BWXT", "LEU", "GEV", "ETN", "PWR", "EME", "FIX", "NEE", "EXC",
            "SO", "DUK", "AEP", "ETR", "MIR",
        },
        "keywords": ["utilities - independent power", "electrical equipment & parts", "nuclear"],
    },
}

ALL_THEME_EXPLICIT_TICKERS = sorted({t for spec in CUSTOM_THEMES.values() for t in spec["tickers"]})

SIZE_BUCKETS = [
    ("Mega / Large ($10B+)", 10e9, 1e18),
    ("Mid Cap ($2B-$10B)", 2e9, 10e9),
    ("Small Cap ($300M-$2B)", 300e6, 2e9),
    ("Micro Cap (<$300M)", 0.0, 300e6),
]

NON_COMMON_NAME_RE = re.compile(
    r"\b(etf|etn|trust|fund|index|proshares|ishares|vanguard|spdr|invesco|"
    r"direxion|graniteshares|yieldmax|2x|3x|ultra|short|inverse|warrant|"
    r"rights|unit|units|preferred|pfd|acquisition corp|spac)\b",
    re.I,
)

ADR_NAME_RE = re.compile(
    r"\b(adr|ads|american depositary|sponsored adr|plc|n\.v\.|s\.a\.|ag|se|nv)\b",
    re.I,
)

KNOWN_ADRS = {
    "TSM", "ASML", "NVO", "AZN", "SAP", "SHEL", "TTE", "BP", "RIO", "BHP",
    "VALE", "BABA", "JD", "PDD", "BIDU", "NTES", "TCEHY", "SONY", "TM", "HMC",
    "ARM", "MELI", "NU", "GRAB", "SE", "SHOP", "RY", "TD", "BMO", "BNS", "CM",
    "CNQ", "SU", "ENB", "SPOT", "ARGX", "BNTX", "GSK", "SNY", "NVS", "UL", "DEO",
}


def classify_common_stock(ticker, meta, exclude_adr=True):
    """
    Filter out ETFs, ETNs, funds, warrants, units, rights, preferreds,
    and optionally ADRs based on ticker/name/metadata heuristics.
    """
    if not meta or not isinstance(meta, dict):
        return False
    if meta.get("is_etf"):
        return False
    sym = str(ticker or "").upper().strip()
    if not sym or not re.match(r"^[A-Z]{1,5}$", sym):
        return False
    # Warrant / unit / right / preferred suffix checks for 5-letter NASDAQ or punctuation
    if len(sym) == 5 and sym.endswith(("W", "R", "U", "P", "Q")):
        return False
    name = str(meta.get("name") or "")
    if NON_COMMON_NAME_RE.search(name):
        return False
    if exclude_adr:
        if sym in KNOWN_ADRS or ADR_NAME_RE.search(name):
            return False
    return True


def assign_constituent_groups(market_cap_cache, exclude_adr=True):
    """
    Build clean membership dictionaries:
      - sector_members: {gics_sector: set(tickers)}
      - theme_members: {theme_name: set(tickers)} (overlapping allowed)
      - size_members: {size_bucket: set(tickers)}
      - ticker_meta: {ticker: {name, sector, industry, market_cap, themes, size_bucket}}
    """
    sector_members = {s: set() for s in GICS_SECTORS}
    theme_members = {t: set() for t in CUSTOM_THEMES}
    size_members = {b[0]: set() for b in SIZE_BUCKETS}
    ticker_meta = {}

    # Track explicit theme tickers that have market_cap metadata
    for sym, raw in (market_cap_cache or {}).items():
        s_up = str(sym or "").upper().strip()
        if not classify_common_stock(s_up, raw, exclude_adr=exclude_adr):
            continue
        raw_sec = str(raw.get("sector") or "").strip()
        gics = YAHOO_TO_GICS.get(raw_sec)
        if not gics:
            continue

        mcap = float(raw.get("market_cap") or 0.0)
        industry = str(raw.get("industry") or "")
        name = str(raw.get("name") or s_up)

        size_lbl = SIZE_BUCKETS[-1][0]
        for lbl, lo, hi in SIZE_BUCKETS:
            if lo <= mcap < hi:
                size_lbl = lbl
                break

        matched_themes = []
        ind_low = industry.lower()
        for t_name, spec in CUSTOM_THEMES.items():
            if s_up in spec["tickers"] or any(kw in ind_low for kw in spec["keywords"]):
                matched_themes.append(t_name)
                theme_members[t_name].add(s_up)

        sector_members[gics].add(s_up)
        size_members[size_lbl].add(s_up)
        ticker_meta[s_up] = {
            "ticker": s_up,
            "name": name,
            "sector": gics,
            "industry": industry,
            "market_cap": mcap,
            "themes": matched_themes,
            "size_bucket": size_lbl,
        }

    # Ensure explicit theme ETF pure-play basket tickers (even if absent from market_cap_cache or ADR)
    # are still tracked inside their respective Theme ETF breadth calculation cleanly
    for t_name, spec in CUSTOM_THEMES.items():
        for sym in spec["tickers"]:
            s_up = sym.upper()
            theme_members[t_name].add(s_up)
            if s_up not in ticker_meta:
                raw_mc = (market_cap_cache or {}).get(s_up, {})
                ticker_meta[s_up] = {
                    "ticker": s_up,
                    "name": str(raw_mc.get("name") or s_up),
                    "sector": spec["parent_sector"],
                    "industry": str(raw_mc.get("industry") or t_name),
                    "market_cap": float(raw_mc.get("market_cap") or 2e9),
                    "themes": [t_name],
                    "size_bucket": "Mid Cap ($2B-$10B)",
                    "theme_only": True,
                }
            elif t_name not in ticker_meta[s_up]["themes"]:
                ticker_meta[s_up]["themes"].append(t_name)

    # Backfill non-ETF stocks missing/corrupted in market_cap_cache.json from internal sector maps
    _etf_to_gics = {
        "XLK": "Information Technology",
        "XLF": "Financials",
        "XLE": "Energy",
        "XLV": "Healthcare",
        "XLI": "Industrials",
        "XLY": "Consumer Discretionary",
        "XLP": "Consumer Staples",
        "XLU": "Utilities",
        "XLB": "Materials",
        "XLRE": "Real Estate",
        "XLC": "Communication Services",
    }
    _skip_etfs = set(_etf_to_gics.keys())
    try:
        from ..options_upgrade_engine import KNOWN_INDEX_ETFS as _KNOWN_ETFS
        _skip_etfs |= {str(x).upper().strip() for x in _KNOWN_ETFS}
    except Exception:
        pass
    try:
        from ..options_terminal_engine import ETF_TICKERS as _TERM_ETFS
        _skip_etfs |= {str(x).upper().strip() for x in _TERM_ETFS}
    except Exception:
        pass

    _backfill_maps = []
    try:
        from ..stage_canslim_engine import TICKER_SECTOR_MAP as _SC_MAP
        _backfill_maps.append(_SC_MAP)
    except Exception:
        pass
    try:
        from ..seasonality_engine import SECTOR_MAP as _SEAS_MAP
        _backfill_maps.append(_SEAS_MAP)
    except Exception:
        pass

    for _bmap in _backfill_maps:
        for _tk, _val in (_bmap or {}).items():
            s_up = str(_tk or "").upper().strip()
            if not s_up or s_up in ticker_meta or s_up in _skip_etfs:
                continue
            if not re.match(r"^[A-Z]{1,5}(?:[.-][A-Z])?$", s_up):
                continue
            raw_mc = (market_cap_cache or {}).get(s_up) or {}
            # Skip only genuine named ETFs (NOT failed empty cache entries with name=="" & market_cap==0)
            if raw_mc.get("is_etf") and str(raw_mc.get("name") or "").strip():
                continue
            v_str = str(_val or "").strip()
            gics = _etf_to_gics.get(v_str.upper()) or YAHOO_TO_GICS.get(v_str)
            if not gics or gics not in sector_members:
                continue
            mcap = float(raw_mc.get("market_cap") or 0.0)
            if mcap <= 0:
                mcap = 3e9
            industry = str(raw_mc.get("industry") or "")
            name = str(raw_mc.get("name") or s_up)
            size_lbl = "Mid Cap ($2B-$10B)"
            for lbl, lo, hi in SIZE_BUCKETS:
                if lo <= mcap < hi:
                    size_lbl = lbl
                    break
            matched_themes = []
            ind_low = industry.lower()
            for t_name, spec in CUSTOM_THEMES.items():
                if s_up in spec["tickers"] or (ind_low and any(kw in ind_low for kw in spec["keywords"])):
                    matched_themes.append(t_name)
                    theme_members[t_name].add(s_up)
            sector_members[gics].add(s_up)
            size_members[size_lbl].add(s_up)
            ticker_meta[s_up] = {
                "ticker": s_up,
                "name": name,
                "sector": gics,
                "industry": industry or gics,
                "market_cap": mcap,
                "themes": matched_themes,
                "size_bucket": size_lbl,
            }

    return {
        "sector_members": sector_members,
        "theme_members": theme_members,
        "size_members": size_members,
        "ticker_meta": ticker_meta,
    }
