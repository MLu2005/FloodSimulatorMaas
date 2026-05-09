# Written by Kristupas
extends Node3D

@export var move_speed: float = 40.0
@export var zoom_speed: float = 1.2
@export var min_zoom: float = 5.0
@export var max_zoom: float = 2000.0

@export var camera: Camera3D
var yaw_degrees: float = 0.0
var pitch_degrees: float = -60.0
var zoom_distance: float = 300.0
var is_rotating: bool = false

func _ready() -> void:
	camera.projection = Camera3D.PROJECTION_PERSPECTIVE
	camera.fov = 45.0
	yaw_degrees = rotation_degrees.y
	pitch_degrees = clamp(pitch_degrees, -85.0, -15.0)
	_update_camera()


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventMouseButton:
		if event.button_index == MOUSE_BUTTON_RIGHT:
			is_rotating = event.pressed

		if event.button_index == MOUSE_BUTTON_WHEEL_UP and event.pressed:
			zoom_distance = clamp(zoom_distance - 40.0,min_zoom,max_zoom)
			_update_camera()

		if event.button_index == MOUSE_BUTTON_WHEEL_DOWN and event.pressed:
			zoom_distance = clamp(zoom_distance + 40.0,min_zoom,max_zoom)
			_update_camera()

	if event is InputEventMouseMotion and is_rotating:
		yaw_degrees -= event.relative.x * 0.01 * 10.0
		pitch_degrees -= event.relative.y * 0.08
		pitch_degrees = clamp(
			pitch_degrees,
			-85.0,
			-15.0
		)

		_update_camera()


func _process(delta: float) -> void:
	var input_dir := Vector2.ZERO

	if Input.is_key_pressed(KEY_W):
		input_dir.y += 1.0
	if Input.is_key_pressed(KEY_S):
		input_dir.y -= 1.0
	if Input.is_key_pressed(KEY_A):
		input_dir.x -= 1.0
	if Input.is_key_pressed(KEY_D):
		input_dir.x += 1.0

	if input_dir == Vector2.ZERO:
		return

	input_dir = input_dir.normalized()

	var yaw_rad := deg_to_rad(yaw_degrees)
	### LLM ASSISTED START
	var forward := Vector3(-sin(yaw_rad),0.0,-cos(yaw_rad))
	var right := Vector3(cos(yaw_rad),0.0,-sin(yaw_rad))
	### LLM ASSISTED END
	var move_dir := right * input_dir.x + forward * input_dir.y
	var current_move_speed: float = clampf(
		move_speed + zoom_distance * zoom_speed,
		20.0,
		1200.0
	)
	global_position += move_dir * current_move_speed * delta


func _update_camera() -> void:
	rotation_degrees = Vector3(0.0, yaw_degrees, 0.0)
	var pitch_rad := deg_to_rad(pitch_degrees)
### LLM ASSISTED START
	camera.position = Vector3(
		0.0,
		sin(-pitch_rad) * zoom_distance,
		cos(pitch_rad) * zoom_distance
	)
### LLM ASSISTED END
	camera.rotation_degrees = Vector3(pitch_degrees, 0.0, 0.0)
