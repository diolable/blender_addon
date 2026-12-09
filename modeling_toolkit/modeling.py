import math

import bpy

from .mesh_checks import remove_unused_mesh
from .node_inputs import set_input
from .primitives import primitive_modifier


SMOOTH_KEY = "mtk_shading_v1"


def smooth_group(use_angle):
    mode = "ANGLE" if use_angle else "SMOOTH"
    for tree in bpy.data.node_groups:
        if tree.bl_idname == "GeometryNodeTree" and tree.get(SMOOTH_KEY) == mode:
            return tree
    label = "Auto Smooth" if use_angle else "Shade Smooth"
    tree = bpy.data.node_groups.new(f"Modeling Toolkit · {label}", "GeometryNodeTree")
    tree[SMOOTH_KEY] = mode
    tree.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    tree.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    group_input = tree.nodes.new("NodeGroupInput")
    group_input.location = (-440, 130)
    output = tree.nodes.new("NodeGroupOutput")
    output.location = (300, 130)
    faces = tree.nodes.new("GeometryNodeSetShadeSmooth")
    faces.location = (-220, 130)
    faces.inputs["Shade Smooth"].default_value = True
    tree.links.new(group_input.outputs["Geometry"], faces.inputs["Geometry"])

    geometry = faces.outputs["Geometry"]
    if use_angle:
        angle = tree.interface.new_socket(name="Angle", in_out="INPUT", socket_type="NodeSocketFloat")
        angle.subtype = "ANGLE"
        angle.min_value = 0.0
        angle.max_value = math.pi
        angle.default_value = math.radians(30)
        measure = tree.nodes.new("GeometryNodeInputMeshEdgeAngle")
        measure.location = (-440, -90)
        compare = tree.nodes.new("FunctionNodeCompare")
        compare.operation = "GREATER_THAN"
        compare.location = (-220, -90)
        tree.links.new(measure.outputs["Unsigned Angle"], compare.inputs["A"])
        tree.links.new(group_input.outputs[angle.identifier], compare.inputs["B"])
        edges = tree.nodes.new("GeometryNodeSetShadeSmooth")
        edges.domain = "EDGE"
        edges.location = (40, 130)
        edges.inputs["Shade Smooth"].default_value = False
        tree.links.new(geometry, edges.inputs["Geometry"])
        tree.links.new(compare.outputs["Result"], edges.inputs["Selection"])
        geometry = edges.outputs["Geometry"]
    tree.links.new(geometry, output.inputs["Geometry"])
    return tree


def apply_shading(context, action, angle):
    use_angle = action == "ANGLE"
    for obj in context.selected_editable_objects:
        if obj.type != "MESH":
            continue
        modifier = next((item for item in obj.modifiers if item.type == "NODES"
                         and item.node_group and item.node_group.get(SMOOTH_KEY)), None)
        if not use_angle and not obj.modifiers:
            for face in obj.data.polygons:
                face.use_smooth = True
            obj.data.update()
            continue
        if use_angle and bpy.app.version < (4, 1, 0):
            for face in obj.data.polygons:
                face.use_smooth = True
            obj.data.use_auto_smooth = True
            obj.data.auto_smooth_angle = angle
            obj.data.update()
            continue
        tree = smooth_group(use_angle)
        if modifier is None:
            modifier = obj.modifiers.new("Toolkit Shading", "NODES")
        modifier.node_group = tree
        if use_angle:
            angle_socket = next(socket for socket in tree.interface.items_tree if socket.name == "Angle")
            set_input(modifier, angle_socket, angle)
        obj.update_tag()


class MTK_OT_bake_primitive(bpy.types.Operator):
    bl_idname = "mtk.bake_primitive"
    bl_label = "Bake Primitive to Mesh"
    bl_description = "Bake the selected primitive's evaluated geometry for direct mesh editing"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        obj = context.object
        return context.mode == "OBJECT" and bool(
            obj and not obj.mtk_owner and not obj.library and primitive_modifier(obj)
        )

    def execute(self, context):
        obj = context.object
        depsgraph = context.evaluated_depsgraph_get()
        mesh = bpy.data.meshes.new_from_object(
            obj.evaluated_get(depsgraph), preserve_all_data_layers=True, depsgraph=depsgraph,
        )
        if not mesh.vertices:
            bpy.data.meshes.remove(mesh)
            self.report({"WARNING"}, "The primitive has no evaluated geometry.")
            return {"CANCELLED"}
        previous = obj.data
        obj.modifiers.clear()
        obj.data = mesh
        remove_unused_mesh(previous)
        return {"FINISHED"}


class MTK_OT_modeling_action(bpy.types.Operator):
    bl_idname = "mtk.modeling_action"
    bl_label = "Modeling Action"
    bl_options = {"REGISTER", "UNDO", "INTERNAL"}

    action: bpy.props.EnumProperty(items=(
        ("ORIGIN", "Origin to Geometry", ""),
        ("SCALE", "Apply Scale", ""),
        ("JOIN", "Join", ""),
        ("SMOOTH", "Shade Smooth", ""),
        ("ANGLE", "Auto Smooth", ""),
    ))

    angle: bpy.props.FloatProperty(
        name="Angle", subtype="ANGLE", min=0.0, max=math.pi, default=math.radians(30),
    )

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and bool(context.selected_editable_objects)

    def invoke(self, context, event):
        if self.action == "ANGLE":
            return context.window_manager.invoke_props_dialog(self)
        return self.execute(context)

    def draw(self, context):
        if self.action == "ANGLE":
            self.layout.prop(self, "angle")

    def execute(self, context):
        selected = context.selected_editable_objects
        if self.action in {"ORIGIN", "SCALE", "JOIN"}:
            if any(obj.mtk_owner for obj in selected):
                self.report({"WARNING"}, "Finalize the Boolean job before editing its object data.")
                return {"CANCELLED"}
            if any(primitive_modifier(obj) for obj in selected):
                self.report({"WARNING"}, "Bake the parametric primitive before editing its object data.")
                return {"CANCELLED"}
        if self.action == "ORIGIN":
            operator, args = bpy.ops.object.origin_set, {"type": "ORIGIN_GEOMETRY"}
        elif self.action == "SCALE":
            operator = bpy.ops.object.transform_apply
            args = {"location": False, "rotation": False, "scale": True, "isolate_users": True}
        elif self.action == "JOIN":
            operator, args = bpy.ops.object.join, {}
        else:
            if not any(obj.type == "MESH" for obj in selected):
                self.report({"WARNING"}, "Select an editable mesh to change shading.")
                return {"CANCELLED"}
            apply_shading(context, self.action, self.angle)
            return {"FINISHED"}
        if not operator.poll():
            self.report({"WARNING"}, "This action is unavailable for the current selection.")
            return {"CANCELLED"}
        return operator(**args)


CLASSES = (MTK_OT_bake_primitive, MTK_OT_modeling_action)
