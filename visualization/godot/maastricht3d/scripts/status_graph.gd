# Written by Kristupas
extends Control

const BAR_GAP = 8.0
const LABEL_HEIGHT: float = 22.0
const TOP_PADDING: float = 12.0
const BOTTOM_PADDING: float = 34.0
const SIDE_PADDING: float = 12.0

# TODO make the markers have the same colors
var default_status_colors: Dictionary = {
	"IN_TRANSIT": Color(0.1, 0.65, 1.0, 1.0),
	"IN_QUEUE": Color(1.0, 0.75, 0.15, 1.0),
	"ARRIVED": Color(0.2, 1.0, 0.35, 1.0),
	"WAITING": Color(1.0, 0.35, 0.2, 1.0)
}

var generated_status_colors: Dictionary = {}
var status_counts: Dictionary = {}

func set_status_counts(new_counts: Dictionary) -> void:
	status_counts = new_counts
	queue_redraw()
	
	
func _draw() -> void:
	draw_rect(Rect2(Vector2.ZERO, size), Color(0.05, 0.05, 0.05, 0.75), true)

	if status_counts.is_empty():
		draw_string(
			ThemeDB.fallback_font,
			Vector2(12.0, 28.0),
			"No status data"
		)
		return

	var statuses: Array = status_counts.keys()
	statuses.sort()

	var max_count: int = 1

	for status_variant: Variant in statuses:
		var count: int = int(status_counts[status_variant])
		max_count = maxi(max_count,count)
	var count_text_height: float = 18.0
	var graph_top: float = TOP_PADDING + count_text_height
	var graph_bottom: float =size.y-BOTTOM_PADDING
	var graph_width:float = size.x - SIDE_PADDING * 2.0
	var graph_height: float = graph_bottom - graph_top
	var bar_count: int = statuses.size()
	var bar_width: float = (graph_width - BAR_GAP * float(bar_count - 1)) / float(bar_count)
	bar_width = maxf(bar_width, 4.0)
	for i: int in range(bar_count):
		var status: String = str(statuses[i])
		var count: int = int(status_counts[status])
		var normalized: float = float(count) / float(max_count)
		var bar_height: float = graph_height * normalized
		var x: float = SIDE_PADDING+ float(i) * (bar_width + BAR_GAP)
		var y: float = graph_bottom - bar_height
		var bar_rect := Rect2(
			Vector2(x, y),
			Vector2(bar_width, bar_height)
		)
		draw_rect(bar_rect, _color_for_status(status), true)
		var count_text_position := Vector2(
			x,
			maxf(TOP_PADDING + 12.0, y - 4.0)
		)
		draw_string(
			ThemeDB.fallback_font,
			count_text_position,
			str(count)
		)
		draw_string(
			ThemeDB.fallback_font,
			Vector2(x, size.y - 10.0),
			status,
		)


func _color_for_status(status: String) -> Color:
	if default_status_colors.has(status):
		return default_status_colors[status] as Color
	if generated_status_colors.has(status):
		return generated_status_colors[status] as Color
	var generated_color: Color = _generate_color_from_text(status)
	generated_status_colors[status] = generated_color
	return generated_color


### LLM ASSISTED START
func _generate_color_from_text(text: String) -> Color:
	var hash_value: int = 0
	for i: int in range(text.length()):
		hash_value = int((hash_value * 31 + text.unicode_at(i)) & 0x7fffffff)
	var hue: float = float(hash_value % 360) / 360.0
	return Color.from_hsv(hue, 0.65, 0.95, 1.0)
### LLM ASSISTED END
