import json

from privacy_rights_ops_lab.cli import main
from privacy_rights_ops_lab.common import load_scenario
from privacy_rights_ops_lab.engine import evidence_record, search_plan


def test_demo_passes_and_prints_disclaimer(capsys):
    assert main(["demo"]) == 0
    out = capsys.readouterr().out
    assert "DEMO PASS" in out and "Not legal advice" in out and "not legal advice" in out
    assert "WORKFLOW GAPS" in out and "WORKFLOW SOUND" in out
    assert "lumen_downstream_gaps" in out and "DOWN-NO-FALLBACK" in out and "RESIDUE-FOUND" in out


def test_downstream_scenarios_are_bundled_and_run(capsys):
    assert main(["list"]) == 0
    out = capsys.readouterr().out
    assert "lumen_downstream_handled" in out and "lumen_downstream_gaps" in out
    assert main(["run", "lumen_downstream_gaps"]) == 0
    assert "DOWN-NO-RETRY" in capsys.readouterr().out


def test_run_json_and_out(tmp_path, capsys):
    assert main(["run", "lumen_baseline", "--json", "--out", str(tmp_path / "r.json")]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["assessment"]["verdict"] == "WORKFLOW GAPS"
    assert json.loads((tmp_path / "r.json").read_text())["scenario"] == "lumen_rights_desk_q4"


def test_clock_plan_record_classify_list_gates(tmp_path, capsys):
    assert main(["clock", "lumen_baseline", "R4"]) == 0
    assert json.loads(capsys.readouterr().out)["response"] == "2026-11-15"
    assert main(["plan", "lumen_baseline", "R1"]) == 0
    assert "ai_prompts" in capsys.readouterr().out
    assert main(["record", "lumen_remediated", "R3", "--out", str(tmp_path / "r3.md")]) == 0
    assert "Systems and vendors searched" in (tmp_path / "r3.md").read_text()
    assert main(["classify", "please delete my data"]) == 0
    assert capsys.readouterr().out.strip().endswith("delete")
    assert main(["list"]) == 0 and "lumen_remediated" in capsys.readouterr().out
    assert main(["gates"]) == 0 and "preferences" in capsys.readouterr().out


def test_errors_exit_2(capsys):
    assert main(["run", "missing"]) == 2
    assert main(["clock", "lumen_baseline", "R99"]) == 2
    assert main(["plan", "lumen_baseline", "R99"]) == 2
    assert "error:" in capsys.readouterr().err


def test_record_and_plan_helpers():
    sc = load_scenario("lumen_baseline")
    md = evidence_record(sc, "R1")
    assert "matrix (US-CA" in md and "Not legal advice" in md
    plan = search_plan(sc, "R2")
    assert plan["search_needed"] and len(plan["identifiers"]) == 3
