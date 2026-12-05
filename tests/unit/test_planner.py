from blackforge.core.planner import classify, decompose


def test_classifies_malware_as_reverse():
    assert classify("analyze this packed malware sample", "auto") == "reverse"


def test_explicit_kind_wins():
    assert classify("anything", "forensics") == "forensics"


def test_dag_is_acyclic_and_ordered():
    _, steps = decompose("audit source", "auto", "/tmp/x")
    for i, s in enumerate(steps):
        assert all(d < i for d in s.deps)


def test_every_step_has_target():
    _, steps = decompose("check deps", "deps", "/tmp/x")
    assert all(s.args["target"] == "/tmp/x" for s in steps)