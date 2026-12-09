bl_info = {
    "name": "Blender Modeling Toolkit",
    "author": "diolable",
    "version": (0, 1, 0),
    "blender": (4, 0, 0),
    "location": "3D Viewport > Sidebar > Modeling Tools",
    "description": "Parametric primitives and Boolean tools for 3D printing",
    "category": "Object",
}

import bpy

from . import boolean, mesh_checks, modeling, primitives, ui

CLASSES = primitives.CLASSES + mesh_checks.CLASSES + boolean.CLASSES + modeling.CLASSES + ui.CLASSES


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Collection.mtk_job = bpy.props.PointerProperty(type=boolean.MTK_Job)
    bpy.types.Object.mtk_owner = bpy.props.PointerProperty(type=bpy.types.Collection)
    bpy.types.Scene.mtk_current_job = bpy.props.PointerProperty(type=bpy.types.Collection, poll=boolean.job_poll)
    bpy.types.Scene.mtk_job_number = bpy.props.IntProperty(min=0)
    ui.register_tools()


def unregister():
    ui.unregister_tools()
    del bpy.types.Scene.mtk_job_number
    del bpy.types.Scene.mtk_current_job
    del bpy.types.Object.mtk_owner
    del bpy.types.Collection.mtk_job
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
