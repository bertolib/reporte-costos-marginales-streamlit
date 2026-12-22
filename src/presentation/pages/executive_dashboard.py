"""Executive dashboard page."""

import pandas as pd
import streamlit as st

from src.analytics.aggregations import daily_bess_arbitrage
from src.application.services.insight_service import InsightService
from src.application.services.kpi_service import KpiService
from config.settings import APP_TITLE
from src.domain.units import report_cost_unit
from src.presentation.components.charts import (
    bess_arbitrage_chart,
    daily_trend_chart,
    hourly_profile_chart,
    monthly_average_chart,
)
from src.presentation.components.filters import render_market_filters
from src.presentation.components.layout import format_delta, render_kpi_grid


def render_executive_dashboard(observations: pd.DataFrame) -> None:
    """Render executive overview."""
    st.title(APP_TITLE)
    st.caption("Seguimiento de costos marginales del Sistema Electrico Nacional")
    st.caption(
        "Unidades: Mejillones 110, Chacaya 110, Alto Jahuel 220 y Charrúa 220 en USD/MWh; "
        "Chaca 110 (CLP) en CLP/kWh."
    )

    filtered = render_market_filters(
        observations,
        "executive",
        default_node_names=["Mejillones 110"],
    )
    if filtered.empty:
        st.info("No hay datos para las barras y el período seleccionados.")
        return
    kpis = KpiService().build_executive_kpis(filtered)
    unit = report_cost_unit(filtered["node_name"])

    render_kpi_grid(
        [
            ("Promedio", f"{kpis.average_cost:,.2f}", unit),
            ("Maximo", f"{kpis.max_cost:,.2f}", unit),
            ("Minimo", f"{kpis.min_cost:,.2f}", unit),
            ("Var. semanal", format_delta(kpis.weekly_variation_pct), None),
            _period_variation_kpi(filtered, kpis.period_variation_pct),
        ]
    )

    st.subheader("Principales Hitos")
    insights = InsightService().build_initial_insights(filtered)
    for insight in insights:
        st.markdown(f"<div class='executive-note'>{insight}</div>", unsafe_allow_html=True)

    st.subheader("Tendencia diaria")
    st.plotly_chart(daily_trend_chart(filtered), width="stretch")

    _render_monthly_average(observations, filtered)

    st.subheader("Perfil horario")
    st.plotly_chart(hourly_profile_chart(filtered), width="stretch")

    st.subheader("Spread Carga/Descarga")
    arbitrage = daily_bess_arbitrage(filtered)
    st.plotly_chart(bess_arbitrage_chart(filtered), width="stretch")
    if arbitrage.empty:
        render_kpi_grid(
            [
                ("Spread promedio diario", "s/i", unit),
                ("Spread maximo del periodo", "s/i", unit),
                ("Dias sobre percentil 75", "0", None),
            ]
        )
    else:
        spread_p75 = arbitrage["spread"].quantile(0.75)
        days_above_p75 = arbitrage[arbitrage["spread"] > spread_p75]["date"].nunique()
        render_kpi_grid(
            [
                ("Spread promedio diario", f"{arbitrage['spread'].mean():,.2f}", unit),
                ("Spread maximo del periodo", f"{arbitrage['spread'].max():,.2f}", unit),
                (f"Dias sobre percentil 75 ({spread_p75:,.2f} {unit})", f"{days_above_p75:,}", None),
            ]
        )


def _render_monthly_average(observations: pd.DataFrame, filtered: pd.DataFrame) -> None:
    heading, selector = st.columns([7, 3], vertical_alignment="center")
    months = selector.radio(
        "Período del promedio mensual", [6, 12], index=0, horizontal=True,
        format_func=lambda value: f"{value} meses", label_visibility="collapsed",
        key="executive_average_months",
    )
    nodes = filtered["node_name"].dropna().unique()
    title = f"Promedio de los últimos {months} meses"
    heading.subheader(f"{title} - {nodes[0]}" if len(nodes) == 1 else title)
    scope = _monthly_average_scope(observations, filtered, months)
    st.plotly_chart(monthly_average_chart(scope), width="stretch")


def _period_variation_label(filtered: pd.DataFrame) -> str:
    if filtered.empty:
        return "Var. del período"
    current_month = filtered["timestamp"].max().to_period("M").to_timestamp()
    first_month = filtered["timestamp"].min().to_period("M").to_timestamp()
    if first_month == current_month:
        return "Var. del período"
    return f"Var. del período ({_month_label(current_month)} vs {_month_label(first_month)})"


def _period_variation_kpi(
    filtered: pd.DataFrame,
    period_variation_pct: float | None,
) -> tuple[str, str, str | None]:
    label = _period_variation_label(filtered)
    if period_variation_pct is None:
        if filtered.empty:
            reason = "Sin datos para el período seleccionado."
        elif filtered["timestamp"].min().to_period("M") == filtered["timestamp"].max().to_period("M"):
            reason = "Se requieren datos de al menos dos meses."
        else:
            reason = "No calculable: promedio inicial cero o sin información."
        return (label, "", reason)
    return (label, format_delta(period_variation_pct), None)


def _month_label(month: pd.Timestamp) -> str:
    month_names = {
        1: "ene",
        2: "feb",
        3: "mar",
        4: "abr",
        5: "may",
        6: "jun",
        7: "jul",
        8: "ago",
        9: "sept",
        10: "oct",
        11: "nov",
        12: "dic",
    }
    timestamp = pd.Timestamp(month)
    return f"{month_names[timestamp.month]}-{timestamp.strftime('%y')}"


def _monthly_average_scope(observations: pd.DataFrame, filtered: pd.DataFrame, months: int) -> pd.DataFrame:
    """Use the selected nodes and end date, including earlier calendar months."""
    if filtered.empty:
        return filtered

    period_end = filtered["timestamp"].max()
    end_month = period_end.to_period("M").to_timestamp()
    first_month = end_month - pd.DateOffset(months=months - 1)
    selected_nodes = filtered["node_name"].dropna().unique()
    selected_zones = filtered["zone"].dropna().unique()
    return observations[
        (observations["timestamp"] >= first_month)
        & (observations["timestamp"] <= period_end.normalize() + pd.Timedelta(days=1) - pd.Timedelta(seconds=1))
        & (observations["node_name"].isin(selected_nodes))
        & (observations["zone"].isin(selected_zones))
    ]
