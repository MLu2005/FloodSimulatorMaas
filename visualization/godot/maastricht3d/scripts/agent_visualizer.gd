# Written by Kristupas
extends Node3D

@export var agent_scene: PackedScene

@export var speed: float = 10.0
@export var y_offset: float = 1.5

# we use reference points.
# so., i have defined 2 points
# and know their real world coordinates.
# then we interpolate everything else.
@export var point_1: Node3D
@export var point_2: Node3D
var point_1_latitude: float = 50.827232
var point_1_longitude: float = 5.777071
var point_2_latitude: float = 50.861954
var point_2_longitude: float = 5.662723

var frames: Array = []
var agents_by_id: Dictionary = {}

var current_frame_index: int = 0
var frame_timer: float = 0.0
var is_playing: bool = false


func load_simulation(data: Dictionary) -> void:
	clear_agents()

	frames = data.get("frames", []) as Array
	current_frame_index = 0
	frame_timer = 0.0

	if frames.is_empty():
		return

	_create_agents()
	_apply_frame(0)
	print("imported simulation")

func _process(delta: float) -> void:
	if not is_playing:
		return
	if frames.size() <= 1:
		return
	frame_timer += delta * speed
	while frame_timer >= 1.0:
		frame_timer -= 1.0
		current_frame_index += 1

		if current_frame_index >= frames.size() - 1:
			current_frame_index = frames.size() - 1
			is_playing = false
			_apply_frame(current_frame_index)
			return

	var next_frame_index: int = current_frame_index + 1

	# when reaches end, stop.
	if next_frame_index >= frames.size():
		next_frame_index = frames.size() - 1

	_interpolate_frames(current_frame_index, next_frame_index, frame_timer)

func seek_to_frame(frame_index: int) -> void:
	if frames.is_empty():
		return

	current_frame_index = clampi(frame_index, 0, frames.size() - 1)
	frame_timer = 0.0
	_apply_frame(current_frame_index)



func play() -> void:
	is_playing = true

func pause() -> void:
	is_playing = false

func toggle_play_pause() -> bool:
	is_playing = not is_playing
	return is_playing

func restart() -> void:
	current_frame_index = 0
	frame_timer = 0.0

	if not frames.is_empty():
		_apply_frame(0)


func _create_agents() -> void:
	var first_frame: Dictionary = frames[0] as Dictionary
	var agents: Array = first_frame.get("agents", []) as Array

	for agent_data_variant: Variant in agents:
		var agent_data: Dictionary = agent_data_variant as Dictionary
		var agent_id: int = int(agent_data.get("agent_id", -1))
		var agent_node: Node3D = agent_scene.instantiate()
		add_child(agent_node)
		agents_by_id[agent_id] = agent_node


func _create_agent_node(agent_id: int) -> Node3D:
	var node_3d := agent_scene.instantiate()
	node_3d.name = "Agent_%d" % agent_id
	return node_3d


func _apply_frame(frame_index: int) -> void:
	var frame: Dictionary = frames[frame_index] as Dictionary
	var agents: Array = frame.get("agents", []) as Array

	for agent_data_variant: Variant in agents:
		var agent_data = agent_data_variant as Dictionary
		var agent_id: int = int(agent_data.get("agent_id", -1))
		if agent_id == -1:
			continue
		var agent_node: Node3D =_get_or_create_agent(agent_id)
		var pos: Vector3 =_agent_data_to_world_position(agent_data)

		agent_node.global_position = pos


func _interpolate_frames(from_index: int, to_index: int, t: float) -> void:
	var from_agents: Dictionary = _build_agent_lookup(frames[from_index] as Dictionary)
	var to_agents: Dictionary = _build_agent_lookup(frames[to_index] as Dictionary)

	for agent_id_variant: Variant in to_agents.keys():
		var agent_id: int = int(agent_id_variant)
		var to_agent: Dictionary = to_agents[agent_id] as Dictionary

		var agent_node: Node3D = _get_or_create_agent(agent_id)

		if from_agents.has(agent_id):
			var from_agent: Dictionary = from_agents[agent_id] as Dictionary

			var from_pos: Vector3 = _agent_data_to_world_position(from_agent)
			var to_pos: Vector3 = _agent_data_to_world_position(to_agent)

			agent_node.global_position = from_pos.lerp(to_pos, t)

		else:
			agent_node.global_position = _agent_data_to_world_position(to_agent)


func _agent_data_to_world_position(agent_data: Dictionary) -> Vector3:
	if agent_data.has("x") and agent_data.has("z"):
		return Vector3(
			float(agent_data.get("x", 0.0)),
			float(agent_data.get("y", 0.0)) + y_offset,
			float(agent_data.get("z", 0.0))
		)

	var latitude: float = float(agent_data.get("latitude", 0.0))
	var longitude: float = float(agent_data.get("longitude", 0.0))

	return _lat_lon_to_world(latitude, longitude)


### LLM ASSISTED START
func _lat_lon_to_world(latitude: float, longitude: float) -> Vector3:
	var world_a: Vector3 = point_1.global_position
	var world_b: Vector3 = point_2.global_position

	var lon_range: float = point_2_longitude - point_1_longitude
	var lat_range: float = point_2_latitude - point_1_latitude

	var tx: float = 0.0
	var tz: float = 0.0

	if absf(lon_range) > 0.0000001:
		tx = (longitude - point_1_longitude) / lon_range

	if absf(lat_range) > 0.0000001:
		tz = (latitude - point_1_latitude) / lat_range

	var world_x: float = lerpf(world_a.x, world_b.x, tx)
	var world_z: float = lerpf(world_a.z, world_b.z, tz)

	return Vector3(world_x, y_offset, world_z)
### LLM ASSISTED END

func _build_agent_lookup(frame: Dictionary) -> Dictionary:
	var lookup: Dictionary = {}
	var agents: Array = frame.get("agents", []) as Array

	for agent_data_variant: Variant in agents:
		var agent_data: Dictionary = agent_data_variant as Dictionary
		var agent_id: int = int(agent_data.get("agent_id", -1))

		if agent_id != -1:
			lookup[agent_id] = agent_data

	return lookup


func _get_or_create_agent(agent_id: int) -> Node3D:
	if agents_by_id.has(agent_id):
		return agents_by_id[agent_id] as Node3D

	var agent_node: Node3D = _create_agent_node(agent_id)
	add_child(agent_node)

	agents_by_id[agent_id] = agent_node
	return agent_node


func clear_agents() -> void:
	for child: Node in get_children():
		child.queue_free()

	agents_by_id.clear()
	frames.clear()
	current_frame_index = 0
	frame_timer = 0.0
	is_playing = false


func get_current_frame_data() -> Dictionary:
	if frames.is_empty():
		return {}
	var safe_index: int = clampi(current_frame_index, 0, frames.size() - 1)
	return frames[safe_index] as Dictionary


func get_current_tick() -> int:
	if frames.is_empty():
		return 0

	var frame: Dictionary = get_current_frame_data()
	return int(frame.get("tick", current_frame_index))


func get_current_agent_count() -> int:
	var frame: Dictionary = get_current_frame_data()
	var agents: Array = frame.get("agents", []) as Array
	return agents.size()


func get_status_counts() -> Dictionary:
	var counts: Dictionary = {}
	if frames.is_empty():
		return counts
	var frame: Dictionary = get_current_frame_data()
	var agents: Array = frame.get("agents", []) as Array

	for agent_variant: Variant in agents:
		var agent: Dictionary = agent_variant as Dictionary
		var status: String = str(agent.get("status", "UNK"))
		if not counts.has(status):
			counts[status] = 0
		counts[status] = int(counts[status]) + 1

	return counts

func get_current_frame_summary() -> String:
	if frames.is_empty():
		return "No simulation loaded."
	var frame: Dictionary = get_current_frame_data()
	var agents: Array = frame.get("agents", []) as Array
	var lines: PackedStringArray = PackedStringArray()
	lines.append("Frame: %d / %d" % [
		current_frame_index + 1,
		frames.size()
	])
	lines.append("Agents: %d" % agents.size())
	return "\n".join(lines)
