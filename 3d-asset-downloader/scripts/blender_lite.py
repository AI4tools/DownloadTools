#!/usr/bin/env python3
"""Import a heavy 3D scan, decimate it, shrink huge textures, save a light .blend.

Usage:
  blender -b -P blender_lite.py -- input.glb output.blend 0.2
  blender -b -P blender_lite.py -- input.usdz output.blend 0.15
"""
import os
import sys

import bpy


def parse_args():
    argv = sys.argv
    tail = argv[argv.index("--") + 1 :] if "--" in argv else argv[1:]
    if len(tail) < 2:
        raise SystemExit("usage: blender -b -P blender_lite.py -- input output.blend [ratio]")
    inp = os.path.abspath(tail[0])
    out = os.path.abspath(tail[1])
    ratio = float(tail[2]) if len(tail) > 2 else 0.2
    ratio = min(1.0, max(0.01, ratio))
    return inp, out, ratio


def import_any(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".usdz":
        bpy.ops.wm.usd_import(filepath=path)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=path)
    elif ext == ".blend":
        bpy.ops.wm.open_mainfile(filepath=path)
    else:
        raise SystemExit(f"unsupported input: {ext}")


def main():
    inp, out, ratio = parse_args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    import_any(inp)

    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    before = sum(len(o.data.polygons) for o in meshes)
    for obj in meshes:
        if len(obj.data.polygons) < 200:
            continue
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        mod = obj.modifiers.new("lite_decimate", "DECIMATE")
        mod.ratio = ratio
        try:
            bpy.context.view_layer.objects.active = obj
            bpy.ops.object.modifier_apply(modifier=mod.name)
        except Exception as exc:  # noqa: BLE001
            print(f"decimate skipped on {obj.name}: {exc}", flush=True)

    for img in bpy.data.images:
        if max(img.size) >= 8192:
            img.scale(4096, 4096)
            try:
                img.pack()
            except Exception:
                pass

    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type != "VIEW_3D":
                continue
            for space in area.spaces:
                if space.type == "VIEW_3D":
                    space.shading.type = "SOLID"

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 900

    bpy.ops.wm.save_as_mainfile(filepath=out)
    after = sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH")
    print(f"faces {before} -> {after} | objects {len(bpy.data.objects)} | saved {out}", flush=True)


if __name__ == "__main__":
    main()
