"""Write DataFrames to booktabs LaTeX tables for report/main.tex."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

_ESCAPE = {
    "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
    "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}


# writer: Omar
def _tex_escape(s: str) -> str:
    return "".join(_ESCAPE.get(ch, ch) for ch in str(s))


# writer: Omar
def to_latex_booktabs(
    df: pd.DataFrame,
    caption: str,
    label: str,
    path: Path | str,
    float_format: str = "{:.1f}",
) -> Path:
    """Render df as a booktabs table and write to path. Returns the path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    cols = list(df.columns)
    align = "l" + "r" * (len(cols) - 1)

    # writer: Omar
    def fmt(v) -> str:
        if isinstance(v, float):
            return _tex_escape(float_format.format(v))
        return _tex_escape(v)

    header = " & ".join(_tex_escape(c) for c in cols) + r" \\"
    body = "\n".join(
        " & ".join(fmt(v) for v in row) + r" \\"
        for row in df.itertuples(index=False, name=None)
    )
    tex = (
        "\\begin{table}[h]\n\\centering\n"
        f"\\caption{{{caption}}}\n"
        f"\\label{{{label}}}\n"
        f"\\begin{{tabular}}{{{align}}}\n"
        f"\\toprule\n{header}\n\\midrule\n{body}\n\\bottomrule\n"
        "\\end{tabular}\n\\end{table}\n"
    )
    path.write_text(tex, encoding="utf-8")
    return path
