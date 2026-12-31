"""Annual BSR credit by state and bank group (cri.ingest.rbi_bank_group), on a small
synthetic sheet in the table's layout."""

import io

import pandas as pd
import pytest

from cri.ingest.rbi_bank_group import check, fix_units, group_of, read_table

Q = pd.Timestamp("2026-03-31")


def _book(groups=("PUBLIC SECTOR BANKS", "PRIVATE SECTOR BANKS",
                  "ALL SCHEDULED COMMERCIAL BANKS"), unit="( Amount in ₹ Crores)") -> bytes:
    rows = [[None, "TABLE NO 3.6 - STATE AND BANK GROUP-WISE CLASSIFICATION OF OUTSTANDING "
             "CREDIT ACCORDING TO OCCUPATION MARCH-2026"], [None, unit],
            [None, "REGION", "STATE", "OCCUPATION"], [None, None, None, None]]
    for g in groups:
        rows[2] += [g, None, None]
        rows[3] += ["No. of Accounts", "Credit Limit", "Amount Outstanding"]
    body = [("NORTHERN REGION", "HARYANA", "I. AGRICULTURE", [10, 5]),
            (None, None, "   1. Direct Finance", [9, 4]),
            (None, None, "V. PERSONAL LOANS", [20, "-"]),
            (None, None, "TOTAL BANK CREDIT", [30, 5]),
            (None, "Chattisgarh", "I. AGRICULTURE", [1, 1]),
            (None, None, "TOTAL BANK CREDIT", [1, 1])]
    for region, state, occ, vals in body:
        r = [None, region, state, occ]
        nums = [0 if v == "-" else v for v in vals]
        for v in [*vals, sum(nums)]:
            r += [1, 2, v]
        rows.append(r)
    width = max(len(r) for r in rows)
    rows = [r + [None] * (width - len(r)) for r in rows]
    buf = io.BytesIO()
    pd.DataFrame(rows).to_excel(buf, header=False, index=False)
    return buf.getvalue()


def test_group_names():
    assert group_of("STATE BANK OF INDIA AND ITS ASSOCIATES") == "public"
    assert group_of("NATIONALISED BANKS") == "public"
    assert group_of("SMALL FINANCE BANKS") == "sfb"
    assert group_of("REGIONAL RURAL BANKS") == "rrb"
    assert group_of("OCCUPATION") is None


def test_read_table_long_rows():
    df = read_table(_book(), ".xlsx", {"CHATTISGARH": "CHHATTISGARH"})
    assert set(df.quarter_end) == {Q}
    h = df[df.rbi_state == "HARYANA"].set_index(["occupation", "bank_group"]).amount_cr
    assert h[("agriculture", "public")] == 10 and h[("personal", "private")] == 0  # "-" is nil
    assert h[("total", "all")] == 35
    assert ("agriculture", "public") in h.index and len(h) == 9  # sub-items are skipped
    assert "CHHATTISGARH" in set(df.rbi_state)
    assert check(df).empty


def test_check_flags_groups_that_do_not_add_up():
    df = read_table(_book(), ".xlsx", {})
    bad = df.copy()
    bad.loc[(bad.bank_group == "all") & (bad.occupation == "total")
            & (bad.rbi_state == "HARYANA"), "amount_cr"] = 50
    assert len(check(bad)) == 1


def test_unknown_group_is_an_error():
    with pytest.raises(ValueError, match="unknown bank-group"):
        read_table(_book(groups=("PUBLIC SECTOR BANKS", "PAYMENTS BANKS",
                                 "ALL SCHEDULED COMMERCIAL BANKS")), ".xlsx", {})


def test_fix_units_scales_to_the_district_table():
    df = read_table(_book(unit=""), ".xlsx", {})          # no unit in the title
    district = pd.DataFrame({"quarter_end": Q, "occupation": "total",
                             "amount_cr": [3.7]})        # 37 in the table is 3.7 crore
    out = fix_units(df, district)
    assert out[(out.bank_group == "all") & (out.occupation == "total")].amount_cr.sum() \
        == pytest.approx(3.7)
