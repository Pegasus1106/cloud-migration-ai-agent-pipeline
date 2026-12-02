"""Transfer-time model and cost totals after a reviewer excludes servers (Milestone 2 failure 5.1)."""

import json

import pandas as pd
import pytest

from p1.core.transfer import LinkModel, estimate
from p1.core.validation import validate_plan
from p1.state import RunConfig
from p1.supervisor import RunOptions, Supervisor

from conftest import ROOT, make_server


def test_link_throughput_and_hours_without_a_cap():
    link = LinkModel(bandwidth_mbps=1000, efficiency=0.8, window_hours=48)
    assert link.gb_per_hour == pytest.approx(360.0)          # 800 Mbps = 100 MB/s = 360 GB/h
    assert link.hours_for(3000) == pytest.approx(3000 / 360)
    assert link.hours_for(0) == 0
    assert link.capacity_gb(48) == pytest.approx(17_280)


def test_daily_cap_waits_for_the_next_day():
    link = LinkModel(bandwidth_mbps=1000, efficiency=0.8, daily_cap_gb=2000, window_hours=48)
    assert link.hours_for(1500) == pytest.approx(1500 / 360)            # within one day's quota
    assert link.hours_for(3000) == pytest.approx(24 + 1000 / 360)       # day 1 quota, then 1,000 GB on day 2
    assert link.hours_for(4000) == pytest.approx(24 + 2000 / 360)       # ends when day 2's quota is moved
    assert link.capacity_gb(48) == pytest.approx(4000)
    for gb in (500, 2000, 2500, 7000, 45_000):                          # capacity is the inverse of time
        assert link.capacity_gb(link.hours_for(gb)) == pytest.approx(gb)


def test_cap_above_link_throughput_has_no_effect():
    assert LinkModel(daily_cap_gb=100_000).hours_for(9000) == pytest.approx(LinkModel().hours_for(9000))


def test_estimate_flags_waves_that_miss_the_window_and_sizes_the_preseed():
    out = estimate({0: 1000.0, 1: 3000.0, 2: 45_000.0}, LinkModel())
    assert out["waves_over_window"] == [2]
    w2 = out["waves"][2]
    assert w2["hours"] == pytest.approx(125.0) and not w2["fits_window"]
    assert w2["preseed_gb"] == pytest.approx(45_000 - 17_280)
    assert out["longest_wave"] == 2 and out["preseed_gb_total"] == pytest.approx(27_720)


def test_invalid_link_settings_are_rejected():
    with pytest.raises(ValueError):
        LinkModel(efficiency=1.5)
    with pytest.raises(ValueError):
        LinkModel(daily_cap_gb=0)


def _plan(rows):
    df = pd.DataFrame(rows)
    return df, df[["Server_ID", "Transfer_GB", "Allocated_vCPU", "Allocated_RAM_GB"]]


def test_transfer_time_warnings_never_block_a_plan():
    plan, cleaned = _plan([make_server("A", gb=2000, Wave_ID=0), make_server("B", gb=1000, Wave_ID=1)])
    rep = validate_plan(plan, cleaned, [], 3000, link=LinkModel(bandwidth_mbps=100, efficiency=1.0, window_hours=24))
    assert rep["passed"]                                              # 100 Mbps = 45 GB/h
    warnings = [v for v in rep["violations"] if v["category"] == "transfer_time"]
    assert [v["id"] for v in warnings] == ["TIME:wave0"] and warnings[0]["severity"] == "warning"
    assert rep["metrics"]["waves_over_window"] == 1
    assert "transfer_time" not in validate_plan(plan, cleaned, [], 3000)["checks"]   # off unless a link is given


def test_validator_rejects_a_cost_summary_that_does_not_match_the_rows():
    row = make_server("A", Wave_ID=0, Target_Size="m5.2xlarge", AWS_Monthly_Cost=280.32, Current_Monthly_Cost=700.0)
    plan, cleaned = _plan([row])
    good = validate_plan(plan, cleaned, [], 3000, require_finops=True,
                         finops_summary={"total_aws_monthly": 280.32, "total_current_monthly": 700.0})
    assert good["passed"] and good["checks"]["finops"]["summary_matches_rows"]
    bad = validate_plan(plan, cleaned, [], 3000, require_finops=True,
                        finops_summary={"total_aws_monthly": 584.0, "total_current_monthly": 700.0})
    assert not bad["passed"] and "COST_SUMMARY" in {v["id"] for v in bad["violations"]}


def test_cost_totals_are_refreshed_after_a_reviewer_excludes_servers(tmp_path):
    """Milestone 2 replay: excluding SRV-014, SRV-031 and SRV-032 must drop their cost from every total."""
    sup = Supervisor(ROOT / "data" / "sample.csv", RunConfig(confirmed=True, confirmed_by="test"),
                     RunOptions(use_llm=False, use_neo4j=False, explain=False, review_mode="interactive",
                                out_dir=tmp_path), run_id="pytest-exclusion")
    list(sup.stream())
    full = dict(sup.state["finops"])
    decisions = {}
    for item in sup.interrupt_payload["items"]:
        if item["kind"] == "data_gap":
            decisions[item["id"]] = {"action": "exclude_server"}
        elif "approve_exception" in item["allowed_actions"]:
            decisions[item["id"]] = {"action": "approve_exception"}
        elif "acknowledge" in item["allowed_actions"]:
            decisions[item["id"]] = {"action": "acknowledge"}
    list(sup.resume(decisions))
    state = sup.state
    assert state["status"] == "ready_for_approval"
    assert sorted(state["excluded_ids"]) == ["SRV-014", "SRV-031", "SRV-032"]

    active = [s for s in state["servers"] if not s.get("Excluded")]
    f = state["finops"]
    assert f["total_aws_monthly"] == pytest.approx(round(sum(s["AWS_Monthly_Cost"] for s in active), 2))
    assert f["total_current_monthly"] == pytest.approx(round(sum(s["Current_Monthly_Cost"] for s in active), 2))
    assert f["total_aws_monthly"] < full["total_aws_monthly"] and f["servers_excluded"] == 3
    assert state["validation"]["checks"]["finops"]["summary_matches_rows"]

    # the exported summary and the active rows of plan.csv agree as well
    saved = json.loads((tmp_path / "finops_summary.json").read_text(encoding="utf-8"))
    plan = pd.read_csv(tmp_path / "plan.csv")
    rows = plan[plan["Excluded"] != True]  # noqa: E712 - column holds booleans
    assert saved["total_aws_monthly"] == pytest.approx(round(rows["AWS_Monthly_Cost"].sum(), 2))
    assert saved["total_current_monthly"] == pytest.approx(round(rows["Current_Monthly_Cost"].sum(), 2))
    assert json.loads((tmp_path / "wave_summary.json").read_text(encoding="utf-8"))["transfer_time"]["waves"]
