# Reference implementation: compose an NPC from an appearance recipe and the shared assets
# of one look (assets/npc/<look>/, see npc_build.py). Mirrors the three.js NPC viewer.
# Copy into client/ when the Godot project starts.
#
#   var npc := TuringardNPC.compose(recipe, "res://npc/stylized", "res://items", palette)
#   add_child(npc)
#
# Pieces (garments, hair, beards) are separate scenes sharing the humanoid skeleton: their
# meshes are moved under the body's Skeleton3D and every mesh gets the same blend shape
# weights. Materials are shared per texture; the per-NPC look goes into instance uniforms.
class_name TuringardNPC
extends RefCounted

const SHADER := preload("res://npc.gdshader")
const DIRT_HEIGHT := {"mud": 0.75, "soot": 1.6, "flour": 1.4, "blood": 1.3}

## Per-instance uniforms keep one material per texture for every NPC, but Godot reserves a
## 16-slot block per instance in a scene-wide buffer: 4096 slots in the Compatibility
## renderer (~256 meshes, ~20 NPCs). There, fall back to one material copy per mesh.
static var use_instance_uniforms := RenderingServer.get_current_rendering_method() != "gl_compatibility"
static var _fallback_shader: Shader = null

static var _scenes := {}
static var _materials := {}
static var _textures := {}


static func _scene(path: String) -> PackedScene:
	if not _scenes.has(path):
		_scenes[path] = load(path)
	return _scenes[path]


static func _texture(path: String) -> Texture2D:
	if path == "":
		return null
	if not _textures.has(path):
		_textures[path] = load(path)
	return _textures[path]


## One ShaderMaterial per texture combination, shared by every NPC.
static func material(albedo := "", uv_scale := 1.0, roughness := 0.9, alpha := 0.0,
		heraldry := "", beard := "") -> ShaderMaterial:
	var key := "%s|%s|%s|%s|%s|%s" % [albedo, uv_scale, roughness, alpha, heraldry, beard]
	if not _materials.has(key):
		var m := ShaderMaterial.new()
		m.shader = SHADER
		var tex := _texture(albedo)
		m.set_shader_parameter("use_albedo", tex != null)
		if tex != null:
			m.set_shader_parameter("albedo_tex", tex)
		m.set_shader_parameter("uv_scale", uv_scale)
		m.set_shader_parameter("roughness_value", roughness)
		m.set_shader_parameter("alpha_scissor", alpha)
		if heraldry != "":
			m.set_shader_parameter("use_heraldry", true)
			m.set_shader_parameter("heraldry_tex", _texture(heraldry))
		if beard != "":
			m.set_shader_parameter("use_beard", true)
			m.set_shader_parameter("beard_mask", _texture(beard))
		_materials[key] = m
	return _materials[key]


## Plain shared material for pieces that only need a color (hair, brows, beards): no
## instance uniforms, so they do not use the scene-wide instance-uniform buffer.
static func flat(color: Color, albedo := "", alpha := 0.0, roughness := 0.7) -> StandardMaterial3D:
	var q := Color(snappedf(color.r, 0.02), snappedf(color.g, 0.02), snappedf(color.b, 0.02))
	var key := "flat|%s|%s|%s|%s" % [q.to_html(false), albedo, alpha, roughness]
	if not _materials.has(key):
		var m := StandardMaterial3D.new()
		m.albedo_color = q
		m.roughness = roughness
		m.cull_mode = BaseMaterial3D.CULL_DISABLED
		var tex := _texture(albedo)
		if tex != null:
			m.albedo_texture = tex
		if alpha > 0.0:
			m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
			m.alpha_scissor_threshold = alpha
		_materials[key] = m
	return _materials[key]


static func morph_weights(recipe: Dictionary) -> Dictionary:
	var b: Dictionary = recipe["body"]
	var a: float = b["age"]
	var w := {
		"female": 1.0 if b["sex"] == "female" else 0.0,
		"age_mature": 2.0 * a if a <= 0.5 else 2.0 - 2.0 * a,
		"age_old": 0.0 if a <= 0.5 else 2.0 * a - 1.0,
		"weight_plus": maxf(0.0, (b["weight"] - 0.5) * 2.0),
		"weight_minus": maxf(0.0, (0.5 - b["weight"]) * 2.0),
		"muscle_plus": maxf(0.0, (b["muscle"] - 0.5) * 2.0),
		"muscle_minus": maxf(0.0, (0.5 - b["muscle"]) * 2.0),
	}
	var face: Array = recipe["face"]
	for i in face.size():
		w["face_%02d" % i] = face[i]
	return w


## Per-instance look: four packed vec4 slots (see npc.gdshader). Colors go in linear.
## ``surface`` -1 means the material override; otherwise that surface's override.
static func _look(m: MeshInstance3D, tint: Color, wear := 0.0, dirt := 0.0, dirt_color := Color.BLACK,
		dirt_height := 1.4, patched := false, beard_w := Vector3.ZERO, beard := Color.BLACK,
		surface := -1) -> void:
	var t := tint.srgb_to_linear()
	var d := dirt_color.srgb_to_linear()
	var bc := beard.srgb_to_linear()
	var values := {
		"tint_wear": Vector4(t.r, t.g, t.b, wear),
		"dirt_rgba": Vector4(d.r, d.g, d.b, dirt),
		"params": Vector4(dirt_height, 1.0 if patched else 0.0, beard_w.x, beard_w.y),
		"beard_rgbw": Vector4(bc.r, bc.g, bc.b, beard_w.z),
	}
	if use_instance_uniforms:
		for k in values:
			m.set_instance_shader_parameter(k, values[k])
		return
	var shared: ShaderMaterial = m.material_override if surface < 0 else m.get_surface_override_material(surface)
	var own: ShaderMaterial = shared.duplicate()
	own.shader = _fallback()
	for k in values:
		own.set_shader_parameter(k, values[k])
	if surface < 0:
		m.material_override = own
	else:
		m.set_surface_override_material(surface, own)


static func _fallback() -> Shader:
	if _fallback_shader == null:
		_fallback_shader = Shader.new()
		_fallback_shader.code = SHADER.code.replace("instance uniform", "uniform")
	return _fallback_shader


static func _ramp(stops: Array, t: float) -> Color:
	t = clampf(t, 0.0, 1.0) * (stops.size() - 1)
	var i := mini(stops.size() - 2, int(t))
	return Color(stops[i]).lerp(Color(stops[i + 1]), t - i)


static func _set_morphs(root: Node, weights: Dictionary) -> void:
	for m: MeshInstance3D in root.find_children("*", "MeshInstance3D", true, false):
		for name in weights:
			var i := m.find_blend_shape_by_name(name)
			if i >= 0:
				m.set_blend_shape_value(i, weights[name])


## palette: {colors, hair, dirt, grey_hair, skin_tones, height_scale} (wardrobe data);
## kit: {heraldry_dir, textures: {...}} paths for the realistic look (optional).
static func compose(recipe: Dictionary, look_dir: String, items_dir: String,
		palette: Dictionary, index: Dictionary, kit := {}) -> Node3D:
	var root := Node3D.new()
	var body: Node3D = _scene(look_dir + "/" + index["body"]).instantiate()
	root.add_child(body)
	var skel: Skeleton3D = body.find_children("*", "Skeleton3D", true, false)[0]
	var b: Dictionary = recipe["body"]
	var hair_color := Color(palette["hair"][recipe["hair"]["color"]]).lerp(
		Color(palette["grey_hair"]), recipe["hair"]["grey"])
	var skin_color := _ramp(palette["skin_tones"], recipe["skin"]["tone"])
	var tex: Dictionary = kit.get("textures", {})
	var stage := "young" if b["age"] < 0.33 else ("mature" if b["age"] < 0.75 else "old")
	var facial: Dictionary = index["pieces"].get(recipe["facial_hair"], {})
	# Body materials and covered regions.
	var covered := {}
	var hides_hair := false
	for p: Dictionary in recipe["outfit"]:
		var entry: Dictionary = index["pieces"].get(p["item"], {})
		for r in entry.get("covers", []):
			covered[r] = true
		hides_hair = hides_hair or entry.get("hides_hair", false)
	for m: MeshInstance3D in body.find_children("*", "MeshInstance3D", true, false):
		if index["regions"].has(String(m.name)) and covered.has(String(m.name)):
			m.get_parent().remove_child(m)  # skin under clothes: never drawn
			m.free()
			continue
		for s in m.mesh.get_surface_count():
			var name := m.mesh.surface_get_material(s).resource_name
			if name == "skin":
				var skin_tex: String = tex.get("skin", {}).get(b["sex"], {}).get(stage, "")
				var beard := ""
				var bw := Vector3.ZERO
				if facial.has("mask") and tex.has("beard_mask"):
					beard = tex["beard_mask"]
					bw = Vector3(facial["mask"][0], facial["mask"][1], facial["mask"][2])
				m.set_surface_override_material(s, material(skin_tex, 1.0, 0.6, 0.0, "", beard))
				var tint := skin_color
				if skin_tex != "":
					var ref := _ramp(palette["skin_tones"], 0.15)
					var tone := _ramp(palette["skin_tones"], maxf(0.15, recipe["skin"]["tone"]))
					tint = Color(minf(1, tone.r / ref.r), minf(1, tone.g / ref.g), minf(1, tone.b / ref.b))
					tint *= Color(index.get("textures", {}).get("skin_tint", {}).get(b["sex"], "#ffffff"))
				_look(m, tint, 0.0, 0.0, Color.BLACK, 1.4, false, bw, hair_color * 0.8, s)
			elif name == "brow" or name == "eyebrows":
				var brow_tex: String = tex.get("materials", {}).get("eyebrows", "")
				m.set_surface_override_material(s, flat(hair_color * (1.5 if brow_tex != "" else 1.0), brow_tex,
					0.5 if brow_tex != "" else 0.0, 0.8))
			elif name == "eye" and tex.get("materials", {}).has("eye"):
				m.set_surface_override_material(s, flat(Color.WHITE, tex["materials"]["eye"], 0.0, 0.3))
	# Pieces: garments, hair (unless a headwear hides it) and facial hair.
	var parts: Array = []
	for p: Dictionary in recipe["outfit"]:
		parts.append({"id": p["item"], "piece": p})
	if not hides_hair:
		parts.append({"id": recipe["hair"]["style"]})
	parts.append({"id": recipe["facial_hair"]})
	for part: Dictionary in parts:
		var entry: Dictionary = index["pieces"].get(part["id"], {})
		if entry.get("file") == null:
			continue
		var scene: Node3D = _scene(look_dir + "/" + entry["file"]).instantiate()
		for m: MeshInstance3D in scene.find_children("*", "MeshInstance3D", true, false):
			var skin_res := m.skin
			m.get_parent().remove_child(m)
			skel.add_child(m)
			m.skin = skin_res
			m.skeleton = NodePath("..")
			_style_piece(m, part, entry, recipe, palette, hair_color, skin_color, tex, kit)
		scene.free()
	# Accessories on sockets.
	for acc: Dictionary in recipe["accessories"]:
		var socket := root.find_child("socket_" + acc["socket"], true, false)
		var item: String = index["accessories"].get(acc["item"], "")
		if socket != null and item != "":
			socket.add_child(_scene(items_dir + "/" + item + ".glb").instantiate())
	_set_morphs(root, morph_weights(recipe))
	var hs: Array = palette["height_scale"]
	root.scale = Vector3.ONE * lerpf(hs[0], hs[1], b["height"])
	for player: AnimationPlayer in body.find_children("*", "AnimationPlayer", true, false):
		player.play("idle")
		player.seek(fmod(float(recipe["seed"]) / 1000.0, 1.0) * player.current_animation_length, true)
	return root


static func _style_piece(m: MeshInstance3D, part: Dictionary, entry: Dictionary, recipe: Dictionary,
		palette: Dictionary, hair_color: Color, skin_color: Color, tex: Dictionary, kit: Dictionary) -> void:
	var role: String = entry["material"]
	if part.has("piece"):
		var p: Dictionary = part["piece"]
		var albedo: String = tex.get("materials", {}).get(p["material"], "")
		var tile: float = tex.get("tiles", {}).get(p["material"], 0.25)
		var heraldry := ""
		var tint := Color.WHITE
		if p["color"] == "heraldic" and recipe.get("heraldry") != null:
			heraldry = kit.get("heraldry_dir", "res://heraldry") + "/" + blazon_key(recipe["heraldry"]) + ".png"
		else:
			tint = Color(palette["colors"].get(p["color"], "#ffffff"))
			if albedo != "":
				tint *= 1.25
		var rough := 0.45 if p["material"] == "silk" else (0.7 if p["material"] == "velvet" else 0.95)
		m.material_override = material(albedo, 1.0 / tile, rough, 0.0, heraldry)
		var has_dirt: bool = p["dirt"] != null
		_look(m, tint, p["wear"], p["dirt_amount"] if has_dirt else 0.0,
			Color(palette["dirt"][p["dirt"]]) if has_dirt else Color.BLACK,
			DIRT_HEIGHT.get(p["dirt"], 1.4) if has_dirt else 1.4, p["patched"])
	elif role == "hair" and entry.has("texture") and tex.get("hair", {}).has(entry["texture"]):
		m.material_override = flat(hair_color * 1.7, tex["hair"][entry["texture"]], 0.45, 0.6)
	elif part["id"] == "stubble":
		m.material_override = flat(skin_color.lerp(hair_color, 0.45), "", 0.0, 0.8)
	else:
		m.material_override = flat(hair_color, "", 0.0, 0.75)


## Same key as turingard.simulation.heraldry.Blazon.key().
static func blazon_key(b: Dictionary) -> String:
	var t: Array = b["tinctures"]
	var charge = b.get("charge")
	var ct = b.get("charge_tincture")
	return "_".join([b["partition"], t[0], t[1], charge if charge != null else "none", ct if ct != null else "x"])
