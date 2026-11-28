from privacy_rights_ops_lab import STATUS, __version__


def test_scaffold_import():
    assert __version__ == "0.0.1"
    assert STATUS == "scaffold only"
