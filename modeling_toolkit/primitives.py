import bpy

from .node_inputs import get_input, set_input

SHAPES = (
    ("CUBE", "Cube", "MESH_CUBE", "GeometryNodeMeshCube", (
        ("Size", "Size", "NodeSocketVector", (2.0, 2.0, 2.0)),
    )),
    ("CYLINDER", "Cylinder", "MESH_CYLINDER", "GeometryNodeMeshCylinder", (
        ("Vertices", "Segments", "NodeSocketInt", 32),
        ("Radius", "Radius", "NodeSocketFloat", 1.0),
        ("Depth", "Height", "NodeSocketFloat", 2.0),
    )),
    ("SPHERE", "Sphere", "MESH_UVSPHERE", "GeometryNodeMeshUVSphere", (
        ("Segments", "Segments", "NodeSocketInt", 32),
        ("Rings", "Rings", "NodeSocketInt", 16),
        ("Radius", "Radius", "NodeSocketFloat", 1.0),
    )),
    ("CONE", "Cone", "MESH_CONE", "GeometryNodeMeshCone", (
        ("Vertices", "Segments", "NodeSocketInt", 32),
        ("Radius Bottom", "Radius", "NodeSocketFloat", 1.0),
        ("Depth", "Height", "NodeSocketFloat", 2.0),
    )),
    ("CIRCLE", "Circle", "MESH_CIRCLE", "GeometryNodeMeshCircle", (
        ("Vertices", "Segments", "NodeSocketInt", 32),
        ("Radius", "Radius", "NodeSocketFloat", 1.0),
    )),
    ("PLANE", "Plane", "MESH_PLANE", "GeometryNodeMeshGrid", (
        ("Size X", "Width", "NodeSocketFloat", 2.0),
        ("Size Y", "Length", "NodeSocketFloat", 2.0),
    )),
)
SHAPE_BY_ID = {shape[0]: shape for shape in SHAPES}
PRIMITIVE_KEY = "mtk_primitive_v1"


def primitive_group(shape_id):
    _, label, _, node_type, settings = SHAPE_BY_ID[shape_id]
    for tree in bpy.data.node_groups:
        if tree.bl_idname == "GeometryNodeTree" and tree.get(PRIMITIVE_KEY) == shape_id:
            return tree

    tree = bpy.data.node_groups.new(f"Modeling Toolkit · {label}", "GeometryNodeTree")
    tree.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    inputs = tree.nodes.new("NodeGroupInput")
    inputs.location = (-250, 0)
    output = tree.nodes.new("NodeGroupOutput")
    output.location = (250, 0)
    primitive = tree.nodes.new(node_type)
    if shape_id in {"CYLINDER", "CONE"}:
        primitive.fill_type = "NGON"
    if shape_id == "CIRCLE":
        primitive.fill_type = "NONE"
    if shape_id == "PLANE":
        primitive.inputs["Vertices X"].default_value = 2
        primitive.inputs["Vertices Y"].default_value = 2

    for target, name, socket_type, default in settings:
        socket = tree.interface.new_socket(name=name, in_out="INPUT", socket_type=socket_type)
        socket.default_value = default
        socket.min_value = 3 if socket_type == "NodeSocketInt" else 0.000001
        if socket_type == "NodeSocketInt":
            socket.max_value = 512
        tree.links.new(inputs.outputs[socket.identifier], primitive.inputs[target])
    tree.links.new(primitive.outputs["Mesh"], output.inputs["Geometry"])
    tree[PRIMITIVE_KEY] = shape_id
    return tree


def primitive_modifier(obj):
    if obj and obj.type == "MESH":
        for modifier in obj.modifiers:
            if modifier.type == "NODES" and modifier.node_group and modifier.node_group.get(PRIMITIVE_KEY):
                return modifier
    return None


class MTK_OT_add_primitive(bpy.types.Operator):
    bl_idname = "mtk.add_primitive"
    bl_label = "Add Parametric Primitive"
    bl_options = {"REGISTER", "UNDO"}

    shape: bpy.props.EnumProperty(
        items=[(identifier, name, name, icon, index)
               for index, (identifier, name, icon, _, _) in enumerate(SHAPES)]
    )

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT"

    def execute(self, context):
        if context.collection.library or context.collection.override_library:
            self.report({"WARNING"}, "Choose a local collection before adding a primitive.")
            return {"CANCELLED"}
        label = SHAPE_BY_ID[self.shape][1]
        tree = primitive_group(self.shape)
        # A point keeps the object selectable before Geometry Nodes evaluates.
        mesh = bpy.data.meshes.new(f"{label} Base")
        mesh.from_pydata([(0.0, 0.0, 0.0)], [], [])
        obj = bpy.data.objects.new(label, mesh)
        context.collection.objects.link(obj)
        obj.location = context.scene.cursor.location
        modifier = obj.modifiers.new(f"{label} Parameters", "NODES")
        modifier.node_group = tree
        for selected in context.selected_objects:
            selected.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
        return {"FINISHED"}


class MTK_OT_set_parameter(bpy.types.Operator):
    bl_idname = "mtk.set_parameter"
    bl_label = "Edit Primitive Parameter"
    bl_options = {"REGISTER", "UNDO", "INTERNAL"}

    identifier: bpy.props.StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    integer: bpy.props.IntProperty(name="Value", min=3, max=512)
    scalar: bpy.props.FloatProperty(name="Value", min=0.000001, unit="LENGTH")
    size: bpy.props.FloatVectorProperty(name="Size", min=0.000001, size=3, unit="LENGTH")

    def get_socket(self, context):
        modifier = primitive_modifier(context.object)
        if modifier:
            for item in modifier.node_group.interface.items_tree:
                if item.item_type == "SOCKET" and item.in_out == "INPUT" and item.identifier == self.identifier:
                    return modifier, item
        return None, None

    @staticmethod
    def property_name(socket):
        return {"NodeSocketInt": "integer", "NodeSocketFloat": "scalar",
                "NodeSocketVector": "size"}[socket.socket_type]

    def invoke(self, context, event):
        modifier, socket = self.get_socket(context)
        if socket is None:
            return {"CANCELLED"}
        name = self.property_name(socket)
        setattr(self, name, get_input(modifier, socket))
        return context.window_manager.invoke_props_dialog(self)

    def draw(self, context):
        _, socket = self.get_socket(context)
        if socket:
            self.layout.prop(self, self.property_name(socket), text=socket.name)

    def execute(self, context):
        modifier, socket = self.get_socket(context)
        if socket is None:
            return {"CANCELLED"}
        name = self.property_name(socket)
        value = getattr(self, name)
        set_input(modifier, socket, tuple(value) if name == "size" else value)
        context.object.update_tag()
        return {"FINISHED"}


CLASSES = (MTK_OT_add_primitive, MTK_OT_set_parameter)
