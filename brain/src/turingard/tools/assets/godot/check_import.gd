# Headless import check for generated models. Usage (inside a Godot project that holds
# the .glb files under res://models/ and turingard_model.gd at res://):
#   godot --headless --import
#   godot --headless --script res://check_import.gd
# Prints one JSON line per model and exits with code 1 if anything is missing.
extends SceneTree

const EXPECTED_ANIMS := ["idle", "walk", "attack"]
const TM := preload("res://turingard_model.gd")


func _init() -> void:
	var failed := false
	var dir := DirAccess.open("res://models")
	for file in dir.get_files():
		if not file.ends_with(".glb"):
			continue
		var report := _check("res://models/" + file)
		print(JSON.stringify(report))
		if not report["ok"]:
			failed = true
	var items := DirAccess.open("res://models/items")
	if items != null:
		for file in items.get_files():
			if file.ends_with(".glb"):
				var report := _check_item("res://models/items/" + file)
				print(JSON.stringify(report))
				if not report["ok"]:
					failed = true
	quit(1 if failed else 0)


func _check(path: String) -> Dictionary:
	var report := {"file": path, "ok": false}
	var packed: PackedScene = load(path)
	if packed == null:
		report["error"] = "could not load"
		return report
	var root := packed.instantiate()
	var skeletons := root.find_children("*", "Skeleton3D", true, false)
	var players := root.find_children("*", "AnimationPlayer", true, false)
	var meshes := root.find_children("*", "MeshInstance3D", true, false)
	report["skeletons"] = skeletons.size()
	report["bones"] = skeletons[0].get_bone_count() if skeletons.size() > 0 else 0
	var anims: Array = []
	if players.size() > 0:
		anims = Array(players[0].get_animation_list())
	report["animations"] = anims
	var blend: Dictionary = {}
	var skinned := 0
	for m: MeshInstance3D in meshes:
		if m.skin != null or m.get_parent() is Skeleton3D:
			skinned += 1
		var shapes: Array = []
		for i in m.mesh.get_blend_shape_count():
			shapes.append(String(m.mesh.get_blend_shape_name(i)))
		if shapes.size() > 0:
			blend[String(m.name)] = shapes
	report["meshes"] = meshes.size()
	report["skinned_meshes"] = skinned
	report["blend_shapes"] = blend
	report["mesh_names"] = meshes.map(func(m: Node) -> String: return String(m.name))
	# Metadata (age morphs, tints, variants) travels as glTF node extras on the rig.
	var meta := TM.metadata(root)
	report["metadata"] = not meta.is_empty()
	# Every variant, alone, must show its nodes and hide the ones it replaces.
	var variants_ok := true
	for v in meta.get("variants", []):
		TM.apply_variants(root, [v["id"]])
		for n in v["show"]:
			var node: Node3D = root.find_child(n, true, false)
			variants_ok = variants_ok and node != null and node.visible
		for n in v["hide"]:
			var node: Node3D = root.find_child(n, true, false)
			variants_ok = variants_ok and node != null and not node.visible
	report["variants_ok"] = variants_ok
	if meta.get("age") != null:
		TM.apply_age(root, 1.0)
		var body: MeshInstance3D = root.find_child("body", true, false)
		report["age_old_weight"] = body.get_blend_shape_value(body.find_blend_shape_by_name("age_old"))
	# Sockets must import as nodes that follow their bone (under a BoneAttachment3D).
	var sockets_ok := true
	var sockets: Dictionary = {}
	for name in meta.get("sockets", {}):
		var node := TM.socket(root, name)
		var attach: Node = node.get_parent() if node != null else null
		var bone := ""
		if attach is BoneAttachment3D:
			bone = (attach as BoneAttachment3D).bone_name
		sockets[name] = bone
		sockets_ok = sockets_ok and bone == meta["sockets"][name]["bone"]
	report["sockets"] = sockets
	report["sockets_ok"] = sockets_ok
	var anims_ok := true
	for a in EXPECTED_ANIMS:
		anims_ok = anims_ok and anims.has(a)
	report["ok"] = (skeletons.size() == 1 and anims_ok and skinned == meshes.size() and meshes.size() > 0
		and report["metadata"] and variants_ok and sockets_ok)
	root.free()
	return report


## Items are static: no skeleton, no animation, metadata with the slots they fit.
func _check_item(path: String) -> Dictionary:
	var report := {"file": path, "ok": false}
	var packed: PackedScene = load(path)
	if packed == null:
		report["error"] = "could not load"
		return report
	var root := packed.instantiate()
	var meta := TM.metadata(root)
	report["item"] = meta.get("item", "")
	report["slots"] = meta.get("slots", [])
	report["skeletons"] = root.find_children("*", "Skeleton3D", true, false).size()
	report["meshes"] = root.find_children("*", "MeshInstance3D", true, false).size()
	report["ok"] = (meta.get("kind") == "item" and report["skeletons"] == 0 and report["meshes"] > 0
		and not report["slots"].is_empty())
	root.free()
	return report
