from streamlit.testing.v1 import AppTest


def _market_filters_app():
    import pandas as pd
    import streamlit as st

    from src.presentation.components.filters import render_market_filters

    observations = pd.DataFrame({
        "timestamp": pd.to_datetime(["2024-07-15 00:00", "2024-12-31 23:00",
                                     "2025-01-01 00:00", "2025-12-31 23:00", "2026-12-06 23:00"]),
        "node_name": "Chacaya 110",
        "zone": "Norte",
        "scenario": "actual",
    })
    st.dataframe(render_market_filters(observations, "detail"))


def test_partial_year_follows_2025_and_filters_available_dates():
    app = AppTest.from_function(_market_filters_app).run()
    period = app.selectbox(key="detail_period")
    label = "Todo 2024 (jul-dic)"
    assert period.options[-2] == "Todo 2025"
    assert period.options[-1] == label
    period.set_value(label).run()
    assert not app.exception
    assert app.caption[0].value == "Rango: 15-07-2024 a 31-12-2024"
    assert app.dataframe[0].value.index.tolist() == [0, 1]

    app.selectbox(key="detail_period").set_value("Todo 2025").run()
    assert not app.exception
    assert app.caption[0].value == "Rango: 01-01-2025 a 31-12-2025"
    assert app.dataframe[0].value.index.tolist() == [2, 3]


def _historical_filters_app():
    import pandas as pd
    from src.presentation.components.filters import render_market_filters

    frame = pd.DataFrame({
        "timestamp": pd.to_datetime(["2021-01-01", "2024-06-30", "2024-07-15", "2024-08-01"]),
        "node_name": "Mejillones 110", "zone": "Norte", "scenario": "actual",
        "hora_origen": [1, 1, None, None],
    })
    render_market_filters(frame, "executive")


def test_mejillones_caption_through_june_2024():
    app = AppTest.from_function(_historical_filters_app).run()
    for period in ["Enero 2021", "Junio 2024", "Julio 2024", "Agosto 2024"]:
        app.selectbox(key="executive_period").set_value(period).run()
        assert not app.exception
        captions = [c.value for c in app.sidebar.caption]
        assert any("solo hay datos de la barra Mejillones 110" in c for c in captions) == (
            period in ["Enero 2021", "Junio 2024"]
        )
