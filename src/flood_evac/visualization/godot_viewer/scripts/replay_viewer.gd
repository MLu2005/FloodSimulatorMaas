extends Node3D

const ROAD_THICKNESS := 0.35
const ROAD_SURFACE_Y := 0.10
const NODE_SURFACE_Y := 0.22
const PACKET_BASE_SIZE := 1.4
const PACKET_HIDDEN_Y := -5000.0
const PACKET_ELEVATION_Y := 1.15
const PACKET_LATERAL_SPACING := 1.65
const PACKET_QUEUE_SPACING := 4.0
const PLAYBACK_TICK_INTERVAL_SEC := 0.25
const EVENT_MARKER_HEIGHT := 5.0
const EVENT_MARKER_RADIUS := 1.5
const ROAD_WIDTH_MIN := 2.6
const ROAD_WIDTH_PER_LANE := 2.1
const ROAD_WIDTH_MAX := 7.5
const ROAD_PICK_WIDTH_MIN := 6.5
const ROAD_PICK_WIDTH_PER_LANE := 3.6
const ROAD_PICK_WIDTH_MAX := 15.0
const NODE_SIZE_MIN := 0.75
const NODE_SIZE_MAX := 1.65

const DEFAULT_ROAD_COLOR := Color(0.16, 0.18, 0.20, 1.0)
const OCCUPIED_ROAD_COLOR := Color(0.95, 0.66, 0.20, 1.0)
const QUEUED_ROAD_COLOR := Color(0.86, 0.25, 0.19, 1.0)
const DEGRADED_ROAD_COLOR := Color(0.23, 0.56, 0.84, 1.0)
const CLOSED_ROAD_COLOR := Color(0.42, 0.10, 0.10, 1.0)
const NODE_COLOR := Color(0.38, 0.42, 0.48, 0.72)
const MAP_BACKGROUND_COLOR := Color(0.90, 0.92, 0.95, 1.0)

const HAZARD_EVENT_COLOR := Color(0.88, 0.26, 0.23, 1.0)
const INTERVENTION_EVENT_COLOR := Color(0.16, 0.65, 0.91, 1.0)

const STATUS_COLORS := {
	"AT_NODE": Color(0.29, 0.75, 1.0, 1.0),
	"IN_TRANSIT": Color(0.96, 0.69, 0.23, 1.0),
	"IN_QUEUE": Color(0.89, 0.32, 0.19, 1.0),
	"EVACUATED": Color(0.30, 0.80, 0.49, 1.0),
	"TRAPPED": Color(0.72, 0.22, 0.22, 1.0),
}

const PLAYBACK_SPEEDS := [0.25, 0.5, 1.0, 2.0, 4.0]

@onready var _camera: Camera3D = $Camera3D
@onready var _world_environment: WorldEnvironment = $WorldEnvironment
@onready var _roads: MultiMeshInstance3D = $Roads
@onready var _nodes: MultiMeshInstance3D = $Nodes
@onready var _packets: MultiMeshInstance3D = $Packets
@onready var _event_markers_root: Node3D = $EventMarkers
@onready var _selected_edge_mesh: MeshInstance3D = $SelectedEdge
@onready var _status_label: Label = $CanvasLayer/StatusLabel
@onready var _event_label: Label = $CanvasLayer/EventPanel/EventLabel
@onready var _inspector_label: Label = $CanvasLayer/InspectorPanel/InspectorLabel
@onready var _play_pause_button: Button = $CanvasLayer/PlaybackPanel/PlaybackVBox/ControlsHBox/PlayPauseButton
@onready var _step_back_button: Button = $CanvasLayer/PlaybackPanel/PlaybackVBox/ControlsHBox/StepBackButton
@onready var _step_forward_button: Button = $CanvasLayer/PlaybackPanel/PlaybackVBox/ControlsHBox/StepForwardButton
@onready var _tick_value_label: Label = $CanvasLayer/PlaybackPanel/PlaybackVBox/ControlsHBox/TickValueLabel
@onready var _speed_down_button: Button = $CanvasLayer/PlaybackPanel/PlaybackVBox/ControlsHBox/SpeedDownButton
@onready var _playback_speed_label: Label = $CanvasLayer/PlaybackPanel/PlaybackVBox/ControlsHBox/PlaybackSpeedLabel
@onready var _speed_up_button: Button = $CanvasLayer/PlaybackPanel/PlaybackVBox/ControlsHBox/SpeedUpButton
@onready var _timeline_slider: HSlider = $CanvasLayer/PlaybackPanel/PlaybackVBox/TimelineSlider

var _bundle_dir: String = ""
var _manifest: Dictionary = {}
var _native_scene: Dictionary = {}
var _tick_metrics: Array = []
var _timeline_events: Array = []
var _edge_frames_by_tick: Dictionary = {}
var _packet_frames_by_tick: Dictionary = {}

var _node_positions: Dictionary = {}
var _node_degree_by_id: Dictionary = {}
var _edge_records_by_id: Dictionary = {}
var _edge_instance_by_id: Dictionary = {}
var _edge_history_by_id: Dictionary = {}
var _edge_events_by_id: Dictionary = {}
var _agent_ids: Array = []
var _agent_instance_by_id: Dictionary = {}
var _event_markers: Array[Node3D] = []

var _tick_duration_sec: float = 5.0
var _max_tick: int = 0
var _current_tick: int = 0
var _selected_edge_id: int = -1
var _playing: bool = true
var _playback_accumulator: float = 0.0
var _playback_speed_index: int = 2
var _camera_focus: Vector3 = Vector3.ZERO


func _ready() -> void:
	_bundle_dir = _resolve_bundle_dir()
	if _bundle_dir.is_empty():
		_fail_with_message("No replay bundle found. Pass -- --bundle <path> or export one first.")
		return

	var native_scene_path: String = _bundle_dir.path_join("native_scene.json")
	if not FileAccess.file_exists(native_scene_path):
		_fail_with_message("Missing native_scene.json. Run prepare-native-scene first for bundle: %s" % _bundle_dir)
		return

	_manifest = _load_json(_bundle_dir.path_join("manifest.json"))
	_native_scene = _load_json(native_scene_path)
	_tick_metrics = _load_json(_bundle_dir.path_join("tick_metrics.json"))
	_timeline_events = _load_json(_bundle_dir.path_join("timeline_events.json"))
	_edge_frames_by_tick = _index_by_tick(_load_json(_bundle_dir.path_join("edge_state_frames.json")))
	_packet_frames_by_tick = _index_by_tick(_load_json(_bundle_dir.path_join("packet_state_frames.json")))

	_tick_duration_sec = float(_manifest.get("tick_duration_sec", 5.0))
	_max_tick = int(_manifest.get("max_tick", 0))

	_configure_environment()
	_build_static_lookups()
	_build_roads()
	_build_nodes()
	_build_packets()
	_build_selected_edge_highlight()
	_build_event_markers()
	_configure_camera()
	_wire_ui()
	_render_tick(0)

	print("[viewer] loaded bundle=%s scenario=%s edges=%d packets=%d max_tick=%d" % [
		_bundle_dir,
		str(_manifest.get("scenario_id", "unknown")),
		_edge_records_by_id.size(),
		_agent_ids.size(),
		_max_tick,
	])


func _process(delta: float) -> void:
	if not _playing:
		return

	_playback_accumulator += delta
	if _playback_accumulator >= PLAYBACK_TICK_INTERVAL_SEC / _playback_speed():
		_playback_accumulator = 0.0
		_render_tick((_current_tick + 1) % max(1, _max_tick + 1))


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT and event.pressed:
		_handle_mouse_selection(event.position)
	elif event.is_action_pressed("ui_accept"):
		_toggle_playback()
	elif event.is_action_pressed("ui_right"):
		_playing = false
		_render_tick(min(_current_tick + 1, _max_tick))
	elif event.is_action_pressed("ui_left"):
		_playing = false
		_render_tick(max(_current_tick - 1, 0))


func _wire_ui() -> void:
	_play_pause_button.pressed.connect(_toggle_playback)
	_step_back_button.pressed.connect(_step_back)
	_step_forward_button.pressed.connect(_step_forward)
	_speed_down_button.pressed.connect(_decrease_speed)
	_speed_up_button.pressed.connect(_increase_speed)
	_timeline_slider.min_value = 0.0
	_timeline_slider.max_value = float(_max_tick)
	_timeline_slider.step = 1.0
	_timeline_slider.value_changed.connect(_on_timeline_slider_changed)


func _build_static_lookups() -> void:
	_node_positions.clear()
	_node_degree_by_id.clear()
	for node in _native_scene.get("nodes", []):
		var node_id: int = int(node["node_id"])
		_node_positions[node_id] = Vector3(
			float(node["world_x"]),
			float(node["world_y"]),
			float(node["world_z"])
		)
		_node_degree_by_id[node_id] = 0

	_edge_records_by_id.clear()
	for edge in _native_scene.get("edges", []):
		var edge_id: int = int(edge["edge_id"])
		_edge_records_by_id[edge_id] = edge
		var from_node: int = int(edge["u"])
		var to_node: int = int(edge["v"])
		_node_degree_by_id[from_node] = int(_node_degree_by_id.get(from_node, 0)) + 1
		_node_degree_by_id[to_node] = int(_node_degree_by_id.get(to_node, 0)) + 1

	_build_edge_history()
	_build_edge_events()


func _build_roads() -> void:
	var edges: Array = _native_scene.get("edges", [])
	var road_mesh := BoxMesh.new()
	road_mesh.size = Vector3(1.0, 1.0, 1.0)

	var multimesh := MultiMesh.new()
	multimesh.transform_format = MultiMesh.TRANSFORM_3D
	multimesh.use_colors = true
	multimesh.mesh = road_mesh
	multimesh.instance_count = edges.size()
	multimesh.visible_instance_count = edges.size()

	_edge_instance_by_id.clear()
	for index in range(edges.size()):
		var edge: Dictionary = edges[index]
		var start := Vector3(float(edge["start_x"]), float(edge["start_y"]), float(edge["start_z"]))
		var end := Vector3(float(edge["end_x"]), float(edge["end_y"]), float(edge["end_z"]))
		var direction := end - start
		var length: float = max(direction.length(), 0.001)
		var width: float = _road_visual_width(edge)
		var rotation_y: float = atan2(direction.x, direction.z)
		var basis := Basis(Vector3.UP, rotation_y).scaled(Vector3(width, ROAD_THICKNESS, length))
		var transform := Transform3D(basis, start.lerp(end, 0.5) + Vector3(0.0, ROAD_SURFACE_Y, 0.0))

		multimesh.set_instance_transform(index, transform)
		multimesh.set_instance_color(index, DEFAULT_ROAD_COLOR)
		_edge_instance_by_id[int(edge["edge_id"])] = index

	_roads.multimesh = multimesh
	_roads.material_override = _make_unshaded_vertex_material()


func _build_nodes() -> void:
	var node_ids := _node_positions.keys()
	node_ids.sort()

	var node_mesh := CylinderMesh.new()
	node_mesh.top_radius = 0.5
	node_mesh.bottom_radius = 0.5
	node_mesh.height = 1.0

	var multimesh := MultiMesh.new()
	multimesh.transform_format = MultiMesh.TRANSFORM_3D
	multimesh.use_colors = true
	multimesh.mesh = node_mesh
	multimesh.instance_count = node_ids.size()
	multimesh.visible_instance_count = node_ids.size()

	for index in range(node_ids.size()):
		var node_id: int = int(node_ids[index])
		var position: Vector3 = _node_positions[node_id] + Vector3(0.0, NODE_SURFACE_Y, 0.0)
		var node_size: float = _node_visual_size(node_id)
		var basis := Basis.IDENTITY.scaled(Vector3(node_size, 0.14, node_size))
		multimesh.set_instance_transform(index, Transform3D(basis, position))
		multimesh.set_instance_color(index, NODE_COLOR)

	_nodes.multimesh = multimesh
	_nodes.material_override = _make_unshaded_vertex_material(true)


func _build_packets() -> void:
	var unique_ids := {}
	for frame_list in _packet_frames_by_tick.values():
		for frame in frame_list:
			unique_ids[int(frame["agent_id"])] = true

	_agent_ids = unique_ids.keys()
	_agent_ids.sort()
	_agent_instance_by_id.clear()

	var packet_mesh := SphereMesh.new()
	packet_mesh.radius = 0.5
	packet_mesh.height = 1.0

	var multimesh := MultiMesh.new()
	multimesh.transform_format = MultiMesh.TRANSFORM_3D
	multimesh.use_colors = true
	multimesh.mesh = packet_mesh
	multimesh.instance_count = _agent_ids.size()
	multimesh.visible_instance_count = _agent_ids.size()

	for index in range(_agent_ids.size()):
		var agent_id: int = int(_agent_ids[index])
		_agent_instance_by_id[agent_id] = index
		multimesh.set_instance_transform(index, Transform3D(Basis.IDENTITY, Vector3(0.0, PACKET_HIDDEN_Y, 0.0)))
		multimesh.set_instance_color(index, Color(1, 1, 1, 1))

	_packets.multimesh = multimesh
	_packets.material_override = _make_unshaded_vertex_material()


func _build_selected_edge_highlight() -> void:
	var highlight_mesh := BoxMesh.new()
	highlight_mesh.size = Vector3(1.0, 1.0, 1.0)
	_selected_edge_mesh.mesh = highlight_mesh
	_selected_edge_mesh.visible = false

	var material := StandardMaterial3D.new()
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	material.albedo_color = Color(1.0, 0.95, 0.30, 0.9)
	material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	material.emission_enabled = true
	material.emission = Color(1.0, 0.92, 0.22, 1.0)
	material.emission_energy_multiplier = 1.4
	material.cull_mode = BaseMaterial3D.CULL_DISABLED
	_selected_edge_mesh.material_override = material


func _build_edge_history() -> void:
	_edge_history_by_id.clear()
	for edge_id_variant in _edge_records_by_id.keys():
		var edge_id: int = int(edge_id_variant)
		_edge_history_by_id[edge_id] = {
			"max_occupancy": 0,
			"max_queue": 0,
			"first_non_default_tick": null,
			"last_non_default_tick": null,
		}

	for tick_variant in _edge_frames_by_tick.keys():
		var tick: int = int(tick_variant)
		for frame_variant in _edge_frames_by_tick[tick]:
			var frame: Dictionary = frame_variant
			var edge_id: int = int(frame["edge_id"])
			if not _edge_history_by_id.has(edge_id):
				continue

			var history: Dictionary = _edge_history_by_id[edge_id]
			history["max_occupancy"] = max(int(history["max_occupancy"]), int(frame.get("occupancy", 0)))
			history["max_queue"] = max(int(history["max_queue"]), int(frame.get("queue_count", 0)))
			if history["first_non_default_tick"] == null:
				history["first_non_default_tick"] = tick
			history["last_non_default_tick"] = tick


func _build_edge_events() -> void:
	_edge_events_by_id.clear()
	for event_variant in _timeline_events:
		var event: Dictionary = event_variant
		var edge_id_variant: Variant = event.get("edge_id", null)
		if edge_id_variant == null:
			continue
		var edge_id: int = int(edge_id_variant)
		if not _edge_events_by_id.has(edge_id):
			_edge_events_by_id[edge_id] = []
		_edge_events_by_id[edge_id].append(event)


func _build_event_markers() -> void:
	for child in _event_markers_root.get_children():
		child.queue_free()
	_event_markers.clear()

	var marker_mesh := CylinderMesh.new()
	marker_mesh.top_radius = EVENT_MARKER_RADIUS
	marker_mesh.bottom_radius = EVENT_MARKER_RADIUS * 0.72
	marker_mesh.height = EVENT_MARKER_HEIGHT

	for event in _timeline_events:
		var marker := MeshInstance3D.new()
		marker.mesh = marker_mesh
		marker.visible = false
		marker.position = _resolve_event_position(event)
		var material := StandardMaterial3D.new()
		material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		material.albedo_color = _event_color_for(event)
		material.emission_enabled = true
		material.emission = _event_color_for(event)
		material.emission_energy_multiplier = 1.2
		marker.material_override = material
		_event_markers_root.add_child(marker)
		_event_markers.append(marker)


func _configure_camera() -> void:
	var bounds: Dictionary = _native_scene.get("bounds", {})
	var width: float = float(bounds.get("width", 1000.0))
	var depth: float = float(bounds.get("depth", 1000.0))
	var largest_span: float = max(width, depth)

	_camera.projection = Camera3D.PROJECTION_ORTHOGONAL
	_camera.size = max(300.0, largest_span * 0.58)
	_camera_focus = Vector3.ZERO
	_camera.position = Vector3(0.0, largest_span * 1.18 + 140.0, largest_span * 0.10 + 36.0)
	_camera.look_at(_camera_focus, Vector3.UP)
	_camera.near = 0.1
	_camera.far = max(20000.0, largest_span * 8.0)


func _render_tick(tick: int) -> void:
	_current_tick = tick
	_update_road_colors(tick)
	_update_packet_instances(tick)
	_update_event_markers(tick)
	_update_selected_edge_highlight()
	_update_status_label()
	_update_playback_controls()
	_update_event_label()
	_update_inspector_label()


func _update_road_colors(tick: int) -> void:
	var multimesh := _roads.multimesh
	if multimesh == null:
		return

	for edge_id in _edge_instance_by_id.keys():
		multimesh.set_instance_color(int(_edge_instance_by_id[edge_id]), DEFAULT_ROAD_COLOR)

	for frame in _edge_frames_by_tick.get(tick, []):
		var edge_id: int = int(frame["edge_id"])
		if not _edge_instance_by_id.has(edge_id):
			continue

		var color := DEFAULT_ROAD_COLOR
		if bool(frame.get("is_closed", false)):
			color = CLOSED_ROAD_COLOR
		elif int(frame.get("queue_count", 0)) > 0:
			color = QUEUED_ROAD_COLOR
		elif float(frame.get("speed_multiplier", 1.0)) < 1.0 or float(frame.get("capacity_multiplier", 1.0)) < 1.0:
			color = DEGRADED_ROAD_COLOR
		elif int(frame.get("occupancy", 0)) > 0:
			color = OCCUPIED_ROAD_COLOR

		multimesh.set_instance_color(int(_edge_instance_by_id[edge_id]), color)


func _update_packet_instances(tick: int) -> void:
	var multimesh := _packets.multimesh
	if multimesh == null:
		return

	for agent_id_variant in _agent_ids:
		var hidden_index: int = int(_agent_instance_by_id[int(agent_id_variant)])
		multimesh.set_instance_transform(hidden_index, Transform3D(Basis.IDENTITY, Vector3(0.0, PACKET_HIDDEN_Y, 0.0)))

	for frame in _packet_frames_by_tick.get(tick, []):
		var agent_id: int = int(frame["agent_id"])
		if not _agent_instance_by_id.has(agent_id):
			continue

		var instance_index: int = int(_agent_instance_by_id[agent_id])
		var status: String = str(frame.get("status", "AT_NODE"))
		var position: Vector3 = _resolve_packet_position(frame)
		var size_scale: float = PACKET_BASE_SIZE + min(float(frame.get("num_vehicles", 1)) - 1.0, 4.0) * 0.20
		var basis := Basis.IDENTITY.scaled(Vector3(size_scale, size_scale, size_scale))

		multimesh.set_instance_transform(instance_index, Transform3D(basis, position))
		multimesh.set_instance_color(instance_index, STATUS_COLORS.get(status, Color(0.85, 0.85, 0.85, 1.0)))


func _update_event_markers(tick: int) -> void:
	for index in range(_event_markers.size()):
		var marker: Node3D = _event_markers[index]
		var event: Dictionary = _timeline_events[index]
		marker.visible = int(event.get("tick", 0)) <= tick


func _resolve_packet_position(frame: Dictionary) -> Vector3:
	var status: String = str(frame.get("status", "AT_NODE"))
	var node_id_variant: Variant = frame.get("current_node_id", null)
	var edge_id_variant: Variant = frame.get("edge_id", null)
	var agent_id: int = int(frame.get("agent_id", -1))

	if status == "IN_TRANSIT" and edge_id_variant != null and _edge_records_by_id.has(int(edge_id_variant)):
		var edge: Dictionary = _edge_records_by_id[int(edge_id_variant)]
		var start := Vector3(float(edge["start_x"]), float(edge["start_y"]), float(edge["start_z"]))
		var end := Vector3(float(edge["end_x"]), float(edge["end_y"]), float(edge["end_z"]))
		var remaining_ticks: float = float(frame.get("remaining_ticks", 0.0))
		var estimated_total_ticks: float = max(1.0, ceil(float(edge.get("ff_time_sec", _tick_duration_sec)) / _tick_duration_sec))
		var progress: float = clamp(1.0 - (remaining_ticks / estimated_total_ticks), 0.0, 1.0)
		return start.lerp(end, progress) + _packet_lateral_offset(start, end, agent_id) + Vector3(0.0, PACKET_ELEVATION_Y, 0.0)

	if edge_id_variant != null and _edge_records_by_id.has(int(edge_id_variant)):
		var queued_edge: Dictionary = _edge_records_by_id[int(edge_id_variant)]
		var queue_start := Vector3(float(queued_edge["start_x"]), float(queued_edge["start_y"]), float(queued_edge["start_z"]))
		var queue_end := Vector3(float(queued_edge["end_x"]), float(queued_edge["end_y"]), float(queued_edge["end_z"]))
		var queue_direction := (queue_end - queue_start).normalized()
		var queue_index: int = _positive_mod(agent_id, 5)
		var queue_offset := (-queue_direction * float(queue_index) * PACKET_QUEUE_SPACING)
		return queue_end + queue_offset + _packet_lateral_offset(queue_start, queue_end, agent_id) + Vector3(0.0, PACKET_ELEVATION_Y, 0.0)

	if node_id_variant != null and _node_positions.has(int(node_id_variant)):
		return _node_positions[int(node_id_variant)] + _packet_node_offset(agent_id) + Vector3(0.0, PACKET_ELEVATION_Y, 0.0)

	return Vector3(0.0, PACKET_HIDDEN_Y, 0.0)


func _resolve_event_position(event: Dictionary) -> Vector3:
	var edge_id_variant: Variant = event.get("edge_id", null)
	if edge_id_variant != null and _edge_records_by_id.has(int(edge_id_variant)):
		var edge: Dictionary = _edge_records_by_id[int(edge_id_variant)]
		return Vector3(
			(float(edge["start_x"]) + float(edge["end_x"])) * 0.5,
			EVENT_MARKER_HEIGHT * 0.5 + 1.4,
			(float(edge["start_z"]) + float(edge["end_z"])) * 0.5
		)

	var from_node_variant: Variant = event.get("from_node", null)
	var to_node_variant: Variant = event.get("to_node", null)
	if from_node_variant != null and _node_positions.has(int(from_node_variant)):
		var base_position: Vector3 = _node_positions[int(from_node_variant)]
		if to_node_variant != null and _node_positions.has(int(to_node_variant)):
			base_position = base_position.lerp(_node_positions[int(to_node_variant)], 0.5)
		return base_position + Vector3(0.0, EVENT_MARKER_HEIGHT * 0.5 + 1.4, 0.0)

	return Vector3(0.0, EVENT_MARKER_HEIGHT * 0.5 + 1.4, 0.0)


func _event_color_for(event: Dictionary) -> Color:
	var source: String = str(event.get("source", "hazard"))
	if source == "intervention":
		return INTERVENTION_EVENT_COLOR
	return HAZARD_EVENT_COLOR


func _update_status_label() -> void:
	var metric: Dictionary = _metric_for_tick(_current_tick)
	var play_state: String = "playing" if _playing else "paused"
	var scenario: String = str(_manifest.get("scenario_id", "unknown"))
	_status_label.text = "Scenario: %s\nBundle: %s\nTick: %d / %d (%s)\nTime: %.1fs\nActive: %s  Evacuated: %s  Trapped: %s" % [
		scenario,
		_bundle_dir.get_file(),
		_current_tick,
		_max_tick,
		play_state,
		float(_current_tick) * _tick_duration_sec,
		str(metric.get("active_agents", "-")),
		str(metric.get("evacuated", "-")),
		str(metric.get("trapped", "-")),
	]


func _update_playback_controls() -> void:
	_play_pause_button.text = "Pause" if _playing else "Play"
	_tick_value_label.text = "Tick %d / %d | %.1fs" % [
		_current_tick,
		_max_tick,
		float(_current_tick) * _tick_duration_sec,
	]
	_playback_speed_label.text = "%.2fx" % _playback_speed()
	_timeline_slider.set_value_no_signal(float(_current_tick))


func _update_event_label() -> void:
	var active_lines: Array[String] = []
	var upcoming_lines: Array[String] = []

	for event_variant in _timeline_events:
		var event: Dictionary = event_variant
		var event_tick: int = int(event.get("tick", 0))
		var prefix: String = "[%d] %s" % [event_tick, str(event.get("label", str(event.get("event_type", "event"))))]
		if event_tick <= _current_tick:
			active_lines.append(prefix)
		elif upcoming_lines.size() < 5:
			upcoming_lines.append(prefix)

	var active_text: String = "Active events\n" + ("\n".join(active_lines) if not active_lines.is_empty() else "none")
	var upcoming_text: String = "Upcoming events\n" + ("\n".join(upcoming_lines) if not upcoming_lines.is_empty() else "none")
	_event_label.text = active_text + "\n\n" + upcoming_text


func _update_inspector_label() -> void:
	if _selected_edge_id < 0:
		_inspector_label.text = "Edge inspector\n\nClick a road segment to inspect it."
		return

	if not _edge_records_by_id.has(_selected_edge_id):
		_inspector_label.text = "Edge inspector\n\nSelected edge is not available."
		return

	var edge: Dictionary = _edge_records_by_id[_selected_edge_id]
	var state: Dictionary = _edge_state_for_tick(_selected_edge_id, _current_tick)
	var history: Dictionary = _edge_history_by_id.get(_selected_edge_id, {})
	var events: Array = _edge_events_by_id.get(_selected_edge_id, [])
	var event_lines: Array[String] = []
	for event_variant in events:
		var event: Dictionary = event_variant
		event_lines.append("[%d] %s" % [
			int(event.get("tick", 0)),
			str(event.get("label", str(event.get("event_type", "event")))),
		])

	var first_tick_text: String = "none"
	if history.get("first_non_default_tick", null) != null:
		first_tick_text = str(history["first_non_default_tick"])
	var last_tick_text: String = "none"
	if history.get("last_non_default_tick", null) != null:
		last_tick_text = str(history["last_non_default_tick"])

	_inspector_label.text = "Edge inspector\n\nEdge %d\nu -> v: %d -> %d (key %d)\nLength: %.1fm\nLanes: %.1f\nSpeed: %.1f kph\nCapacity: %.1f veh/h\n\nCurrent tick %d\nOccupancy: %d\nQueue: %d\nSpeed x: %.2f\nCapacity x: %.2f\nClosed: %s\n\nHistory\nMax occupancy: %d\nMax queue: %d\nFirst non-default tick: %s\nLast non-default tick: %s\n\nEvents\n%s" % [
		_selected_edge_id,
		int(edge["u"]),
		int(edge["v"]),
		int(edge["key"]),
		float(edge["length_m"]),
		float(edge["lanes_est"]),
		float(edge["speed_kph"]),
		float(edge["capacity_veh_per_hour"]),
		_current_tick,
		int(state["occupancy"]),
		int(state["queue_count"]),
		float(state["speed_multiplier"]),
		float(state["capacity_multiplier"]),
		"yes" if bool(state["is_closed"]) else "no",
		int(history.get("max_occupancy", 0)),
		int(history.get("max_queue", 0)),
		first_tick_text,
		last_tick_text,
		"\n".join(event_lines) if not event_lines.is_empty() else "none",
	]


func _update_selected_edge_highlight() -> void:
	if _selected_edge_id < 0 or not _edge_records_by_id.has(_selected_edge_id):
		_selected_edge_mesh.visible = false
		return

	var edge: Dictionary = _edge_records_by_id[_selected_edge_id]
	var start := Vector3(float(edge["start_x"]), float(edge["start_y"]), float(edge["start_z"]))
	var end := Vector3(float(edge["end_x"]), float(edge["end_y"]), float(edge["end_z"]))
	var direction := end - start
	var length: float = max(direction.length(), 0.001)
	var width: float = _road_visual_width(edge) + 1.8
	var rotation_y: float = atan2(direction.x, direction.z)
	var basis := Basis(Vector3.UP, rotation_y).scaled(Vector3(width, ROAD_THICKNESS * 2.8, length + 0.6))
	var transform := Transform3D(basis, start.lerp(end, 0.5) + Vector3(0.0, ROAD_SURFACE_Y + 0.22, 0.0))
	_selected_edge_mesh.transform = transform
	_selected_edge_mesh.visible = true


func _edge_state_for_tick(edge_id: int, tick: int) -> Dictionary:
	var default_state: Dictionary = {
		"occupancy": 0,
		"queue_count": 0,
		"speed_multiplier": 1.0,
		"capacity_multiplier": 1.0,
		"is_closed": false,
	}
	for frame_variant in _edge_frames_by_tick.get(tick, []):
		var frame: Dictionary = frame_variant
		if int(frame["edge_id"]) == edge_id:
			return frame
	return default_state


func _handle_mouse_selection(screen_position: Vector2) -> void:
	var ground_point_variant: Variant = _screen_to_ground(screen_position)
	if ground_point_variant == null:
		return

	var ground_point: Vector3 = ground_point_variant
	var picked_edge_id: int = _pick_edge_at_ground_point(ground_point)
	if picked_edge_id >= 0:
		_selected_edge_id = picked_edge_id
	else:
		_selected_edge_id = -1
	_update_selected_edge_highlight()
	_update_inspector_label()


func _screen_to_ground(screen_position: Vector2) -> Variant:
	var ray_origin: Vector3 = _camera.project_ray_origin(screen_position)
	var ray_direction: Vector3 = _camera.project_ray_normal(screen_position)
	if abs(ray_direction.y) < 0.0001:
		return null

	var distance_to_plane: float = -ray_origin.y / ray_direction.y
	if distance_to_plane < 0.0:
		return null

	return ray_origin + ray_direction * distance_to_plane


func _pick_edge_at_ground_point(point: Vector3) -> int:
	var best_edge_id: int = -1
	var best_distance: float = INF

	for edge_id_variant in _edge_records_by_id.keys():
		var edge_id: int = int(edge_id_variant)
		var edge: Dictionary = _edge_records_by_id[edge_id]
		var start := Vector3(float(edge["start_x"]), 0.0, float(edge["start_z"]))
		var end := Vector3(float(edge["end_x"]), 0.0, float(edge["end_z"]))
		var lane_width: float = _road_pick_width(edge)
		var distance: float = _distance_point_to_segment_xz(point, start, end)
		if distance <= lane_width and distance < best_distance:
			best_distance = distance
			best_edge_id = edge_id

	return best_edge_id


func _distance_point_to_segment_xz(point: Vector3, start: Vector3, end: Vector3) -> float:
	var point_2d := Vector2(point.x, point.z)
	var start_2d := Vector2(start.x, start.z)
	var end_2d := Vector2(end.x, end.z)
	var segment := end_2d - start_2d
	var segment_length_squared: float = segment.length_squared()
	if segment_length_squared <= 0.0001:
		return point_2d.distance_to(start_2d)

	var t: float = clamp((point_2d - start_2d).dot(segment) / segment_length_squared, 0.0, 1.0)
	var projection := start_2d + segment * t
	return point_2d.distance_to(projection)


func _metric_for_tick(tick: int) -> Dictionary:
	if tick >= 0 and tick < _tick_metrics.size():
		return _tick_metrics[tick]
	return {}


func _toggle_playback() -> void:
	_playing = not _playing
	_update_playback_controls()
	_update_status_label()


func _step_back() -> void:
	_playing = false
	_render_tick(max(_current_tick - 1, 0))


func _step_forward() -> void:
	_playing = false
	_render_tick(min(_current_tick + 1, _max_tick))


func _decrease_speed() -> void:
	_playback_speed_index = max(0, _playback_speed_index - 1)
	_update_playback_controls()


func _increase_speed() -> void:
	_playback_speed_index = min(PLAYBACK_SPEEDS.size() - 1, _playback_speed_index + 1)
	_update_playback_controls()


func _on_timeline_slider_changed(value: float) -> void:
	_playing = false
	_render_tick(int(value))


func _playback_speed() -> float:
	return float(PLAYBACK_SPEEDS[_playback_speed_index])


func _configure_environment() -> void:
	var environment := Environment.new()
	environment.background_mode = Environment.BG_COLOR
	environment.background_color = MAP_BACKGROUND_COLOR
	environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	environment.ambient_light_color = Color(1.0, 1.0, 1.0, 1.0)
	environment.ambient_light_energy = 1.0
	_world_environment.environment = environment


func _make_unshaded_vertex_material(transparent: bool = false) -> StandardMaterial3D:
	var material := StandardMaterial3D.new()
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	material.vertex_color_use_as_albedo = true
	material.albedo_color = Color(1.0, 1.0, 1.0, 1.0)
	material.cull_mode = BaseMaterial3D.CULL_DISABLED
	if transparent:
		material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	return material


func _road_visual_width(edge: Dictionary) -> float:
	var lane_estimate: float = max(1.0, float(edge.get("lanes_est", 1.0)))
	return clamp(lane_estimate * ROAD_WIDTH_PER_LANE, ROAD_WIDTH_MIN, ROAD_WIDTH_MAX)


func _road_pick_width(edge: Dictionary) -> float:
	var lane_estimate: float = max(1.0, float(edge.get("lanes_est", 1.0)))
	return clamp(lane_estimate * ROAD_PICK_WIDTH_PER_LANE, ROAD_PICK_WIDTH_MIN, ROAD_PICK_WIDTH_MAX)


func _node_visual_size(node_id: int) -> float:
	var degree: int = int(_node_degree_by_id.get(node_id, 0))
	return clamp(0.70 + float(degree) * 0.12, NODE_SIZE_MIN, NODE_SIZE_MAX)


func _packet_lateral_offset(start: Vector3, end: Vector3, agent_id: int) -> Vector3:
	var edge_direction := end - start
	edge_direction.y = 0.0
	if edge_direction.length() <= 0.001:
		return Vector3.ZERO

	var lateral := Vector3(-edge_direction.z, 0.0, edge_direction.x).normalized()
	var lateral_slot: int = _positive_mod(agent_id, 3) - 1
	return lateral * float(lateral_slot) * PACKET_LATERAL_SPACING


func _packet_node_offset(agent_id: int) -> Vector3:
	var ring_slot: int = _positive_mod(agent_id, 6)
	var radius: float = 1.1 + float(_positive_mod(agent_id, 3)) * 0.45
	var angle: float = (TAU / 6.0) * float(ring_slot)
	return Vector3(cos(angle) * radius, 0.0, sin(angle) * radius)


func _positive_mod(value: int, divisor: int) -> int:
	return int(((value % divisor) + divisor) % divisor)


func _resolve_bundle_dir() -> String:
	var from_args: String = _get_user_arg_value("--bundle")
	if not from_args.is_empty():
		return _resolve_path_to_absolute(from_args)

	return _find_latest_replay_bundle()


func _find_latest_replay_bundle() -> String:
	var replay_root: String = _repo_root().path_join("outputs").path_join("replay")
	var dir := DirAccess.open(replay_root)
	if dir == null:
		return ""

	var candidates: Array[String] = []
	dir.list_dir_begin()
	while true:
		var entry: String = dir.get_next()
		if entry.is_empty():
			break
		if dir.current_is_dir() and entry.begins_with("run_"):
			candidates.append(entry)
	dir.list_dir_end()

	if candidates.is_empty():
		return ""

	candidates.sort()
	return replay_root.path_join(candidates[-1])


func _repo_root() -> String:
	var absolute_res: String = ProjectSettings.globalize_path("res://").trim_suffix("/")
	var repo_root: String = absolute_res
	for _i in range(4):
		repo_root = repo_root.get_base_dir()
	return repo_root


func _resolve_path_to_absolute(path_value: String) -> String:
	if path_value.is_absolute_path():
		return path_value
	return _repo_root().path_join(path_value)


func _get_user_arg_value(flag: String) -> String:
	var user_args: PackedStringArray = OS.get_cmdline_user_args()
	for index in range(user_args.size() - 1):
		if user_args[index] == flag:
			return str(user_args[index + 1])
	return ""


func _index_by_tick(records: Array) -> Dictionary:
	var indexed := {}
	for record_variant in records:
		var record: Dictionary = record_variant
		var tick: int = int(record["tick"])
		if not indexed.has(tick):
			indexed[tick] = []
		indexed[tick].append(record)
	return indexed


func _load_json(path: String) -> Variant:
	var file := FileAccess.open(path, FileAccess.READ)
	if file == null:
		push_error("Failed to open JSON file: %s" % path)
		return {}

	var parsed: Variant = JSON.parse_string(file.get_as_text())
	if parsed == null:
		push_error("Failed to parse JSON file: %s" % path)
		return {}
	return parsed


func _fail_with_message(message: String) -> void:
	_status_label.text = message
	push_error(message)
