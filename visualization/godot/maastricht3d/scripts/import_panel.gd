# Written by Kristupas
extends Control

@export var file_chooser: Control
@export var import_button: Button
@export var import_status_label: Label
@export var play_pause_button: Button
@export var simulation_slider: HSlider
@export var agent_visualizer: Node3D
@export var simulation_info_label: RichTextLabel
@export var status_graph: Control

var imported_data: Dictionary = {}
var is_importing: bool = false
var is_dragging_slider: bool = false
func _ready() -> void:
	simulation_info_label.text = "No simulation loaded."	
	play_pause_button.text = "PLAY"
	import_status_label.text = "Select a simulation file."
	play_pause_button.disabled = true
	
	simulation_slider.editable = false
	simulation_slider.min_value = 0
	simulation_slider.max_value = 0
	simulation_slider.step = 1
	simulation_slider.value = 0
	
	import_button.pressed.connect(_on_import_pressed)
	play_pause_button.pressed.connect(_on_play_pause_pressed)
	simulation_slider.drag_started.connect(_on_slider_drag_started)
	simulation_slider.drag_ended.connect(_on_slider_drag_ended)
	simulation_slider.value_changed.connect(_on_slider_value_changed)


func _process(_delta: float) -> void:
	var frame_count: int = agent_visualizer.frames.size()
	if frame_count == 0:
		simulation_info_label.text = "No simulation loaded."
		status_graph.set_status_counts({})
		return

	if not is_dragging_slider:
		var current_frame: int = int(agent_visualizer.current_frame_index)
		simulation_slider.value = current_frame

	simulation_info_label.text = str(agent_visualizer.get_current_frame_summary())

	var counts = agent_visualizer.get_status_counts()
	status_graph.set_status_counts(counts)
	
	
func _on_import_pressed() -> void:
	if is_importing:
		return
	var path: String = file_chooser.get_selected_file()
	if path.is_empty():
		_set_status("NO FILE SELECTED", true)
		return
	await _import_file(path)


func _import_file(path: String) -> void:
	is_importing = true
	import_button.disabled = true
	play_pause_button.disabled = true
	simulation_slider.editable = false
	_set_status("IMPORTING.", false)
	await get_tree().create_timer(0.15).timeout
	_set_status("IMPORTING..", false)
	await get_tree().create_timer(0.15).timeout
	_set_status("IMPORTING...", false)
	await get_tree().create_timer(0.15).timeout
	if not FileAccess.file_exists(path):
		_set_status("IMPORT FAILED: FILE NOT FOUND", true)
		_finish_import()
		return
	var file_text: String = FileAccess.get_file_as_string(path)
	if file_text.is_empty():
		_set_status("IMPORT FAILED: FILE IS EMPTY", true)
		_finish_import()
		return

	var json := JSON.new()
	var parse_error: Error = json.parse(file_text)
	if parse_error != OK:
		var message: String = "IMPORT FAILED: JSON ERROR LINE %d" % json.get_error_line()
		_set_status(message, true)
		_finish_import()
		return

	var result: Variant = json.data
	imported_data = result as Dictionary

### LLM ASSISTED START
	if not imported_data.has("frames"):
		_set_status("IMPORT FAILED: MISSING frames", true)
		_finish_import()
		return

	var frames: Array = imported_data["frames"] as Array

	if frames.is_empty():
		_set_status("IMPORT FAILED: frames IS EMPTY", true)
		_finish_import()
		return

	_set_status("LOADED %d FRAMES" % frames.size(), false)
	await get_tree().create_timer(0.25).timeout

	if agent_visualizer == null:
		_set_status("IMPORT FAILED: AgentVisualizer not assigned", true)
		_finish_import()
		return

	if not agent_visualizer.has_method("load_simulation"):
		_set_status("IMPORT FAILED: AgentVisualizer missing load_simulation()", true)
		_finish_import()
		return
### LLM ASSISTED END

	agent_visualizer.load_simulation(imported_data)
	simulation_slider.min_value = 0
	simulation_slider.max_value = frames.size() - 1
	simulation_slider.step = 1
	simulation_slider.value = 0
	simulation_slider.editable = true
	play_pause_button.disabled = false
	play_pause_button.text = "PLAY"
	_set_status("IMPORTED", false)
	simulation_info_label.text = "No simulation loaded."
	simulation_info_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_finish_import()


func _finish_import() -> void:
	import_button.disabled = false
	is_importing = false

func _on_play_pause_pressed() -> void:
	var frame_count: int = int(agent_visualizer.frames.size())
	if frame_count <= 1:
		return

	var playing: bool = bool(agent_visualizer.toggle_play_pause())
	if playing:
		play_pause_button.text = "PAUSE"
	else:
		play_pause_button.text = "PLAY"


func _on_slider_drag_started() -> void:
	is_dragging_slider = true
	agent_visualizer.pause()
	play_pause_button.text = "PLAY"


func _on_slider_drag_ended(_value_changed: bool) -> void:
	is_dragging_slider = false
	agent_visualizer.seek_to_frame(int(simulation_slider.value))


func _on_slider_value_changed(value: float) -> void:
	if not is_dragging_slider:
		return
	agent_visualizer.seek_to_frame(int(value))

func _set_status(text: String, is_error: bool) -> void:
	import_status_label.text =text
	if is_error:
		import_status_label.modulate =Color(1.0, 0.25, 0.25, 1.0)
	else:
		import_status_label.modulate =Color(0.4, 1.0, 0.4, 1.0)
