# Written by Kristupas
extends Control

signal file_selected(path: String)


@onready var file_path_input: LineEdit = $LineEdit
@onready var browse_button: Button = $Button
@onready var file_dialog: FileDialog = $FileDialog

func _ready() -> void:
	file_path_input.placeholder_text = "Select a file"
	file_dialog.title = "Select a file"
	file_dialog.file_mode = FileDialog.FILE_MODE_OPEN_FILE
	file_dialog.access = FileDialog.ACCESS_FILESYSTEM
	file_dialog.filters = PackedStringArray(["*.json ; JSON Files"])

	browse_button.pressed.connect(_on_browse_pressed)
	file_dialog.file_selected.connect(_on_file_selected)

func _on_browse_pressed() -> void:
	file_dialog.popup_centered(Vector2i(900, 600))
	
func _on_file_selected(path: String) -> void:
	set_selected_file(path)
	file_selected.emit(path)

func set_selected_file(path: String) -> void:
	file_path_input.text = path
	file_path_input.caret_column = file_path_input.text.length()

func get_selected_file() -> String:
	return file_path_input.text

func clear() -> void:
	file_path_input.clear()
