import json

import pandas as pd
from streamlit.testing.v1 import AppTest


def _monthly_app():
    import pandas as pd
    from src.presentation.pages.executive_dashboard import _render_monthly_average

    data = pd.DataFrame({
        "timestamp": pd.date_range("2021-12-01", "2023-01-01", freq="D"),
        "node_name": "Mejillones 110", "zone": "Norte", "value": 42.0,
    })
    selected = data[data.timestamp.eq("2022-12-15")]
    data.loc[data.timestamp > "2022-12-15", "value"] = 999.0
    other = data.assign(node_name="Chacaya 110")
    _render_monthly_average(pd.concat([data, other]), selected)


def test_monthly_selector_defaults_to_six_and_switches_windows():
    app = AppTest.from_function(_monthly_app).run()
    assert app.radio(key="executive_average_months").value == 6
    for months in [6, 12, 6]:
        selector = app.radio(key="executive_average_months")
        if selector.value != months:
            selector.set_value(months).run()
        assert not app.exception
        assert app.subheader[0].value == f"Promedio de los últimos {months} meses - Mejillones 110"
        trace, = json.loads(app.get("plotly_chart")[0].proto.spec)["data"]
        expected = pd.date_range(end="2022-12-01", periods=months, freq="MS")
        assert pd.DatetimeIndex(trace["x"]).equals(expected)
        assert trace["name"] == "Mejillones 110"


def test_window_stops_at_selected_day():
    from src.presentation.pages.executive_dashboard import _monthly_average_scope

    data = pd.DataFrame({
        "timestamp": pd.date_range("2021-12-01", "2022-12-31", freq="D"),
        "node_name": "Mejillones 110", "zone": "Norte",
    })
    scope = _monthly_average_scope(data, data[data.timestamp.eq("2022-12-15")], 12)
    assert scope.timestamp.min() == pd.Timestamp("2022-01-01")
    assert scope.timestamp.max() == pd.Timestamp("2022-12-15")
