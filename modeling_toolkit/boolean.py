import bpy

from .mesh_checks import ModelingError, bake_mesh, check_object, remove_unused_mesh
from .node_inputs import set_input

OPERATIONS = (
    ("UNION", "Union", "Add B to active object A"),
    ("DIFFERENCE", "Difference", "Subtract B from active object A"),
    ("INTERSECT", "Intersect", "Keep the volume shared by A and B"),
    ("DIVIDE", "Divide", "Create three independent meshes"),
    ("LIVE_DIVIDE", "Live Divide", "Create three results that update with either source"),
)
OPERATION_LABELS = {identifier: label for identifier, label, _ in OPERATIONS}
DIVIDE_PARTS = (
    ("A-B", "DIFFERENCE", False),
    ("Intersection", "INTERSECT", False),
    ("B-A", "DIFFERENCE", True),
)
SOURCE_GROUP = "mtk_source_geometry_v1"


class MTK_CollectionLink(bpy.types.PropertyGroup):
    collection: bpy.props.PointerProperty(type=bpy.types.Collection)
    scene: bpy.props.PointerProperty(type=bpy.types.Scene)

    def get_collection(self):
        return self.scene.collection if self.scene else self.collection


class MTK_Source(bpy.types.PropertyGroup):
    object: bpy.props.PointerProperty(type=bpy.types.Object)
    original_collections: bpy.props.CollectionProperty(type=MTK_CollectionLink)
    original_hide_render: bpy.props.BoolProperty()
    original_hidden: bpy.props.BoolProperty()


class MTK_Job(bpy.types.PropertyGroup):
    sources: bpy.props.PointerProperty(type=bpy.types.Collection)
    results: bpy.props.PointerProperty(type=bpy.types.Collection)
    inputs: bpy.props.CollectionProperty(type=MTK_Source)
    finalized: bpy.props.BoolProperty()


def job_poll(scene, collection):
    return collection.mtk_job.results is not None and collection.name in scene.collection.children


def current_job(context):
    collection = context.scene.mtk_current_job
    if collection and job_poll(context.scene, collection):
        return collection
    obj = context.object
    if obj and obj.mtk_owner and job_poll(context.scene, obj.mtk_owner):
        return obj.mtk_owner
    return None


def source_tree():
    for tree in bpy.data.node_groups:
        if tree.bl_idname == "GeometryNodeTree" and tree.get(SOURCE_GROUP):
            return tree
    tree = bpy.data.node_groups.new("Modeling Toolkit · Live Source", "GeometryNodeTree")
    tree[SOURCE_GROUP] = True
    tree.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    socket = tree.interface.new_socket(name="Source", in_out="INPUT", socket_type="NodeSocketObject")
    group_input = tree.nodes.new("NodeGroupInput")
    group_input.location.x = -230
    info = tree.nodes.new("GeometryNodeObjectInfo")
    info.transform_space = "RELATIVE"
    output = tree.nodes.new("NodeGroupOutput")
    output.location.x = 250
    tree.links.new(group_input.outputs[socket.identifier], info.inputs["Object"])
    tree.links.new(info.outputs["Geometry"], output.inputs["Geometry"])
    return tree


def make_result(collection, label, first, second, operation, tree):
    mesh = bpy.data.meshes.new(f"{label} Base")
    mesh.from_pydata([(0, 0, 0)], [], [])
    result = bpy.data.objects.new(label, mesh)
    collection.objects.link(result)
    # Keeping the result at world identity lets Object Info evaluate both the
    # source's modifier stack and world transform without copying either.
    modifier = result.modifiers.new("Live Source", "NODES")
    modifier.node_group = tree
    source_socket = next(socket for socket in tree.interface.items_tree if socket.in_out == "INPUT")
    set_input(modifier, source_socket, first)
    modifier = result.modifiers.new(label, "BOOLEAN")
    modifier.operation = operation
    modifier.solver = "EXACT"
    modifier.object = second
    return result


def next_job(context, title):
    number = context.scene.mtk_job_number + 1
    while bpy.data.collections.get(f"{title} {number:03d}"):
        number += 1
    root = bpy.data.collections.new(f"{title} {number:03d}")
    context.scene.collection.children.link(root)
    root.mtk_job.sources = bpy.data.collections.new("Sources")
    root.mtk_job.results = bpy.data.collections.new("Results")
    root.children.link(root.mtk_job.sources)
    root.children.link(root.mtk_job.results)
    return root, number


def replace_mesh(obj, mesh):
    previous = obj.data
    obj.modifiers.clear()
    obj.data = mesh
    remove_unused_mesh(previous)


def remember_source(root, obj, view_layer):
    record = root.mtk_job.inputs.add()
    record.object = obj
    record.original_hide_render = obj.hide_render
    record.original_hidden = obj.hide_get(view_layer=view_layer)
    scene_roots = {scene.collection: scene for scene in bpy.data.scenes}
    for collection in obj.users_collection:
        link = record.original_collections.add()
        if collection in scene_roots:
            link.scene = scene_roots[collection]
        else:
            link.collection = collection


def move_source(root, record, view_layer):
    obj = record.object
    root.mtk_job.sources.objects.link(obj)
    for item in record.original_collections:
        item.get_collection().objects.unlink(obj)
    obj.mtk_owner = root
    obj.hide_render = True
    obj.select_set(False, view_layer=view_layer)
    obj.hide_set(True, view_layer=view_layer)


def restore_source(root, record, context):
    obj = record.object
    if obj is None:
        return
    # Leave unaffiliated user links alone and restore any surviving old links.
    for item in record.original_collections:
        collection = item.get_collection()
        if collection and obj.name not in collection.objects:
            collection.objects.link(obj)
    sources = root.mtk_job.sources
    if not any(collection != sources for collection in obj.users_collection):
        context.scene.collection.objects.link(obj)
    if sources and obj.name in sources.objects:
        sources.objects.unlink(obj)
    obj.mtk_owner = None
    obj.hide_render = record.original_hide_render
    if obj.name in context.view_layer.objects:
        obj.hide_set(record.original_hidden, view_layer=context.view_layer)


def discard_job(root):
    for obj in list(root.mtk_job.results.objects):
        mesh = obj.data
        bpy.data.objects.remove(obj, do_unlink=True)
        remove_unused_mesh(mesh)
    bpy.data.collections.remove(root.mtk_job.results)
    bpy.data.collections.remove(root.mtk_job.sources)
    bpy.data.collections.remove(root)


def select_results(context, objects):
    for obj in context.selected_objects:
        obj.select_set(False)
    for obj in objects:
        obj.hide_set(False)
        obj.select_set(True)
    context.view_layer.objects.active = objects[0]


def validate_sources(context):
    if context.space_data and context.space_data.type == "VIEW_3D" and context.space_data.local_view:
        raise ModelingError("Exit Local View before starting a Boolean job.")
    selected = context.selected_objects
    active = context.view_layer.objects.active
    if len(selected) != 2 or active not in selected or any(obj.type != "MESH" for obj in selected):
        raise ModelingError("Select exactly two mesh objects. The active object is A.")
    if any(obj.library or obj.override_library for obj in selected):
        raise ModelingError("Make linked or overridden operands local before starting a job.")
    if any(obj.mtk_owner for obj in selected):
        raise ModelingError("Finalize or restore the operands' current Boolean job first.")
    depsgraph = context.evaluated_depsgraph_get()
    for obj in selected:
        if obj.matrix_world.to_3x3().determinant() == 0:
            raise ModelingError(f"{obj.name}: has zero scale")
        if any(scene != context.scene for scene in obj.users_scene):
            raise ModelingError(f"{obj.name}: is shared with another scene")
        if any(collection.library or collection.override_library for collection in obj.users_collection):
            raise ModelingError(f"{obj.name}: is linked to a read-only collection")
        issue = check_object(obj, depsgraph)
        if issue:
            raise ModelingError(f"{obj.name}: {issue}")
    return active, next(obj for obj in selected if obj != active)


class MTK_OT_boolean(bpy.types.Operator):
    bl_idname = "mtk.boolean"
    bl_label = "Modeling Toolkit Boolean"
    bl_options = {"REGISTER", "UNDO"}

    operation: bpy.props.EnumProperty(items=OPERATIONS)

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT"

    def execute(self, context):
        try:
            first, second = validate_sources(context)
        except ModelingError as exc:
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}

        divide = self.operation in {"DIVIDE", "LIVE_DIVIDE"}
        label = "Divide" if divide else OPERATION_LABELS[self.operation]
        parts = DIVIDE_PARTS if divide else ((label, self.operation, False),)
        root, number = next_job(context, f"Boolean {label}")
        outputs = []
        prepared = []
        moved = []
        tree = None
        try:
            tree = source_tree()
            for label, operation, reverse in parts:
                a, b = (second, first) if reverse else (first, second)
                result = make_result(root.mtk_job.results, label, a, b, operation, tree)
                result.mtk_owner = root
                outputs.append(result)
            context.view_layer.update()
            depsgraph = context.evaluated_depsgraph_get()
            for result in outputs:
                if self.operation == "DIVIDE":
                    prepared.append((result, bake_mesh(result, depsgraph)))
                else:
                    issue = check_object(result, depsgraph)
                    if issue:
                        raise ModelingError(f"{result.name}: {issue}")
            for result, mesh in prepared:
                replace_mesh(result, mesh)
            for obj in (first, second):
                remember_source(root, obj, context.view_layer)
            for record in root.mtk_job.inputs:
                moved.append(record)
                move_source(root, record, context.view_layer)
            context.view_layer.update()
            select_results(context, outputs)
        except (ModelingError, RuntimeError, ValueError) as exc:
            for record in reversed(moved):
                restore_source(root, record, context)
            context.view_layer.update()
            select_results(context, [first, second])
            for _, mesh in prepared:
                remove_unused_mesh(mesh)
            discard_job(root)
            if tree and tree.users == 0:
                bpy.data.node_groups.remove(tree)
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}
        context.scene.mtk_job_number = number
        context.scene.mtk_current_job = root
        return {"FINISHED"}


class MTK_OT_job_visibility(bpy.types.Operator):
    bl_idname = "mtk.job_visibility"
    bl_label = "Toggle Job Object Visibility"
    bl_options = {"REGISTER", "UNDO", "INTERNAL"}

    name: bpy.props.StringProperty(options={"SKIP_SAVE"})
    target: bpy.props.EnumProperty(items=(
        ("SOURCES", "Sources", ""), ("RESULT", "Result", ""),
    ))

    def execute(self, context):
        root = current_job(context)
        if root is None:
            return {"CANCELLED"}
        job = root.mtk_job
        if self.target == "SOURCES" and job.sources and not job.finalized:
            objects = list(job.sources.objects)
        elif self.target == "RESULT":
            obj = job.results.objects.get(self.name)
            objects = [obj] if obj else []
        else:
            return {"CANCELLED"}
        objects = [obj for obj in objects if obj.name in context.view_layer.objects]
        if not objects:
            return {"CANCELLED"}
        hide = any(not obj.hide_get() for obj in objects)
        for obj in objects:
            if hide:
                obj.select_set(False)
            obj.hide_set(hide)
        return {"FINISHED"}


class MTK_OT_finalize(bpy.types.Operator):
    bl_idname = "mtk.finalize"
    bl_label = "Finalize Boolean Job"
    bl_options = {"REGISTER", "UNDO"}

    source_action: bpy.props.EnumProperty(
        name="Sources",
        items=(
            ("RESTORE", "Restore Sources", "Restore originals to their previous collections"),
            ("ARCHIVE", "Keep Hidden in Sources", "Keep originals in the job's Sources collection"),
            ("DELETE", "Remove Unreferenced Sources", "Remove originals unless another datablock still uses them"),
        ),
        default="RESTORE",
    )

    @classmethod
    def poll(cls, context):
        root = current_job(context)
        return context.mode == "OBJECT" and root is not None and not root.mtk_job.finalized

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        root = current_job(context)
        job = root.mtk_job
        results = [obj for obj in job.results.objects if obj.mtk_owner == root]
        if not results:
            self.report({"WARNING"}, "This job has no results to finalize.")
            return {"CANCELLED"}
        if any(obj.name not in context.view_layer.objects for obj in results):
            self.report({"WARNING"}, "Include the Results collection in the current view layer first.")
            return {"CANCELLED"}
        prepared = []
        try:
            depsgraph = context.evaluated_depsgraph_get()
            for obj in results:
                prepared.append((obj, bake_mesh(obj, depsgraph)))
        except (ModelingError, RuntimeError, ValueError) as exc:
            for _, mesh in prepared:
                remove_unused_mesh(mesh)
            self.report({"WARNING"}, str(exc))
            return {"CANCELLED"}

        for obj, mesh in prepared:
            replace_mesh(obj, mesh)
            obj.mtk_owner = None
        # Once baked, no result refers to the sources. Check other datablocks
        # before deleting an original, including parent/constraint/Boolean users.
        preserved = []
        for record in job.inputs:
            obj = record.object
            if not obj:
                continue
            if self.source_action == "DELETE":
                # Scene view layers are reported as users while the object is
                # linked. Remove the job's link before testing other references.
                if job.sources and obj.name in job.sources.objects:
                    job.sources.objects.unlink(obj)
                    context.view_layer.update()
                users = bpy.data.user_map(subset=[obj]).get(obj, set())
                if not obj.use_fake_user and not any(user != root for user in users):
                    mesh = obj.data
                    bpy.data.objects.remove(obj, do_unlink=True)
                    remove_unused_mesh(mesh)
                    continue
                preserved.append(obj.name)
            if self.source_action == "ARCHIVE" and job.sources and obj.name in job.sources.objects:
                obj.mtk_owner = None
                obj.hide_render = True
                if obj.name in context.view_layer.objects:
                    obj.select_set(False)
                    obj.hide_set(True)
            else:
                restore_source(root, record, context)
        job.inputs.clear()
        job.finalized = True
        if preserved:
            self.report({"WARNING"}, "Restored referenced sources: " + ", ".join(preserved))
        return {"FINISHED"}


CLASSES = (MTK_CollectionLink, MTK_Source, MTK_Job, MTK_OT_boolean, MTK_OT_job_visibility, MTK_OT_finalize)
