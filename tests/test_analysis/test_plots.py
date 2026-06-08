import matplotlib
matplotlib.use("Agg")  # headless

import pandas as pd

from flood_evac.analysis import plots, stats


def test_bar_with_ci_returns_figure():
    df = pd.DataFrame({
        "routing": ["static"] * 3 + ["adaptive"] * 3,
        "clearance_time": [200, 210, 205, 150, 160, 155],
    })
    summary = stats.summarize_groups(df, ["routing"], "clearance_time")
    fig = plots.bar_with_ci(summary, x="routing", ylabel="Clearance (ticks)")
    assert fig is not None
    assert len(fig.axes) == 1


def test_box_plot_returns_figure():
    df = pd.DataFrame({
        "routing": ["static"] * 5 + ["adaptive"] * 5,
        "clearance_time": [200, 210, 205, 215, 208, 150, 160, 155, 165, 158],
    })
    fig = plots.box_plot(df, x="routing", y="clearance_time",
                         ylabel="Clearance (ticks)")
    assert fig is not None
    assert len(fig.axes) == 1


def test_box_plot_uses_existing_ax():
    import matplotlib.pyplot as plt
    df = pd.DataFrame({
        "group": ["a"] * 4 + ["b"] * 4,
        "val": [1, 2, 3, 4, 5, 6, 7, 8],
    })
    fig, ax = plt.subplots()
    returned = plots.box_plot(df, x="group", y="val", ax=ax)
    assert returned is fig
    plt.close(fig)


def test_save_fig_writes_pdf_and_png(tmp_path):
    df = pd.DataFrame({"routing": ["a", "b"], "mean": [1.0, 2.0],
                       "ci_lo": [0.5, 1.5], "ci_hi": [1.5, 2.5]})
    fig = plots.bar_with_ci(df, x="routing")
    out = plots.save_fig(fig, tmp_path / "myfig")
    assert (tmp_path / "myfig.pdf").exists()
    assert (tmp_path / "myfig.png").exists()
    assert out.suffix == ".pdf"
