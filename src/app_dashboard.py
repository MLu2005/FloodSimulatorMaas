import pandas as pd
from dash import Dash, dcc, html, Input, Output
import plotly.express as px

from paths import ANALYSIS_DIR

DATE_TAG = "20260220"  # must match your generated file


def load_data():
    per_stop = pd.read_csv(ANALYSIS_DIR / "stop_route_membership_per_stop.csv", low_memory=False)

    dep_path = ANALYSIS_DIR / f"stop_departures_windows_{DATE_TAG}.csv"
    departures = pd.read_csv(dep_path, low_memory=False)

    # normalize
    per_stop["stop_id"] = per_stop["stop_id"].astype(str)
    departures["stop_id"] = departures["stop_id"].astype(str)
    departures["route_short_name"] = departures["route_short_name"].astype(str).str.strip()
    departures["window"] = departures["window"].astype(str)

    return per_stop, departures


per_stop, departures = load_data()

# dropdown options
all_routes = sorted(set(
    departures["route_short_name"].dropna().unique().tolist()
), key=lambda x: (len(x), x))

window_options = sorted(departures["window"].unique().tolist())

app = Dash(__name__)
app.title = "Maastricht PT Dashboard"

app.layout = html.Div(
    style={"fontFamily": "Arial", "padding": "12px"},
    children=[
        html.H2("Maastricht Bus – Stops & Routes (Interactive)"),

        html.Div(
            style={"display": "flex", "gap": "12px", "alignItems": "center", "flexWrap": "wrap"},
            children=[
                html.Div([
                    html.Div("Filter by route_short_name"),
                    dcc.Dropdown(
                        id="route_filter",
                        options=[{"label": "All", "value": "__ALL__"}] + [{"label": r, "value": r} for r in all_routes],
                        value="__ALL__",
                        clearable=False,
                        style={"width": "260px"}
                    ),
                ]),
                html.Div([
                    html.Div("Time window"),
                    dcc.Dropdown(
                        id="window_filter",
                        options=[{"label": w, "value": w} for w in window_options],
                        value=window_options[0],
                        clearable=False,
                        style={"width": "200px"}
                    ),
                ]),
            ]
        ),

        html.Div(
            style={"display": "flex", "gap": "12px", "marginTop": "12px"},
            children=[
                html.Div(
                    style={"flex": "2"},
                    children=[
                        dcc.Graph(id="map_graph", style={"height": "78vh"})
                    ],
                ),
                html.Div(
                    style={"flex": "1", "border": "1px solid #ddd", "borderRadius": "8px", "padding": "10px"},
                    children=[
                        html.H4("Stop details (click a stop)"),
                        html.Div(id="stop_details", style={"whiteSpace": "pre-wrap", "fontSize": "14px"}),
                        html.H4("Departures by route (selected window)"),
                        dcc.Graph(id="stop_bar", style={"height": "40vh"})
                    ],
                )
            ],
        )
    ],
)


def build_map(route_filter: str, window_filter: str):
    # Join per-stop membership with departures aggregated by stop for the window
    dep_w = departures[departures["window"] == window_filter].copy()

    if route_filter != "__ALL__":
        dep_w = dep_w[dep_w["route_short_name"] == route_filter]

    # total departures at stop in that window (sum over routes)
    dep_stop = dep_w.groupby("stop_id")["departures"].sum().reset_index(name="departures_window")

    df = per_stop.merge(dep_stop, on="stop_id", how="left")
    df["departures_window"] = df["departures_window"].fillna(0)

    # size points by departures in that window
    fig = px.scatter_mapbox(
        df,
        lat="stop_lat",
        lon="stop_lon",
        size="departures_window",
        size_max=18,
        hover_name="stop_name",
        hover_data={
            "routes_here": True,
            "departures_window": True,
            "stop_lat": False,
            "stop_lon": False,
            "nearest_node": True
        },
        zoom=12,
        height=700,
    )
    fig.update_layout(
        mapbox_style="open-street-map",
        margin={"l": 0, "r": 0, "t": 0, "b": 0},
    )
    return fig


@app.callback(
    Output("map_graph", "figure"),
    Input("route_filter", "value"),
    Input("window_filter", "value"),
)
def update_map(route_filter, window_filter):
    return build_map(route_filter, window_filter)


@app.callback(
    Output("stop_details", "children"),
    Output("stop_bar", "figure"),
    Input("map_graph", "clickData"),
    Input("window_filter", "value"),
)
def update_stop_panel(clickData, window_filter):
    if not clickData or "points" not in clickData or len(clickData["points"]) == 0:
        empty_fig = px.bar(title="Click a stop on the map")
        empty_fig.update_layout(margin={"l": 10, "r": 10, "t": 40, "b": 10})
        return "No stop selected.", empty_fig

    # extract clicked point data
    point = clickData["points"][0]
    # plotly returns custom hover fields in 'hovertext' sometimes; safest is to match by lat/lon
    lat = point["lat"]
    lon = point["lon"]

    # find closest stop row (exact match usually works)
    df_match = per_stop[(per_stop["stop_lat"] == lat) & (per_stop["stop_lon"] == lon)]
    if df_match.empty:
        empty_fig = px.bar(title="Stop not found")
        return "Stop not found in dataset.", empty_fig

    row = df_match.iloc[0]
    stop_id = str(row["stop_id"])
    stop_name = row["stop_name"]
    routes_here = row["routes_here"]

    # departures breakdown at this stop in selected window
    dep = departures[(departures["window"] == window_filter) & (departures["stop_id"] == stop_id)].copy()
    dep = dep.sort_values("departures", ascending=False)

    details = (
        f"stop_id: {stop_id}\n"
        f"name: {stop_name}\n"
        f"routes here: {routes_here}\n"
        f"window: {window_filter}\n"
        f"departures rows: {len(dep)}"
    )

    if dep.empty:
        fig = px.bar(title="No departures found in this window for this stop")
    else:
        fig = px.bar(
            dep,
            x="route_short_name",
            y="departures",
            title="Departures per route at this stop",
        )
    fig.update_layout(margin={"l": 10, "r": 10, "t": 50, "b": 10})

    return details, fig


if __name__ == "__main__":
    app.run(debug=True)