"""Trusted built-in Blender template. No scene, script or filesystem input."""

import base64
import sys
import tempfile
from math import tau
from pathlib import Path

import bpy


def run():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 2
    scene.cycles.use_denoising = False
    scene.cycles.seed = 42
    scene.render.resolution_x = scene.render.resolution_y = 128
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.view_settings.view_transform = "Standard"
    bpy.ops.object.camera_add(location=(0, 0, 5))
    scene.camera = bpy.context.object
    scene.camera.data.type = "ORTHO"
    scene.camera.data.ortho_scale = 2.7
    bpy.ops.object.light_add(type="AREA", location=(1, 2, 4))
    bpy.context.object.data.energy = 350
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2)
    gem = bpy.context.object
    gem.scale = (0.68, 1.12, 0.72)
    mat = bpy.data.materials.new("Jade")
    mat.diffuse_color = (0.035, 0.48, 0.72, 1.0)
    gem.data.materials.append(mat)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "frame.png"
        scene.render.filepath = str(path)
        for i in range(30):
            gem.rotation_euler = (0.3, tau * i / 30, 0.25)
            bpy.ops.render.render(write_still=True)
            sys.stdout.write(
                "\nVFXPNG " + base64.b64encode(path.read_bytes()).decode() + "\n"
            )
            sys.stdout.flush()


run()
