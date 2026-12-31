"""Annual BSR credit by state, bank group and occupation (Phase 2 E, route 1).

RBI's district tables have no split by bank group (docs/00_rbi_audit.md, section 2). The
annual BSR volumes do have one table with the bank group and the state together: "State and
bank group-wise classification of outstanding credit according to occupation", Table 5.6 to
2018 and Table 3.6 from 2019. Like the district table (Table 5.9 / 3.9, cri.ingest.rbi_annual)
it counts credit by place of utilisation, and it has the same top-level occupations, so the
two can be combined state by state (cri.exposure.bank_group).

One layout from March 2017 (Vol 46) to March 2026: one sheet, region, state and occupation
columns (filled on a state's first row only), then three columns per bank group (accounts,
credit limit, amount outstanding). Bank groups change once:

- March 2017: State Bank of India and its associates, nationalised banks, foreign banks,
  regional rural banks, private sector banks. The first two are added into `public`, since
  the associates merged into SBI in April 2017. There is no small finance bank column: those
  banks began to open in 2016-17 and are inside another group or not covered.
- March 2018 onwards: public sector, private sector, foreign, regional rural and small
  finance banks.

Earlier volumes have the table too (Table 5.6, 2002 to 2016), with more bank groups (old and
new private banks, other public sector banks); they are not read yet.

Output, data/interim/rbi_state_bank_group.parquet: `quarter_end, rbi_state, occupation,
bank_group, amount_cr`, with bank groups public, private, foreign, rrb, sfb and all (RBI's
own all-banks column), and occupations as in cri.ingest.rbi_annual plus `total`.

    python -m cri.ingest.rbi_bank_group
"""

from __future__ import annotations

import argparse
import logging
import re
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from cri import config
from cri.ingest.rbi_annual import number, occupation, read_book, state_name, text, year_of
from cri.ingest.rbi_bsr import detect_unit, to_crore

log = logging.getLogger(__name__)

INTERIM_FILE = "rbi_state_bank_group.parquet"
COLUMNS = ["quarter_end", "rbi_state", "occupation", "bank_group", "amount_cr"]
TABLE_FILE = re.compile(r"^table[\s_]*(no\.?)?[\s_.]*(5[._]0?6|3[._]6)(?![0-9])", re.I)
FIRST_YEAR = 2017

# Header text of a bank-group column -> the bank group it counts towards
GROUPS = [
    (re.compile(r"STATE BANK OF INDIA", re.I), "public"),
    (re.compile(r"NATIONALI[SZ]ED", re.I), "public"),
    (re.compile(r"PUBLIC SECTOR", re.I), "public"),
    (re.compile(r"PRIVATE SECTOR", re.I), "private"),
    (re.compile(r"FOREIGN", re.I), "foreign"),
    (re.compile(r"REGIONAL RURAL", re.I), "rrb"),
    (re.compile(r"SMALL FINANCE", re.I), "sfb"),
    (re.compile(r"ALL SCHEDULED", re.I), "all"),
]
BANK_GROUPS = ["public", "private", "foreign", "rrb", "sfb"]


def group_of(header: str) -> str | None:
    for pat, name in GROUPS:
        if pat.search(header):
            return name
    return None


def _header(d: pd.DataFrame) -> tuple[int, int, int]:
    """(header row, state column, occupation column): the row whose cells read STATE and
    OCCUPATION."""
    for i in range(min(15, len(d))):
        cells = [text(v).upper() for v in d.iloc[i]]
        if "OCCUPATION" in cells and "STATE" in cells:
            return i, cells.index("STATE"), cells.index("OCCUPATION")
    raise ValueError("no header row with STATE and OCCUPATION")


def amount_columns(d: pd.DataFrame, row: int) -> dict[int, str]:
    """Column index of each bank group's amount outstanding. A group's name heads the first
    of its three columns; its amount is the first column from there whose sub-header (the
    next row) reads 'Amount'."""
    head = [text(v) for v in d.iloc[row]]
    sub = [text(v).lower() for v in d.iloc[row + 1]]
    starts = [(j, group_of(h)) for j, h in enumerate(head) if h and group_of(h)]
    out = {}
    for k, (j, g) in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else len(head)
        amt = [c for c in range(j, end) if sub[c].startswith("amount")]
        if not amt:
            raise ValueError(f"no amount column under {head[j]!r}")
        out[amt[0]] = g
    unknown = [h for h in head if h and h.upper() not in {"REGION", "STATE", "OCCUPATION"}
               and not group_of(h) and not h.upper().startswith("TABLE")]
    if unknown:
        raise ValueError(f"unknown bank-group headers {unknown}")
    return out


def parse(sheets: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Long rows (rbi_state, occupation, bank_group, amount) in the table's own unit."""
    d = next(iter(sheets.values()))
    row, sc, oc = _header(d)
    cols = amount_columns(d, row)
    body = d.iloc[row + 2:]
    state = body.iloc[:, sc].map(text).replace("", np.nan).ffill()
    occ = body.iloc[:, oc].map(lambda v: occupation(text(v)))
    keep = occ.notna() & state.notna()
    parts = []
    for c, g in cols.items():
        parts.append(pd.DataFrame({"rbi_state": state[keep].map(state_name),
                                   "occupation": occ[keep], "bank_group": g,
                                   "amount": body.loc[keep].iloc[:, c].map(number)}))
    out = pd.concat(parts, ignore_index=True)
    out["amount"] = out.amount.fillna(0.0)  # "-" is RBI's nil
    out = out.groupby(["rbi_state", "occupation", "bank_group"], as_index=False,
                      sort=False).amount.sum()
    return out[~out.rbi_state.str.contains("REGION|ALL[- ]INDIA", regex=True)]


def read_table(data: bytes, suffix: str, states: dict[str, str],
               first_year: int = FIRST_YEAR) -> pd.DataFrame | None:
    """One volume's table in rupees crore; None for a year before `first_year` (an older
    layout)."""
    sheets = read_book(data, suffix)
    year = year_of(sheets)
    if year < first_year:
        return None
    texts = [text(v) for d in sheets.values() for v in d.iloc[:12].to_numpy().ravel()]
    unit = detect_unit(texts)
    df = parse(sheets)
    df["rbi_state"] = df.rbi_state.replace(states)
    df["amount_cr"] = to_crore(df.pop("amount"), unit) if unit else df.pop("amount")
    df["quarter_end"] = pd.Timestamp(year=year, month=3, day=31)
    df.attrs["unit"] = unit
    return df[COLUMNS]


def find_tables(folder: Path) -> list[tuple[str, str, bytes]]:
    """(source, suffix, bytes) of the state-bank group-occupation table in each volume
    from March 2017, and in loose table folders (`2026_tables/`)."""
    out = []
    for z in sorted(folder.glob("bsr_vol*.zip")):
        with zipfile.ZipFile(z) as zf:
            for n in zf.namelist():
                name = Path(n).name
                if Path(n).suffix.lower() in {".xls", ".xlsx"} and TABLE_FILE.match(name) \
                        and "district" not in name.lower():
                    out.append((f"{z.name}:{n}", Path(n).suffix.lower(), zf.read(n)))
    for f in sorted(folder.glob("*/*.xls*")):
        name = f.name.replace("Table_No_", "Table No ")
        if TABLE_FILE.match(name) and "bank group" in name.lower().replace("_", " "):
            out.append((str(f.relative_to(folder)), f.suffix.lower(), f.read_bytes()))
    return out


def fix_units(df: pd.DataFrame, district: pd.DataFrame) -> pd.DataFrame:
    """Years whose title gives no unit: scale to the all-India total of the district table
    (cri.ingest.rbi_annual, rupees crore) by the power of ten nearest to the ratio."""
    out = []
    ref = district[district.occupation == "total"].groupby("quarter_end").amount_cr.sum()
    for q, g in df.groupby("quarter_end"):
        tot = g[(g.bank_group == "all") & (g.occupation == "total")].amount_cr.sum()
        if q in ref.index and tot > 0:
            k = 10.0 ** round(np.log10(ref[q] / tot))
            if k != 1.0:
                log.info("%s: scaled by %g to rupees crore", q.date(), k)
                g = g.assign(amount_cr=g.amount_cr * k)
        out.append(g)
    return pd.concat(out, ignore_index=True)


def check(df: pd.DataFrame, tolerance: float = 0.01) -> pd.DataFrame:
    """The bank groups must add up to RBI's all-banks column per state and occupation; returns
    the rows that do not (within `tolerance` of the total, or 1 crore)."""
    w = df.pivot_table(index=["quarter_end", "rbi_state", "occupation"], columns="bank_group",
                       values="amount_cr", aggfunc="sum", fill_value=0.0)
    parts = w[[g for g in BANK_GROUPS if g in w.columns]].sum(axis=1)
    gap = (parts - w["all"]).abs()
    bad = (gap > np.maximum(tolerance * w["all"].abs(), 1.0)).to_numpy()
    return w.loc[bad].assign(sum_groups=parts[bad])


def read_folder(folder: Path) -> pd.DataFrame:
    states = config.load("rbi_annual").get("states", {}) or {}
    frames = []
    for src, suffix, data in find_tables(folder):
        df = read_table(data, suffix, states)
        if df is None:
            continue
        log.info("%s: March %d, %d rows", src, df.quarter_end.iloc[0].year, len(df))
        frames.append(df)
    if not frames:
        raise FileNotFoundError(f"no state-bank group-occupation tables in {folder}")
    df = pd.concat(frames, ignore_index=True)
    dup = df.duplicated(["quarter_end", "rbi_state", "occupation", "bank_group"])
    if dup.any():
        raise ValueError(f"repeated rows, e.g. {df[dup].head(3).to_dict('records')}")
    return df


def interim_path() -> Path:
    return config.path("interim") / INTERIM_FILE


def build(folder: Path | None = None, out: Path | None = None) -> Path:
    folder = folder or config.path("raw") / "rbi" / "annual_bsr"
    out = out or interim_path()
    df = read_folder(folder)
    district = config.path("interim") / "rbi_annual_occupation.parquet"
    if district.exists():
        df = fix_units(df, pd.read_parquet(district))
    bad = check(df)
    if len(bad):
        raise ValueError(f"bank groups do not add up to all banks in {len(bad)} rows:\n"
                         f"{bad.head(10)}")
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out, index=False)
    log.info("state x bank group: %d rows, %d years; written to %s", len(df),
             df.quarter_end.nunique(), out)
    return out


def main(argv: list[str] | None = None) -> None:
    argparse.ArgumentParser(description=__doc__,
                            formatter_class=argparse.RawDescriptionHelpFormatter).parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    print(build())


if __name__ == "__main__":
    main()
