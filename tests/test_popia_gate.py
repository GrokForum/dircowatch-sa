import json

import pytest

import dw_common
import popia_gate


def edit(d, name, fn):
    p = d / name
    doc = json.loads(p.read_text(encoding="utf-8"))
    fn(doc)
    p.write_text(json.dumps(doc), encoding="utf-8")


def test_committed_data_passes():
    assert popia_gate.check_tree() == []


def test_missing_and_empty_dir(tmp_path):
    assert popia_gate.check_tree(tmp_path / "none")
    assert popia_gate.check_tree(tmp_path)


def test_missing_file(data_copy):
    (data_copy / "missions.json").unlink()
    assert any("missions.json missing" in f for f in popia_gate.check_tree(data_copy))


def test_unreviewed_file(data_copy):
    (data_copy / "extra.json").write_text("{}", encoding="utf-8")
    assert any("no reviewed rule" in f for f in popia_gate.check_tree(data_copy))


def test_invalid_json(data_copy):
    (data_copy / "leadership.json").write_text("{", encoding="utf-8")
    assert any("not valid JSON" in f for f in popia_gate.check_tree(data_copy))


def test_wrong_shape_fails_closed(data_copy):
    edit(data_copy, "sources.json", lambda d: d["sources"][0].update(id=["x"]))
    assert popia_gate.check_tree(data_copy)


@pytest.mark.parametrize("value", [
    "someone" + "@" + "example.org",
    "someone" + "&#64;" + "example.org",
    "0" + "82 123 4567",
    "+27 12 " + "351 1000",
    "+ 61 89 " + "321 0355",
    "8001015009" + "087",
    "Tel" + ": 123",
    "/" + "workspace/x",
])
def test_personal_info_is_caught(data_copy, value):
    edit(data_copy, "leadership.json", lambda d: d["people"][0].update(role=value))
    assert popia_gate.check_tree(data_copy)


def test_internal_name_is_caught(data_copy, monkeypatch):
    import hashlib
    monkeypatch.setattr(popia_gate, "load_banned_hashes", lambda: {hashlib.sha256(b"minister").hexdigest()})
    assert any("internal name" in f for f in popia_gate.check_tree(data_copy))


def test_banned_list_fails_closed(tmp_path):
    with pytest.raises(FileNotFoundError):
        dw_common.load_banned_hashes(tmp_path / "none")
    bad = tmp_path / "bad"
    bad.write_text("nothex\n", encoding="utf-8")
    with pytest.raises(ValueError):
        dw_common.load_banned_hashes(bad)


def test_unknown_source_id(data_copy):
    edit(data_copy, "leadership.json", lambda d: d.update(source_id="nope"))
    assert any("source_id" in f for f in popia_gate.check_tree(data_copy))


def test_privacy_rules_intact():
    assert popia_gate.check_privacy_rules() == []
    assert popia_gate.check_privacy_rules(dw_common.PRIVACY_RULES[:-1])
    altered = ("Changed.",) + dw_common.PRIVACY_RULES[1:]
    assert popia_gate.check_privacy_rules(altered)


def test_cli_exit_codes(data_copy, capsys):
    assert popia_gate.main(["x", str(data_copy)]) == 0
    (data_copy / "sources.json").unlink()
    assert popia_gate.main(["x", str(data_copy)]) == 1
