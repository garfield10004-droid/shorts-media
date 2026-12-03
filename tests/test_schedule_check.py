import pytest
from pipeline import schedule_check as sc


def test_parse_cron_converts_utc_to_kst():
    s = sc.parse_cron("0 3 * * *", "daily")
    assert s.minute == 12 * 60 and s.days == frozenset(range(7))


def test_parse_cron_weekdays_mapped():
    s = sc.parse_cron("0 1 * * 1,3,5", "blog")
    assert s.minute == 600 and s.days == frozenset({0, 2, 4})


def test_parse_cron_midnight_shift():
    s = sc.parse_cron("30 23 * * 1", "x")
    assert s.minute == 8 * 60 + 30 and s.days == frozenset({1})


def test_parse_cron_unsupported_raises():
    with pytest.raises(ValueError) as e:
        sc.parse_cron("*/15 * * * *", "weird")
    assert "weird" in str(e.value) and "*/15" in str(e.value)


def _slot(name, hhmm, days=range(7)):
    h, m = map(int, hhmm.split(":"))
    return sc.Slot(name, h * 60 + m, frozenset(days))


def test_find_conflicts_detects_close_slots():
    c = sc.find_conflicts([_slot("a", "12:00"), _slot("b", "12:30")])
    assert len(c) == 1 and c[0][2] == 30


def test_find_conflicts_ok_at_exact_gap():
    assert sc.find_conflicts([_slot("a", "12:00"), _slot("b", "13:00")]) == []


def test_find_conflicts_week_wrap():
    c = sc.find_conflicts([_slot("a", "23:30", {6}), _slot("b", "00:10", {0})])
    assert len(c) == 1 and c[0][2] == 40


def test_find_conflicts_same_slot_not_self_conflict():
    assert sc.find_conflicts([_slot("a", "12:00")]) == []


def test_suggest_avoids_existing():
    slots = [_slot("a", "12:00"), _slot("b", "18:00")]
    first = sc.suggest(slots)[0]
    h, m = map(int, first.split(":"))
    t = h * 60 + m
    assert abs(t - 720) >= 120 and abs(t - 1080) >= 120


import json


def _wf(d, name, crons):
    lines = "on:\n  schedule:\n" + "".join(f'    - cron: "{c}"\n' for c in crons)
    (d / f"{name}.yml").write_text(lines)


def _reg(p, entries):
    p.write_text(json.dumps({"min_gap_minutes": 60, "entries": entries}))
    return str(p)


def test_load_workflow_slots_reads_all_crons(tmp_path):
    _wf(tmp_path, "daily", ["0 3 * * *", "0 9 * * *"])
    slots = sc.load_workflow_slots(str(tmp_path))
    assert len(slots) == 2 and {s.name for s in slots} == {"daily#1", "daily#2"}


def test_collect_excludes_non_upload_workflow(tmp_path):
    _wf(tmp_path, "check-tokens", ["30 23 * * *"])
    _wf(tmp_path, "daily", ["0 3 * * *"])
    reg = {"entries": [{"name": "check-tokens", "uploads": False}]}
    slots, warns = sc.collect_slots(str(tmp_path), reg)
    assert [s.name for s in slots] == ["daily"] and warns == []


def test_null_time_gives_warning_not_crash(tmp_path):
    reg = {"entries": [{"name": "pc", "days": "*", "time_kst": None}]}
    slots, warns = sc.collect_slots(str(tmp_path), reg)
    assert slots == [] and len(warns) == 1


def test_external_entry_becomes_slot(tmp_path):
    reg = {"entries": [{"name": "pc", "days": [0, 2], "time_kst": "09:30"}]}
    slots, _ = sc.collect_slots(str(tmp_path), reg)
    assert slots == [sc.Slot("pc", 570, frozenset({0, 2}))]


def test_main_returns_1_on_conflict(tmp_path, capsys):
    _wf(tmp_path, "a", ["0 3 * * *"])
    reg = _reg(tmp_path / "r.json", [{"name": "pc", "days": "*", "time_kst": "12:20"}])
    assert sc.main(["--workflows", str(tmp_path), "--registry", reg]) == 1
    assert "pc" in capsys.readouterr().out


def test_main_returns_0_when_clear(tmp_path):
    _wf(tmp_path, "a", ["0 3 * * *"])
    reg = _reg(tmp_path / "r.json", [])
    assert sc.main(["--workflows", str(tmp_path), "--registry", reg]) == 0


def test_main_suggest_prints_times(tmp_path, capsys):
    _wf(tmp_path, "a", ["0 3 * * *"])
    reg = _reg(tmp_path / "r.json", [])
    assert sc.main(["--workflows", str(tmp_path), "--registry", reg, "--suggest"]) == 0
    assert ":" in capsys.readouterr().out


def test_load_registry_bad_json_exits(tmp_path):
    p = tmp_path / "r.json"
    p.write_text("{oops")
    with pytest.raises(SystemExit):
        sc.load_registry(str(p))
    with pytest.raises(SystemExit):
        sc.load_registry(str(tmp_path / "missing.json"))


def test_repo_schedule_has_no_conflicts():
    assert sc.main([]) == 0
