import pandas as pd

from flood_evac.analysis import tables


def test_to_latex_booktabs_structure(tmp_path):
    df = pd.DataFrame({"routing": ["static", "adaptive"], "mean": [205.0, 155.0]})
    out = tables.to_latex_booktabs(
        df, caption="Clearance by routing.", label="tab:rq1", path=tmp_path / "rq1.tex"
    )
    text = out.read_text()
    assert r"\toprule" in text and r"\midrule" in text and r"\bottomrule" in text
    assert r"\caption{Clearance by routing.}" in text
    assert r"\label{tab:rq1}" in text
    assert "static" in text


def test_to_latex_escapes_special_chars(tmp_path):
    df = pd.DataFrame({"name": ["a_b & c"], "val": [50.0]})
    out = tables.to_latex_booktabs(df, caption="x", label="y", path=tmp_path / "t.tex")
    text = out.read_text()
    assert r"a\_b \& c" in text
