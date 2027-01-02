from transactiq import first_start


def test_only_missing_steps_run(tmp_path, monkeypatch):
    ran = []
    monkeypatch.setattr(first_start, "DATA", tmp_path / "data")
    monkeypatch.setattr(first_start, "MODEL_DIR", tmp_path / "models")
    for module in ("generate", "train", "load_data"):
        step = getattr(first_start, module)
        monkeypatch.setattr(step, "main", lambda args, name=module: ran.append(name))

    first_start.main()
    assert ran == ["generate", "train", "load_data"]

    for file in ("data/labels.csv", "models/about.json"):
        (tmp_path / file).parent.mkdir()
        (tmp_path / file).touch()
    ran.clear()
    first_start.main()
    assert ran == ["load_data"]
