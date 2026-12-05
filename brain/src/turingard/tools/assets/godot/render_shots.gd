# Render screenshots of a generated model in Godot (validates the look in the real engine).
# Usage, from a Godot project holding the model and turingard_model.gd:
#   xvfb-run -a godot --rendering-driver opengl3 --resolution 900x900 \
#     --script res://render_shots.gd -- res://models/hero_hd.glb out.png \
#     age=0.0 variants=eye_lost anim=idle time=0.0 yaw=25 textures=/abs/dir \
#     equip=grip_r:res://models/items/sword.glb,shield_l:res://models/items/shield.glb
# `textures` points at the folder with the age textures listed in the model metadata;
# the skin is swapped to the closest age stage (a blending ShaderMaterial is the next step).
extends SceneTree

const TM := preload("res://turingard_model.gd")

var _frames := 0
var _out := ""


func _init() -> void:
	var args := OS.get_cmdline_user_args()
	var opts := {"age": "0", "variants": "", "anim": "idle", "time": "0", "yaw": "25", "textures": "", "equip": ""}
	for a in args.slice(2):
		var kv := a.split("=", true, 1)
		opts[kv[0]] = kv[1] if kv.size() > 1 else ""
	_out = args[1]
	var world := Node3D.new()
	get_root().add_child(world)
	var model: Node3D = (load(args[0]) as PackedScene).instantiate()
	world.add_child(model)
	var age := float(opts["age"])
	var active: Array = TM.default_variants(model)
	for v in String(opts["variants"]).split(",", false):
		if not active.has(v):
			active.append(v)
	TM.apply_variants(model, active)
	for pair in String(opts["equip"]).split(",", false):
		var slot_item := pair.split(":", true, 1)
		TM.equip(model, load(slot_item[1]) as PackedScene, slot_item[0])
	TM.apply_age(model, age)
	_apply_age_textures(model, age, String(opts["textures"]))
	for player in model.find_children("*", "AnimationPlayer", true, false):
		var p := player as AnimationPlayer
		p.play(String(opts["anim"]))
		p.seek(float(opts["time"]), true)
		p.pause()
	var env := WorldEnvironment.new()
	env.environment = Environment.new()
	# A procedural sky gives metals (mail, steel) something to reflect.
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
	env.environment.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	env.environment.ambient_light_energy = 0.8
	env.environment.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	world.add_child(env)
	var key := DirectionalLight3D.new()
	key.rotation_degrees = Vector3(-38, 35, 0)
	key.light_energy = 1.6
	key.shadow_enabled = true
	world.add_child(key)
	var rim := DirectionalLight3D.new()
	rim.rotation_degrees = Vector3(-20, -150, 0)
	rim.light_energy = 0.7
	rim.light_color = Color(0.75, 0.85, 1.0)
	world.add_child(rim)
	var ground := MeshInstance3D.new()
	var plane := PlaneMesh.new()
	plane.size = Vector2(8, 8)
	ground.mesh = plane
	var gmat := StandardMaterial3D.new()
	gmat.albedo_color = Color(0.2, 0.24, 0.21)
	ground.material_override = gmat
	world.add_child(ground)
	var cam := Camera3D.new()
	cam.fov = 35
	world.add_child(cam)
	var yaw := deg_to_rad(float(opts["yaw"]))
	var target := Vector3(0, 0.95, 0)
	cam.look_at_from_position(target + Vector3(sin(yaw), 0.12, cos(yaw)) * 3.6, target)


func _apply_age_textures(model: Node, age: float, folder: String) -> void:
	if folder == "":
		return
	var age_meta = TM.metadata(model).get("age")
	if age_meta == null or not age_meta.has("textures"):
		return
	var stage := "young" if age < 0.25 else ("mature" if age < 0.75 else "old")
	var swapped := 0
	for material_name in age_meta["textures"]:
		var rel: String = age_meta["textures"][material_name][stage]
		var image := Image.load_from_file(folder.path_join(rel))
		if image == null:
			continue
		var tex := ImageTexture.create_from_image(image)
		for m: MeshInstance3D in model.find_children("*", "MeshInstance3D", true, false):
			for s in m.mesh.get_surface_count():
				var mat := m.get_active_material(s)
				if mat is StandardMaterial3D and mat.resource_name == material_name:
					var copy: StandardMaterial3D = mat.duplicate()
					copy.albedo_texture = tex
					m.set_surface_override_material(s, copy)
					swapped += 1
		print("age texture %s/%s -> %d surfaces" % [material_name, stage, swapped])


func _process(_delta: float) -> bool:
	_frames += 1
	if _frames == 20:
		get_root().get_texture().get_image().save_png(_out)
		return true
	return false
