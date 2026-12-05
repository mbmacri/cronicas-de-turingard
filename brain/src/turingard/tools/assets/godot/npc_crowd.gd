# Compose NPCs from recipes in Godot, measure the frame and save a screenshot.
# Usage, from a Godot project prepared by `npc-godot-kit` (res://npc_kit.json):
#   xvfb-run -a godot --rendering-driver opengl3 --resolution 1280x720 \
#     --script res://npc_crowd.gd -- stylized out.png 30 [close]
# Prints one JSON line: NPCs, primitives, draw calls, objects, memory, fps (software
# rendering here: fps are only a reference).
extends SceneTree

const NPC := preload("res://turingard_npc.gd")

var _frames := 0
var _out := ""
var _look := ""
var _count := 0
var _t0 := 0


func _init() -> void:
	var args := OS.get_cmdline_user_args()
	_look = args[0]
	_out = args[1]
	_count = int(args[2]) if args.size() > 2 else 30
	var close := args.size() > 3 and args[3] == "close"
	var kit: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://npc_kit.json"))
	var look: Dictionary = kit["looks"][_look]
	var world := Node3D.new()
	get_root().add_child(world)
	_t0 = Time.get_ticks_msec()
	var recipes: Array = kit["recipes"]
	var cols := 10 if _count > 10 else _count
	for i in _count:
		var npc: Node3D = NPC.compose(recipes[i % recipes.size()], "res://npc/" + _look, "res://items",
			kit["palette"], look["index"], look.get("kit", {}))
		npc.position = Vector3((i % cols - (cols - 1) / 2.0) * 0.85, 0, -int(i / cols) * 1.35)
		world.add_child(npc)
	var compose_ms := Time.get_ticks_msec() - _t0
	print(JSON.stringify({"compose_ms": compose_ms}))
	var env := WorldEnvironment.new()
	env.environment = Environment.new()
	var sky_mat := ProceduralSkyMaterial.new()
	sky_mat.sky_top_color = Color(0.32, 0.42, 0.55)
	sky_mat.sky_horizon_color = Color(0.7, 0.72, 0.7)
	sky_mat.ground_horizon_color = Color(0.45, 0.45, 0.4)
	sky_mat.ground_bottom_color = Color(0.15, 0.15, 0.13)
	var sky := Sky.new()
	sky.sky_material = sky_mat
	env.environment.sky = sky
	env.environment.background_mode = Environment.BG_SKY
	env.environment.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	env.environment.ambient_light_energy = 0.8
	env.environment.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	world.add_child(env)
	var key := DirectionalLight3D.new()
	key.rotation_degrees = Vector3(-38, 35, 0)
	key.light_energy = 1.5
	key.shadow_enabled = true
	world.add_child(key)
	var ground := MeshInstance3D.new()
	var plane := PlaneMesh.new()
	plane.size = Vector2(30, 30)
	ground.mesh = plane
	var gmat := StandardMaterial3D.new()
	gmat.albedo_color = Color(0.2, 0.24, 0.21)
	ground.material_override = gmat
	world.add_child(ground)
	var cam := Camera3D.new()
	cam.fov = 35
	world.add_child(cam)
	var rows := ceili(float(_count) / cols)
	if close:
		cam.look_at_from_position(Vector3(0.6, 1.25, 3.0 + cols * 0.25), Vector3(0, 0.95, 0))
	else:
		var depth := (rows - 1) * 1.35
		cam.look_at_from_position(Vector3(0, 6.5, 9.5), Vector3(0, 0.5, -depth / 2.0))


func _process(_delta: float) -> bool:
	_frames += 1
	if _frames == 40:
		var m := {
			"look": _look,
			"instance_uniforms": NPC.use_instance_uniforms,
			"npcs": _count,
			"primitives": Performance.get_monitor(Performance.RENDER_TOTAL_PRIMITIVES_IN_FRAME),
			"draw_calls": Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME),
			"objects": Performance.get_monitor(Performance.RENDER_TOTAL_OBJECTS_IN_FRAME),
			"video_mem_mb": Performance.get_monitor(Performance.RENDER_VIDEO_MEM_USED) / 1048576.0,
			"static_mem_mb": Performance.get_monitor(Performance.MEMORY_STATIC) / 1048576.0,
			"fps": Performance.get_monitor(Performance.TIME_FPS),
		}
		print(JSON.stringify(m))
		get_root().get_texture().get_image().save_png(_out)
		return true
	return false
