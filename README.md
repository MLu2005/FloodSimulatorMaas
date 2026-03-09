python -m pip install --upgrade pip
python -m pip install osmnx geopandas shapely pyproj rtree networkx pandas
python -m pip install gtfs-kit
python -m pip install folium plotly
python -m pip install matplotlib
python -m pip install scikit-learn
python -m pip install dash plotly
python -m pip install streamlit pydeck
python -m pip install PySide6 PySide6-WebEngine pyyaml

Maastricht Transport Model – Data Dictionary (v1)

This repo builds a reproducible “data layer” for a Maastricht public transport / traffic simulation:

Road network graph from OpenStreetMap (OSM)

Public transport schedules from GTFS (Netherlands feed) filtered to Maastricht

Derived datasets: bus-only, Arriva-clean, master route stop patterns, and frequency/headway reports

Folder structure

src/data/raw/

Raw upstream downloads (large files).

src/data/processed/map/

Road network graph and geospatial layers derived from OSM.

src/data/processed/gtfs/raw/

Maastricht subset extracted from the GTFS feed.

src/data/processed/gtfs/derived/

Cleaned/filtered GTFS subsets + master patterns used for simulation.

src/data/processed/analysis/

Reports derived from GTFS for validation and simulation parameters (headways, trips/day, etc.).

1) Map data (OpenStreetMap via OSMnx)
   1.1 map/maastricht_drive.graphml

What it is: Directed road network graph (drivable roads) for Maastricht.
Source: OpenStreetMap, downloaded via OSMnx graph_from_place(..., network_type="drive").

Structure:

Nodes = intersections / road endpoints

Edges = road segments between nodes (can be one-way)

Typical node attributes (GraphML):

x, y: longitude (x) and latitude (y) in WGS84

street_count: number of incident streets at node (OSMnx computed)

Typical edge attributes (GraphML):

length: length in meters (OSMnx computed)

highway: OSM road classification (e.g., primary, secondary, residential)

name: street name (if available)

oneway: whether edge is one-way

maxspeed: speed limit (if present in OSM)

lanes: number of lanes (if present)

geometry: polyline of the edge (if present)

How used: base road graph for mapping stops to nearest nodes, later shortest paths / bus corridor building.

1.2 map/maastricht_nodes.gpkg (layer: nodes)

What it is: GeoPackage of road graph nodes as point geometries.
Source: ox.graph_to_gdfs(G).

Columns (common):

osmid: OSM node id

x, y: lon/lat

geometry: point

How used: geospatial inspection, joining stops to nearest nodes, exporting to GIS tools.

1.3 map/maastricht_edges.gpkg (layer: edges)

What it is: GeoPackage of road graph edges as line geometries.
Source: ox.graph_to_gdfs(G).

Columns (common):

u, v, key: NetworkX edge identifiers (from node, to node, parallel edge key)

osmid: OSM way id(s)

length: meters

highway, name, oneway, maxspeed, lanes, geometry: as available from OSM

How used: visualization layer (roads), later can be used to compute per-edge metrics (congestion, travel time).

1.4 map/maastricht_drive_preview.png

Quick sanity-check plot of the road graph.

2) GTFS raw subset for Maastricht (extracted from NL feed)
   Upstream GTFS download

src/data/raw/gtfs-nl.zip

Whole Netherlands GTFS feed used as input.

GTFS is the standard format:

routes.txt: route metadata (line numbers/names/types)

trips.txt: individual trips (a single run of a route)

stop_times.txt: timetable for each trip at each stop

stops.txt: stop locations/names

calendar.txt / calendar_dates.txt: service availability
In this feed: calendar.txt is absent, only calendar_dates.txt is present.

2.1 gtfs/raw/maastricht_stops_mapped.csv

What it is: Stops inside Maastricht bounding box + mapping to nearest road graph node.
Source tables: stops.txt from GTFS + road graph (maastricht_drive.graphml) via OSMnx nearest-neighbor.
Filter: stop latitude/longitude within Maastricht bounding box.

Columns (GTFS stops + added mapping):

stop_id (GTFS): unique stop identifier (string)

stop_name (GTFS): human-readable name

stop_lat (GTFS): latitude

stop_lon (GTFS): longitude

stop_timezone (GTFS, optional): timezone, may be empty/mixed

nearest_node (added): nearest OSMnx graph node id (for routing/mapping)

How used: anchor layer for mapping PT to the road graph (stops → nodes).

2.2 gtfs/raw/maastricht_routes.csv

What it is: All GTFS routes that appear in Maastricht after filtering by trips/stop_times.
Source: routes.txt from GTFS, filtered to only those route_ids used by Maastricht trips.

Columns (GTFS):

route_id: unique route identifier

agency_id: operator id (e.g., Arriva, NS, De Lijn)

route_short_name: line number/name (e.g., 5, 10, 350, Intercity)

route_long_name: long description (origin–destination / via)

route_desc: optional description

route_type: mode (GTFS standard). In your data:

3 = bus

2 = rail

route_color, route_text_color: optional styling

route_url: optional

agency_name (added): joined from agency.txt when present

How used: defines which lines exist in the Maastricht subset and their type/operator.

2.3 gtfs/raw/maastricht_trips.csv

What it is: All trips that stop at any Maastricht stop (within bbox).
Source: trips.txt filtered by trip_ids found in Maastricht stop_times.

Columns (GTFS):

route_id: route this trip belongs to

service_id: service schedule identifier (used with calendar_dates)

trip_id: unique trip identifier

trip_headsign: destination display (optional)

direction_id: 0/1 direction (optional; not always reliable)

shape_id: geometry id for the trip (optional; not always present)

additional optional GTFS columns depending on feed

How used: links stop_times to route and service schedule.

2.4 gtfs/raw/maastricht_stop_times.csv

What it is: Stop timetable rows for trips that serve Maastricht stops.
Source: stop_times.txt filtered by Maastricht stop_ids.

Columns (GTFS):

trip_id: trip identifier

arrival_time: arrival time at stop (HH:MM:SS, can exceed 24:00:00)

departure_time: departure time (HH:MM:SS, can exceed 24:00:00)

stop_id: stop identifier

stop_sequence: order of stops within the trip

optional columns: pickup_type, drop_off_type, etc.

How used: core schedule information (exact times), used to compute headways, departures, and to build stop patterns.

2.5 gtfs/raw/gtfs_calendar_dates.csv

What it is: Service exceptions / active dates.
Source: calendar_dates.txt in GTFS zip (copied out for convenience).

Columns (GTFS):

service_id: schedule identifier

date: date in YYYYMMDD

exception_type:

1 = service added (active on that date)

2 = service removed (inactive on that date)

Important note: Because calendar.txt is missing, date-based filtering uses calendar_dates.

3) GTFS derived datasets (cleaning + patterns)
   3.1 gtfs/derived/maastricht_bus_routes.csv / maastricht_bus_trips.csv / maastricht_bus_stop_times.csv

What it is: Bus-only subset of Maastricht GTFS.
Filter: route_type == 3 (bus).
Source: Maastricht raw GTFS subset.

maastricht_bus_routes.csv: same schema as routes, bus-only

maastricht_bus_trips.csv: trips for those bus routes

maastricht_bus_stop_times.csv: stop_times for those trips

Why: avoids rail noise when focusing on bus simulation.

3.2 gtfs/derived/maastricht_arriva_bus_routes_clean.csv / ...trips_clean.csv / ...stop_times_clean.csv

What it is: “clean Arriva buses” dataset for simulation.
Filters:

agency_name == "Arriva"

remove replacement services (keywords in short/long name such as Stopbus, Snelbus, trein, ipv trein)

still bus-only

Why: eliminates:

NS rail replacement buses

Belgian operators if you want only Arriva network

inconsistent temporary services

Schemas: same as underlying routes/trips/stop_times.

3.3 Master stop patterns (route → typical stop sequence)
gtfs/derived/maastricht_bus_route_stop_patterns.csv

What it is: All unique stop patterns observed per route, with frequency.
Derived from:

maastricht_bus_stop_times.csv + maastricht_bus_trips.csv

Columns:

route_id

stop_pattern: a serialized tuple/list of stop_ids in order

count: number of trips that follow exactly this stop pattern

Why: routes often have variants; we want to choose a representative sequence.

gtfs/derived/maastricht_bus_route_master_patterns.csv

What it is: One “master” (most frequent) stop pattern per route.

Columns:

route_id

master_stop_pattern: chosen stop_id sequence (most frequent)

master_count: how often this pattern appears among trips for the route

gtfs/derived/maastricht_bus_route_master_stops.csv

What it is: Expanded master pattern into long format.

Columns:

route_id

stop_sequence: 1..N for master pattern

stop_id: stop at that position

Why: easiest input for building route corridors on the road graph.

4) Analysis outputs (validation + simulation parameters)
   4.1 analysis/arriva_trips_per_day_YYYYMMDD.csv

What it is: Trips per route for a specific date (date-based using calendar_dates).
Method:

Choose date YYYYMMDD

Determine active service_id on that date:

include exception_type=1

exclude exception_type=2

Filter trips by those active service_ids

Count trips per route_short_name

Columns:

route_short_name

route_long_name

trip_count_that_day

Interpretation: “How many scheduled trips exist for that route on that calendar date”.

4.2 analysis/arriva_station_headways_YYYYMMDD.csv

What it is: Google-like headway report at Maastricht Station for specific time windows.
Method:

Select stop_ids whose stop_name contains “Maastricht, Station” (or chosen substring)

Filter stop_times to those stops + trips active on chosen date

For each route and each time window:

list departures

compute mean headway = mean difference between consecutive departures

Columns:

route_short_name

route_long_name

window: label (e.g. AM_PEAK / MIDDAY / PM_PEAK)

departures: number of departures in that window

avg_headway_min: average headway in minutes (if >=2 departures)

Interpretation: matches what users “feel” at a stop; better for comparing to Google live/typical displays.

Notes on data limitations and validation

GTFS feed lacks calendar.txt, so weekday/weekend inference must be:

date-based (choose representative weekday dates), or

heuristics / multiple date samples.

Google Maps view shows:

specific stop/platform

specific time window

often a single direction
Therefore: comparing against “trips per day overall” is misleading.

The provided headway-at-station computation is the correct validation approach.

Recommended “simulation-ready inputs” (v1)

For a bus simulation focused on Maastricht:

Use map/maastricht_drive.graphml + gtfs/raw/maastricht_stops_mapped.csv

Use gtfs/derived/maastricht_arriva_bus_*_clean.csv as the schedule source

Use analysis/arriva_station_headways_YYYYMMDD.csv to parameterize peak/off-peak service frequency

Use gtfs/derived/maastricht_bus_route_master_stops.csv to build representative route corridors (optional)
