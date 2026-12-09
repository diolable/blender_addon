import bpy

from .boolean import OPERATIONS, current_job
from .node_inputs import get_input
from .primitives import SHAPES, primitive_modifier

BOOLEAN_ICONS = {
    "UNION": "SELECT_EXTEND", "DIFFERENCE": "SELECT_SUBTRACT",
    "INTERSECT": "SELECT_INTERSECT", "DIVIDE": "MOD_BOOLEAN", "LIVE_DIVIDE": "MOD_BOOLEAN",
}


def draw_buttons(layout):
    primitives = layout.box()
    primitives.label(text="Primitives")
    column = primitives.grid_flow(columns=2, even_columns=True, align=True)
    for identifier, name, icon, _, _ in SHAPES:
        column.operator("mtk.add_primitive", text=name, icon=icon).shape = identifier

    booleans = layout.box()
    booleans.label(text="Boolean")
    column = booleans.grid_flow(columns=2, even_columns=True, align=True)
    for identifier, name, _ in OPERATIONS:
        column.operator("mtk.boolean", text=name, icon=BOOLEAN_ICONS[identifier]).operation = identifier


def draw_parameters(layout, context):
    modifier = primitive_modifier(context.object)
    if not modifier:
        return
    box = layout.box()
    box.label(text=f"{context.object.name} Parameters")
    for item in modifier.node_group.interface.items_tree:
        if item.item_type != "SOCKET" or item.in_out != "INPUT":
            continue
        value = get_input(modifier, item)
        text = format(value, ".4g") if isinstance(value, (int, float)) else " × ".join(
            format(component, ".4g") for component in value
        )
        box.operator("mtk.set_parameter", text=f"{item.name}: {text}").identifier = item.identifier
    if not context.object.mtk_owner:
        box.operator("mtk.bake_primitive")


def draw_job(layout, context):
    box = layout.box()
    box.prop(context.scene, "mtk_current_job", text="Boolean Job")
    root = current_job(context)
    if root is None:
        return
    job = root.mtk_job
    box.prop(root, "name", text="Name")
    if job.sources and not job.finalized:
        sources = [obj for obj in job.sources.objects if obj.name in context.view_layer.objects]
        visible = any(not obj.hide_get() for obj in sources)
        box.operator(
            "mtk.job_visibility", text="Hide Sources" if visible else "Show Sources",
            icon="HIDE_OFF" if visible else "HIDE_ON",
        ).target = "SOURCES"
    for obj in job.results.objects:
        if obj.name in context.view_layer.objects:
            hidden = obj.hide_get()
            op = box.operator("mtk.job_visibility", text=obj.name, icon="HIDE_ON" if hidden else "HIDE_OFF")
            op.target = "RESULT"
            op.name = obj.name
    if not job.finalized:
        box.operator("mtk.finalize", icon="CHECKMARK")


class MTK_PT_modeling_tools(bpy.types.Panel):
    bl_label = "Modeling Toolkit"
    bl_idname = "MTK_PT_modeling_tools"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Modeling Tools"

    def draw(self, context):
        layout = self.layout
        if context.mode == "OBJECT":
            draw_buttons(layout)
            draw_parameters(layout, context)
            draw_job(layout, context)
            tools = layout.box()
            tools.label(text="Object Tools")
            for identifier, name in (
                ("ORIGIN", "Origin to Geometry"), ("SCALE", "Apply Scale"), ("JOIN", "Join"),
                ("SMOOTH", "Shade Smooth"), ("ANGLE", "Auto Smooth"),
            ):
                tools.operator("mtk.modeling_action", text=name).action = identifier
            tools.operator("mtk.check_mesh", icon="MOD_SOLIDIFY")
        elif context.mode == "EDIT_MESH":
            layout.operator("mesh.remove_doubles", text="Merge by Distance")
            layout.operator_menu_enum("mesh.separate", "type", text="Separate")


def workspace_tool(identifier, label, description, icon, operator, parameters):
    # Workspace tools show icons in Blender's T toolbar. After choosing a tool,
    # the next left click in the viewport runs the corresponding operator.
    return type(f"MTK_WST_{identifier}", (bpy.types.WorkSpaceTool,), {
        "bl_space_type": "VIEW_3D",
        "bl_context_mode": "OBJECT",
        "bl_idname": f"mtk.{identifier.lower()}_tool",
        "bl_label": label,
        "bl_description": f"{description}. Activate the tool, then left-click in the viewport.",
        "bl_icon": icon,
        "bl_keymap": ((operator, {"type": "LEFTMOUSE", "value": "PRESS"},
                       {"properties": list(parameters.items())}),),
    })


PRIMITIVE_TOOL_ICONS = {
    "CUBE": "ops.mesh.primitive_cube_add_gizmo",
    "CYLINDER": "ops.mesh.primitive_cylinder_add_gizmo",
    "SPHERE": "ops.mesh.primitive_sphere_add_gizmo",
    "CONE": "ops.mesh.primitive_cone_add_gizmo",
    "CIRCLE": "ops.mesh.primitive_torus_add_gizmo",
    "PLANE": "ops.mesh.primitive_grid_add_gizmo",
}
BOOLEAN_TOOL_ICONS = {
    "UNION": "ops.mesh.extrude_manifold",
    "DIFFERENCE": "ops.mesh.inset",
    "INTERSECT": "ops.mesh.bevel",
    "DIVIDE": "ops.mesh.bisect",
    "LIVE_DIVIDE": "ops.mesh.knife_tool",
}

PRIMITIVE_TOOLS = tuple(
    workspace_tool(identifier, name, f"Add a parametric {name.lower()} at the 3D cursor",
                   PRIMITIVE_TOOL_ICONS[identifier], "mtk.add_primitive", {"shape": identifier})
    for identifier, name, _, _, _ in SHAPES
)
BOOLEAN_TOOLS = tuple(
    workspace_tool(identifier, name, description, BOOLEAN_TOOL_ICONS[identifier],
                   "mtk.boolean", {"operation": identifier})
    for identifier, name, description in OPERATIONS
)
TOOL_CLASSES = PRIMITIVE_TOOLS + BOOLEAN_TOOLS
CLASSES = (MTK_PT_modeling_tools,)


def register_tools():
    after = {"builtin.measure"}
    for tools in (PRIMITIVE_TOOLS, BOOLEAN_TOOLS):
        for index, tool in enumerate(tools):
            bpy.utils.register_tool(tool, after=after, separator=index == 0, group=index == 0)
            after = {tool.bl_idname}


def unregister_tools():
    for tool in reversed(TOOL_CLASSES):
        bpy.utils.unregister_tool(tool)
