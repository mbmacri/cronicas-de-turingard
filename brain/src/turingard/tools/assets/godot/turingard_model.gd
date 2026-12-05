# Reference implementation: drive age and variants of an imported Turingard model.
# Mirrors the logic of the three.js viewer (viewer/viewer.html). Copy into client/ when
# the Godot project starts.
#
#   var root := preload("res://models/hero.glb").instantiate()
#   TuringardModel.apply_age(root, 0.8)                       # 0 young .. 0.5 mature .. 1 old
#   TuringardModel.apply_variants(root, ["eye_lost"])
#   TuringardModel.equip(root, preload("res://models/items/sword.glb"), "grip_r")
class_name TuringardModel
extends RefCounted


static func metadata(root: Node) -> Dictionary:
	for node in [root] + root.find_children("*", "", true, false):
		if node.has_meta("extras"):
			var extras: Dictionary = node.get_meta("extras")
			if extras.has("turingard"):
				return JSON.parse_string(extras["turingard"])
	return {}


static func default_variants(root: Node) -> Array:
	var active: Array = []
	for v in metadata(root).get("variants", []):
		if v["default"]:
			active.append(v["id"])
	return active


## age in [0, 1]: blends the age_mature and age_old blend shapes and the age tints.
static func apply_age(root: Node, age: float) -> void:
	age = clampf(age, 0.0, 1.0)
	var mature := 2.0 * age if age <= 0.5 else 2.0 - 2.0 * age
	var old := 0.0 if age <= 0.5 else 2.0 * age - 1.0
	for m: MeshInstance3D in root.find_children("*", "MeshInstance3D", true, false):
		var i_mature := m.find_blend_shape_by_name("age_mature")
		var i_old := m.find_blend_shape_by_name("age_old")
		if i_mature >= 0:
			m.set_blend_shape_value(i_mature, mature)
		if i_old >= 0:
			m.set_blend_shape_value(i_old, old)
	var age_meta = metadata(root).get("age")
	if age_meta == null:
		return
	var tints: Dictionary = age_meta.get("tints", {})
	for m: MeshInstance3D in root.find_children("*", "MeshInstance3D", true, false):
		for s in m.mesh.get_surface_count():
			var mat := m.mesh.surface_get_material(s)
			if mat == null or not tints.has(mat.resource_name):
				continue
			var t: Dictionary = tints[mat.resource_name]
			var a := Color(t["young"] if age <= 0.5 else t["mature"])
			var b := Color(t["mature"] if age <= 0.5 else t["old"])
			var tinted: StandardMaterial3D = mat.duplicate()
			tinted.albedo_color = a.lerp(b, 2.0 * age if age <= 0.5 else 2.0 * age - 1.0)
			m.set_surface_override_material(s, tinted)


## A node listed in some variant's `show` is visible only while one of those variants is
## active; any active variant's `hide` hides a node. Variants sharing a `group` exclude
## each other (the caller passes at most one per group).
static func apply_variants(root: Node, active: Array) -> void:
	var variants: Array = metadata(root).get("variants", [])
	var shown_by := {}
	var hidden := {}
	for v in variants:
		for n in v["show"]:
			shown_by[n] = shown_by.get(n, []) + [v["id"]]
		if active.has(v["id"]):
			for n in v["hide"]:
				hidden[n] = true
	var managed := {}
	for v in variants:
		for n in v["show"] + v["hide"]:
			managed[n] = true
	for node: Node3D in root.find_children("*", "Node3D", true, false):
		var name := String(node.name)
		if not managed.has(name):
			continue
		var visible := not hidden.has(name)
		if shown_by.has(name):
			visible = visible and shown_by[name].any(func(id: String) -> bool: return active.has(id))
		node.visible = visible


## Sockets are glTF nodes named `socket_<name>` parented to a bone (Godot imports them
## under a BoneAttachment3D, so they follow the animation). Items are authored with the
## grip at their origin, so attaching one is just adding it as a child of the socket.
## Returns the attached instance, or null if the model has no such socket.
static func socket(root: Node, name: String) -> Node3D:
	return root.find_child("socket_" + name, true, false) as Node3D


static func equip(root: Node, item: PackedScene, slot: String) -> Node3D:
	var node := socket(root, slot)
	if node == null:
		return null
	unequip(root, slot)
	var instance: Node3D = item.instantiate()
	instance.set_meta("turingard_equipped", true)
	node.add_child(instance)
	return instance


static func unequip(root: Node, slot: String) -> void:
	var node := socket(root, slot)
	if node == null:
		return
	for child in node.get_children():
		if child.has_meta("turingard_equipped"):
			node.remove_child(child)
			child.queue_free()
