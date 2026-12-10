"""Trusted original smoke scene; executed only by Blender."""
import bpy
import sys
from mathutils import Vector
out=sys.argv[sys.argv.index("--")+1]
bpy.ops.object.select_all(action="SELECT");bpy.ops.object.delete(use_global=False)
bpy.ops.mesh.primitive_torus_add(major_radius=1,minor_radius=.24,location=(0,0,0))
obj=bpy.context.object
mat=bpy.data.materials.new("Azure");mat.diffuse_color=(.05,.45,.8,1);obj.data.materials.append(mat)
bpy.ops.object.camera_add(location=(4,-6,4));cam=bpy.context.object
cam.rotation_euler=(-cam.location).to_track_quat("-Z","Y").to_euler()
bpy.context.scene.camera=cam
bpy.ops.object.light_add(type="AREA",location=(2,-3,5));bpy.context.object.data.energy=1000;bpy.context.object.data.shape="DISK";bpy.context.object.data.size=5
scene=bpy.context.scene
scene.render.engine="CYCLES";scene.cycles.samples=16;scene.cycles.device="CPU"
scene.render.resolution_x=720;scene.render.resolution_y=720;scene.render.resolution_percentage=100
scene.render.image_settings.file_format="PNG";scene.render.filepath=out
bpy.ops.render.render(write_still=True)
