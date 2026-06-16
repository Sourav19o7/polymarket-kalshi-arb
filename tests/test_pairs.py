import textwrap

from arb.pairs import load_pairs


def test_load_pairs_parses_entries(tmp_path):
    p = tmp_path / "pairs.yaml"
    p.write_text(textwrap.dedent("""
        pairs:
          - label: "Trump wins 2024"
            poly_yes_token: "0xYES"
            poly_no_token: "0xNO"
            kalshi_ticker: "PRES-24-DT"
            resolution_notes: "Both resolve to AP call."
    """))
    pairs = load_pairs(str(p))
    assert len(pairs) == 1
    assert pairs[0].label == "Trump wins 2024"
    assert pairs[0].kalshi_ticker == "PRES-24-DT"
    assert pairs[0].resolution_notes.startswith("Both resolve")


def test_load_pairs_missing_required_field_raises(tmp_path):
    p = tmp_path / "pairs.yaml"
    p.write_text("pairs:\n  - label: x\n")  # missing token/ticker fields
    try:
        load_pairs(str(p))
        assert False, "expected KeyError"
    except KeyError:
        pass


def test_load_pairs_empty_file_returns_empty(tmp_path):
    p = tmp_path / "pairs.yaml"
    p.write_text("pairs: []\n")
    assert load_pairs(str(p)) == []
