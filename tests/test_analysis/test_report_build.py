from flood_evac.analysis import report_build


def test_build_artifacts_creates_figure_and_table(results_dir, tmp_path):
    out = tmp_path / "figures"
    report_build.build_report_artifacts(results_dir, out)
    assert (out / "clearance_by_scenario.pdf").exists()
    assert (out / "clearance_by_scenario.tex").exists()


def test_build_artifacts_table_has_all_scenarios(results_dir, tmp_path):
    out = tmp_path / "figures"
    report_build.build_report_artifacts(results_dir, out)
    text = (out / "clearance_by_scenario.tex").read_text()
    assert "rq1\\_static" in text
    assert "rq1\\_adaptive" in text
