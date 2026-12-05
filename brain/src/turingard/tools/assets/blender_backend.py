"""Blender (``bpy``) backend: assemble built geometry and animations and export a .glb.

``bpy`` is an optional, heavy dependency (``uv sync --group assets``). It ships without
type information, so it is imported dynamically and typed as ``Any``: everything else in
this module stays under strict type checking.
"""

from __future__ import annotations

import importlib
import json
import math
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from turingard.tools.assets.animation import SampledAnimation
from turingard.tools.assets.geometry import BuiltGeometry, FloatArray, Joint, NodeMesh
from turingard.tools.assets.schema import ItemDef, Material, ModelDef, NpcAssetSet, Socket


def bpy_available() -> bool:
    try:
        importlib.import_module("bpy")
    except ImportError:
        return False
    return True


def _modules() -> tuple[Any, Any]:
    return importlib.import_module("bpy"), importlib.import_module("mathutils")


def to_blender(v: FloatArray) -> FloatArray:
    """glTF axes (Y up, +Z front) -> Blender axes (Z up, -Y front)."""
    v = np.asarray(v, dtype=np.float64)
    return np.stack([v[..., 0], -v[..., 2], v[..., 1]], axis=-1)


def _srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _hex_linear(color: str) -> tuple[float, float, float, float]:
    r, g, b = (int(color[i : i + 2], 16) / 255 for i in (1, 3, 5))
    return (_srgb_to_linear(r), _srgb_to_linear(g), _srgb_to_linear(b), 1.0)


def _reset(bpy: Any, fps: int) -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = fps
    scene.frame_start = 0


def _make_armature(bpy: Any, name: str, geo: BuiltGeometry) -> Any:
    data = bpy.data.armatures.new(f"{name}_skeleton")
    arm = bpy.data.objects.new(f"{name}_rig", data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    for joint in geo.joints:
        eb = data.edit_bones.new(joint.name)
        eb.head = tuple(to_blender(joint.head))
        eb.tail = tuple(to_blender(joint.tail))
        eb.roll = 0.0
        eb.use_deform = True
        if joint.parent is not None:
            eb.parent = data.edit_bones[joint.parent]
            eb.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    return arm


TextureMaps = dict[str, dict[str, Path]]
"""material -> role (base_color, normal, roughness, metallic) -> prepared image file."""


def _image_node(bpy: Any, nodes: Any, path: Path, non_color: bool) -> Any:
    node = nodes.new("ShaderNodeTexImage")
    image = bpy.data.images.load(str(path), check_existing=True)
    image.name = path.name.split(".")[0]
    if non_color:
        image.colorspace_settings.name = "Non-Color"
    node.image = image
    return node


class _HasMaterials(Protocol):
    @property
    def materials(self) -> Mapping[str, Material]: ...


class _HasSockets(Protocol):
    @property
    def sockets(self) -> Mapping[str, Socket]: ...


def _make_materials(bpy: Any, model: _HasMaterials, textures: TextureMaps) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, spec in model.materials.items():
        mat = bpy.data.materials.new(name)
        tree = mat.node_tree
        nodes, links = tree.nodes, tree.links
        bsdf = nodes.get("Principled BSDF")
        rgba = _hex_linear(spec.color)
        bsdf.inputs["Roughness"].default_value = spec.roughness
        bsdf.inputs["Metallic"].default_value = spec.metallic
        maps = textures.get(name, {})
        if "base_color" in maps:
            color = _image_node(bpy, nodes, maps["base_color"], False)
            if rgba[:3] != (1.0, 1.0, 1.0):
                mix = nodes.new("ShaderNodeMix")
                mix.data_type = "RGBA"
                mix.blend_type = "MULTIPLY"
                mix.inputs["Factor"].default_value = 1.0
                links.new(color.outputs["Color"], mix.inputs[6])
                mix.inputs[7].default_value = rgba
                links.new(mix.outputs[2], bsdf.inputs["Base Color"])
            else:
                links.new(color.outputs["Color"], bsdf.inputs["Base Color"])
            if spec.alpha == "mask":
                clip = nodes.new("ShaderNodeMath")
                clip.operation = "ROUND"
                links.new(color.outputs["Alpha"], clip.inputs[0])
                links.new(clip.outputs[0], bsdf.inputs["Alpha"])
        else:
            bsdf.inputs["Base Color"].default_value = rgba
        if "normal" in maps:
            normal = _image_node(bpy, nodes, maps["normal"], True)
            nmap = nodes.new("ShaderNodeNormalMap")
            links.new(normal.outputs["Color"], nmap.inputs["Color"])
            links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
        if "metallic_roughness" in maps:
            img = _image_node(bpy, nodes, maps["metallic_roughness"], True)
            sep = nodes.new("ShaderNodeSeparateColor")
            links.new(img.outputs["Color"], sep.inputs["Color"])
            links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
            # Always wire metal (B is 0 in non-metal sets) so the exporter keeps the JPEG.
            links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
            bsdf.inputs["Metallic"].default_value = 1.0
        if spec.emissive > 0:
            bsdf.inputs["Emission Color"].default_value = rgba
            bsdf.inputs["Emission Strength"].default_value = spec.emissive
        mat.use_backface_culling = not spec.double_sided
        mat.diffuse_color = rgba
        out[name] = mat
    return out


def _make_mesh(
    bpy: Any, node: NodeMesh, arm: Any, materials: dict[str, Any], with_uvs: bool = False
) -> Any:
    mesh = bpy.data.meshes.new(node.name)
    verts = [tuple(v) for v in to_blender(node.verts)]
    mesh.from_pydata(verts, [], [list(f) for f in node.faces])
    mesh.validate(clean_customdata=False)
    if len(mesh.polygons) != len(node.faces):
        raise RuntimeError(f"node {node.name!r}: Blender dropped invalid faces")
    used: list[str] = []
    for m in node.face_material:
        if m not in used:
            used.append(m)
    for m in used:
        mesh.materials.append(materials[m])
    index = {m: i for i, m in enumerate(used)}
    mesh.polygons.foreach_set("material_index", [index[m] for m in node.face_material])
    mesh.polygons.foreach_set("use_smooth", node.face_smooth)
    if with_uvs and node.face_uvs is not None:
        layer = mesh.uv_layers.new(name="UVMap")
        flat = [c for corners in node.face_uvs for uv in corners for c in uv]
        layer.data.foreach_set("uv", flat)
    mesh.update()

    obj = bpy.data.objects.new(node.name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = arm
    mod = obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm

    groups: dict[str, Any] = {}
    for vi, weights in enumerate(node.weights):
        for bone, w in weights.items():
            if w <= 0:
                continue
            if bone not in groups:
                groups[bone] = obj.vertex_groups.new(name=bone)
            groups[bone].add([vi], w, "REPLACE")

    if node.morphs:
        obj.shape_key_add(name="Basis", from_mix=False)
        for name, positions in node.morphs.items():
            key = obj.shape_key_add(name=name, from_mix=False)
            key.data.foreach_set("co", to_blender(positions).ravel().tolist())
    return obj


def _rest_rotations(arm: Any, mathutils: Any) -> dict[str, Any]:
    return {b.name: b.matrix_local.to_quaternion() for b in arm.data.bones}


def _make_actions(bpy: Any, mathutils: Any, arm: Any, anims: list[SampledAnimation]) -> None:
    rest = _rest_rotations(arm, mathutils)
    arm.animation_data_create()
    for anim in anims:
        action = bpy.data.actions.new(anim.name)
        action.use_fake_user = True
        arm.animation_data.action = action
        for pb in arm.pose.bones:
            pb.rotation_mode = "QUATERNION"
        for f in range(anim.frames):
            for pb in arm.pose.bones:
                rb = rest[pb.name]
                w, x, y, z = (float(c) for c in anim.rotations[pb.name][f])
                q_model = mathutils.Quaternion((w, x, -z, y))
                pb.rotation_quaternion = rb.inverted() @ q_model @ rb
                pb.keyframe_insert("rotation_quaternion", frame=f)
                off = anim.offsets[pb.name][f]
                if np.any(anim.offsets[pb.name] != 0):
                    delta = mathutils.Vector(tuple(float(c) for c in to_blender(off)))
                    pb.location = rb.inverted() @ delta
                    pb.keyframe_insert("location", frame=f)
        track = arm.animation_data.nla_tracks.new()
        track.name = anim.name
        track.strips.new(anim.name, 0, action)
        track.mute = True
        arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        pb.location = (0.0, 0.0, 0.0)


def _make_sockets(bpy: Any, mathutils: Any, model: _HasSockets, arm: Any) -> list[Any]:
    """Sockets as empties parented to their bone; exported as glTF nodes under the joint
    (Godot turns them into BoneAttachment3D, three.js keeps them as bone children)."""
    from turingard.tools.assets.geometry import euler_matrix

    bone_names = {b.name for b in arm.data.bones}
    conv = np.array([[1.0, 0.0, 0.0], [0.0, 0.0, -1.0], [0.0, 1.0, 0.0]])  # glTF -> Blender
    empties: list[Any] = []
    bpy.context.view_layer.update()
    for name, socket in sorted(model.sockets.items()):
        if socket.bone not in bone_names:
            raise ValueError(f"socket {name!r}: unknown bone {socket.bone!r}")
        empty = bpy.data.objects.new(f"socket_{name}", None)
        empty.empty_display_size = 0.05
        bpy.context.scene.collection.objects.link(empty)
        empty.parent = arm
        empty.parent_type = "BONE"
        empty.parent_bone = socket.bone
        rot = conv @ euler_matrix(socket.rotation) @ conv.T
        pos = to_blender(np.asarray(socket.position, dtype=np.float64))
        m = mathutils.Matrix.Identity(4)
        for i in range(3):
            for j in range(3):
                m[i][j] = float(rot[i, j])
            m[i][3] = float(pos[i])
        bpy.context.view_layer.update()
        empty.matrix_world = m
        empties.append(empty)
    return empties


def assemble_scene(
    model: ModelDef,
    geo: BuiltGeometry,
    anims: list[SampledAnimation],
    meta: dict[str, object],
    fps: int,
    textures: TextureMaps | None = None,
) -> tuple[Any, list[Any]]:
    bpy, mathutils = _modules()
    _reset(bpy, fps)
    arm = _make_armature(bpy, model.id, geo)
    textures = textures or {}
    materials = _make_materials(bpy, model, textures)
    objs = [_make_mesh(bpy, node, arm, materials, bool(textures)) for node in geo.nodes]
    _make_sockets(bpy, mathutils, model, arm)
    _make_actions(bpy, mathutils, arm, anims)
    meta_json = json.dumps(meta, sort_keys=True, separators=(",", ":"))
    # Scene extras for three.js (gltf.scene.userData); rig node extras for Godot, which
    # imports node extras as metadata but ignores scene extras.
    bpy.context.scene["turingard"] = meta_json
    arm["turingard"] = meta_json
    return arm, objs


def assemble_npc_scene(
    name: str,
    spec: NpcAssetSet,
    joints: list[Joint],
    nodes: list[NodeMesh],
    anims: list[SampledAnimation],
    meta: dict[str, object],
    fps: int,
    with_sockets: bool,
    textures: TextureMaps | None = None,
) -> tuple[Any, list[Any]]:
    """One shared NPC asset (body or piece): the full humanoid skeleton plus its meshes, so
    clients can bind any piece to the body's skeleton by bone name."""
    bpy, mathutils = _modules()
    _reset(bpy, fps)
    arm = _make_armature(bpy, name, BuiltGeometry(joints, nodes))
    textures = textures or {}
    materials = _make_materials(bpy, spec, textures)
    objs = [_make_mesh(bpy, node, arm, materials, True) for node in nodes]
    if with_sockets:
        _make_sockets(bpy, mathutils, spec, arm)
    if anims:
        _make_actions(bpy, mathutils, arm, anims)
    meta_json = json.dumps(meta, sort_keys=True, separators=(",", ":"))
    bpy.context.scene["turingard"] = meta_json
    arm["turingard"] = meta_json
    return arm, objs


def assemble_item_scene(
    item: ItemDef, nodes: list[NodeMesh], meta: dict[str, object], textures: TextureMaps
) -> list[Any]:
    """Static item: meshes under one root empty that carries the metadata (node extras)."""
    bpy, _ = _modules()
    _reset(bpy, 30)
    root = bpy.data.objects.new(item.id, None)
    bpy.context.scene.collection.objects.link(root)
    root["turingard"] = json.dumps(meta, sort_keys=True, separators=(",", ":"))
    bpy.context.scene["turingard"] = root["turingard"]
    materials = _make_materials(bpy, item, textures)
    objs: list[Any] = []
    for node in nodes:
        mesh = bpy.data.meshes.new(node.name)
        mesh.from_pydata(
            [tuple(v) for v in to_blender(node.verts)], [], [list(f) for f in node.faces]
        )
        used: list[str] = []
        for m in node.face_material:
            if m not in used:
                used.append(m)
        for m in used:
            mesh.materials.append(materials[m])
        index = {m: i for i, m in enumerate(used)}
        mesh.polygons.foreach_set("material_index", [index[m] for m in node.face_material])
        mesh.polygons.foreach_set("use_smooth", node.face_smooth)
        if textures and node.face_uvs is not None:
            layer = mesh.uv_layers.new(name="UVMap")
            layer.data.foreach_set(
                "uv", [c for corners in node.face_uvs for uv in corners for c in uv]
            )
        mesh.update()
        obj = bpy.data.objects.new(node.name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        obj.parent = root
        objs.append(obj)
    return objs


def export_glb(path: Path, texcoords: bool = False, skins: bool = True) -> None:
    bpy, _ = _modules()
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        export_yup=True,
        export_apply=False,
        export_texcoords=texcoords,
        export_image_format="AUTO",
        export_normals=True,
        export_tangents=False,
        export_materials="EXPORT",
        export_cameras=False,
        export_lights=False,
        export_extras=True,
        export_skins=skins,
        export_all_influences=False,
        export_morph=True,
        export_morph_normal=False,
        export_morph_tangent=False,
        export_try_sparse_sk=True,
        export_animations=skins,
        export_animation_mode="NLA_TRACKS",
        export_force_sampling=True,
        export_frame_step=1,
        export_optimize_animation_size=True,
        export_anim_single_armature=True,
        export_reset_pose_bones=True,
        export_current_frame=False,
        export_def_bones=False,
    )


# --------------------------------------------------------------------------- previews


def render_previews(
    arm: Any,
    objs: list[Any],
    out: Path,
    shots: list[dict[str, Any]],
    size: int = 360,
) -> None:
    """Render a contact sheet with Workbench. Each shot: view (yaw degrees, 0 = front),
    pitch, age (0-1), hidden (node names), action and frame."""
    bpy, mathutils = _modules()
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    textured = any(img.size[0] > 0 for img in bpy.data.images)
    scene.display.shading.color_type = "TEXTURE" if textured else "MATERIAL"
    scene.display.shading.show_shadows = False
    scene.display.shading.show_cavity = True
    scene.render.resolution_x = size
    scene.render.resolution_y = size
    scene.render.film_transparent = False
    if scene.world is None:
        scene.world = bpy.data.worlds.new("world")
    scene.world.color = (0.55, 0.6, 0.65)

    xs: list[float] = []
    ys: list[float] = []
    zs: list[float] = []
    for o in objs:
        for c in o.bound_box:
            w = o.matrix_world @ mathutils.Vector(c)
            xs.append(w.x)
            ys.append(w.y)
            zs.append(w.z)
    center = mathutils.Vector(
        ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2)
    )
    extent = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))

    cam_data = bpy.data.cameras.new("preview_cam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = extent * 1.25
    cam = bpy.data.objects.new("preview_cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    tiles: list[Any] = []
    tmp = out.parent / f".{out.stem}_tile.png"
    for shot in shots:
        age = float(shot.get("age", 0.0))
        mature = 2 * age if age <= 0.5 else 2 - 2 * age
        old = 0.0 if age <= 0.5 else 2 * age - 1
        hidden = set(shot.get("hidden", []))
        for o in objs:
            o.hide_render = o.name in hidden
            keys = o.data.shape_keys
            if keys is not None:
                keys.key_blocks["age_mature"].value = mature
                keys.key_blocks["age_old"].value = old
        action: Any = bpy.data.actions.get(shot["action"]) if shot.get("action") else None
        arm.animation_data.action = action
        if action is not None and len(action.slots) > 0:
            arm.animation_data.action_slot = action.slots[0]
        scene.frame_set(int(shot.get("frame", 0)))
        yaw = math.radians(float(shot.get("view", 0.0)))
        pitch = math.radians(float(shot.get("pitch", 8.0)))
        dist = extent * 3
        direction = mathutils.Vector(
            (math.sin(yaw) * math.cos(pitch), -math.cos(yaw) * math.cos(pitch), math.sin(pitch))
        )
        cam.location = center + direction * dist
        cam.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(tmp)
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(str(tmp))
        px = np.array(img.pixels[:], dtype=np.float32).reshape(size, size, 4)
        tiles.append(px)
        bpy.data.images.remove(img)
    tmp.unlink(missing_ok=True)
    arm.animation_data.action = None

    cols = min(len(tiles), 4)
    rows = math.ceil(len(tiles) / cols)
    sheet = np.ones((rows * size, cols * size, 4), dtype=np.float32)
    for i, tile in enumerate(tiles):
        r, c = divmod(i, cols)
        # Blender pixel rows start at the bottom.
        sheet[(rows - 1 - r) * size : (rows - r) * size, c * size : (c + 1) * size] = tile
    img = bpy.data.images.new("sheet", cols * size, rows * size, alpha=True)
    img.pixels.foreach_set(sheet.ravel())
    img.filepath_raw = str(out)
    img.file_format = "PNG"
    img.save()
