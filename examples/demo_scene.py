"""Build the small procedural test shot used by every example and save it.

    blender -b -t 4 --python-exit-code 1 --python examples/demo_scene.py -- --out out/demo.blend

A glass, a metal and a rough object on a floor. The camera pushes in over 48
frames, so refractive pixels take up more of the frame and later frames cost
more, which is what makes sampling the timeline worthwhile.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import bpy


def material(name, colour, roughness, metallic=0.0, transmission=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = mat.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*colour, 1.0)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    shader.inputs["Transmission Weight"].default_value = transmission
    return mat


def add(mesh_op, mat, location, **kwargs):
    mesh_op(location=location, **kwargs)
    obj = bpy.context.object
    obj.data.materials.append(mat)
    for polygon in obj.data.polygons:
        polygon.use_smooth = True
    return obj


def area_light(scene, name, location, energy, size, target):
    data = bpy.data.lights.new(name, "AREA")
    data.energy, data.size = energy, size
    obj = bpy.data.objects.new(name, data)
    obj.location = location
    scene.collection.objects.link(obj)
    obj.constraints.new("TRACK_TO").target = target


def build() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    add(bpy.ops.mesh.primitive_plane_add, material("floor", (0.18, 0.18, 0.2), 0.35), (0, 0, 0), size=30)
    add(bpy.ops.mesh.primitive_uv_sphere_add, material("glass", (0.9, 0.97, 1.0), 0.02, transmission=1.0),
        (0, 0, 1.0), radius=1.0, segments=64, ring_count=32)
    add(bpy.ops.mesh.primitive_torus_add, material("brass", (0.95, 0.65, 0.3), 0.18, metallic=1.0),
        (-2.1, 0.6, 0.35), major_radius=0.75, minor_radius=0.3, major_segments=64)
    add(bpy.ops.mesh.primitive_cylinder_add, material("clay", (0.55, 0.12, 0.08), 0.7),
        (2.0, 0.9, 0.8), radius=0.6, depth=1.6, vertices=64)

    target = bpy.data.objects.new("target", None)
    target.location = (0, 0, 0.9)
    scene.collection.objects.link(target)
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    camera.data.lens = 50
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.constraints.new("TRACK_TO").target = target
    scene.frame_start, scene.frame_end = 1, 48
    for frame in range(1, 49):
        t = (frame - 1) / 47
        distance = 11.0 - 7.0 * t
        angle = math.radians(-100 + 30 * t)
        camera.location = (distance * math.cos(angle), distance * math.sin(angle), 3.4 - 1.6 * t)
        camera.keyframe_insert("location", frame=frame)

    area_light(scene, "key", (-4, -3, 5), 450, 2.0, target)
    area_light(scene, "rim", (4, 3, 3), 300, 0.6, target)
    world = bpy.data.worlds.new("world")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.05, 0.06, 0.08, 1)

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 48
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.use_denoising = True
    scene.cycles.use_animated_seed = True
    scene.render.resolution_x, scene.render.resolution_y = 480, 270
    scene.render.fps = 24
    scene.render.image_settings.file_format = "PNG"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    build()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(args.out.resolve()), compress=True)
    print(f"saved {args.out.name}")


if __name__ == "__main__":
    main()
