"""Run with Blender -b --python-exit-code 1 --python tests/smoke.py, or matching bpy."""
import math
from pathlib import Path
import sys
import tempfile

import bpy
import bmesh

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import modeling_toolkit
from modeling_toolkit.mesh_checks import check_object
from modeling_toolkit.primitives import primitive_modifier


def reset():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for collection in list(bpy.data.collections):
        bpy.data.collections.remove(collection)
    bpy.context.scene.mtk_job_number = 0
    bpy.context.scene.mtk_current_job = None


def add(shape="CUBE", x=0.0):
    assert bpy.ops.mtk.add_primitive(shape=shape) == {"FINISHED"}
    obj = bpy.context.object
    obj.location.x = x
    bpy.context.view_layer.update()
    return obj


def parameter(obj, name, **kwargs):
    bpy.context.view_layer.objects.active = obj
    modifier = primitive_modifier(obj)
    identifier = next(
        item.identifier for item in modifier.node_group.interface.items_tree
        if item.in_out == "INPUT" and item.name == name
    )
    assert bpy.ops.mtk.set_parameter(identifier=identifier, **kwargs) == {"FINISHED"}
    bpy.context.view_layer.update()


def select(*objects):
    for obj in bpy.context.selected_objects:
        obj.select_set(False)
    for obj in objects:
        if obj.hide_get():
            obj.hide_set(False)
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]


def evaluated(obj):
    bpy.context.view_layer.update()
    return obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data


def is_closed(obj):
    return check_object(obj, bpy.context.evaluated_depsgraph_get()) is None


def volume(obj):
    mesh = evaluated(obj)
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        return bm.calc_volume() * abs(obj.matrix_world.to_3x3().determinant())
    finally:
        bm.free()


def assert_volumes(outputs, expected):
    actual = [volume(obj) for obj in outputs]
    assert all(math.isclose(a, b, abs_tol=1e-5) for a, b in zip(actual, expected)), (actual, expected)
    assert all(is_closed(obj) for obj in outputs)


def job():
    return bpy.context.scene.mtk_current_job


def run(operation):
    assert bpy.ops.mtk.boolean(operation=operation) == {"FINISHED"}
    return list(job().mtk_job.results.objects)


def test_primitives():
    reset()
    for shape in ("CUBE", "CYLINDER", "SPHERE", "CONE", "CIRCLE", "PLANE"):
        obj = add(shape)
        mesh = evaluated(obj)
        assert len(mesh.vertices) >= 4, shape
        assert is_closed(obj) == (shape not in {"CIRCLE", "PLANE"}), shape
    cylinder = add("CYLINDER")
    parameter(cylinder, "Segments", integer=12)
    parameter(cylinder, "Radius", scalar=2)
    parameter(cylinder, "Height", scalar=5)
    mesh = evaluated(cylinder)
    assert len(mesh.vertices) == 24
    assert math.isclose(max(v.co.x for v in mesh.vertices), 2, abs_tol=1e-6)
    assert math.isclose(max(v.co.z for v in mesh.vertices) - min(v.co.z for v in mesh.vertices), 5, abs_tol=1e-6)
    cube = add()
    parameter(cube, "Size", size=(2, 3, 4))
    assert_volumes([cube], [24])


def test_boolean():
    for operation, expected in (
        ("UNION", [12]), ("DIFFERENCE", [4]), ("INTERSECT", [4]), ("DIVIDE", [4, 4, 4]),
    ):
        reset()
        first, second = add(), add(x=1)
        select(first, second)
        outputs = run(operation)
        assert_volumes(outputs, expected)
        assert first.hide_get() and second.hide_get()
        assert first.hide_render and second.hide_render
        assert job().mtk_job.sources.objects.get(first.name) == first
        if operation == "DIVIDE":
            assert job().name == "Boolean Divide 001"
            assert [obj.name for obj in outputs] == ["A-B", "Intersection", "B-A"]
            assert all(not obj.modifiers for obj in outputs)
            second.location.x = 1.5
            assert_volumes(outputs, expected)
        else:
            assert outputs[0].modifiers[-1].solver == "EXACT"
        assert bpy.ops.mtk.finalize(source_action="RESTORE") == {"FINISHED"}
        assert not first.hide_get() and not second.hide_get()
        assert not first.hide_render and not second.hide_render


def test_live_finalize():
    reset()
    first, second = add(), add(x=1)
    select(first, second)
    outputs = run("LIVE_DIVIDE")
    assert_volumes(outputs, [4, 4, 4])
    second.location.x = 1.5
    assert_volumes(outputs, [6, 2, 6])
    second.scale.y = 1.5
    assert_volumes(outputs, [6, 2, 10])
    parameter(first, "Size", size=(2, 3, 2))
    assert_volumes(outputs, [9, 3, 9])

    assert bpy.ops.mtk.job_visibility(target="SOURCES") == {"FINISHED"}
    assert not first.hide_get() and not second.hide_get()
    assert bpy.ops.mtk.job_visibility(target="SOURCES") == {"FINISHED"}
    assert first.hide_get() and second.hide_get()
    select(outputs[0])
    assert bpy.ops.mtk.job_visibility(target="RESULT", name=outputs[1].name) == {"FINISHED"}
    assert outputs[1].hide_get()
    holder = bpy.data.objects.new("External Parent User", None)
    bpy.context.scene.collection.objects.link(holder)
    holder.parent = first
    second_name = second.name
    assert bpy.ops.mtk.finalize(source_action="DELETE") == {"FINISHED"}
    assert job().mtk_job.finalized
    assert first == holder.parent and first.mtk_owner is None
    assert bpy.data.objects.get(second_name) is None
    assert all(not obj.modifiers for obj in outputs)
    assert outputs[1].hide_get()
    first.location.x = 50
    assert_volumes(outputs, [9, 3, 9])


def test_live_cylinder():
    reset()
    first, second = add("CYLINDER"), add(x=0.9)
    parameter(first, "Height", scalar=1.6)
    parameter(second, "Size", size=(2, 2.6, 2.4))
    select(first, second)
    outputs = run("LIVE_DIVIDE")
    start_vertices = len(evaluated(outputs[0]).vertices)
    parameter(first, "Segments", integer=8)
    assert len(evaluated(outputs[0]).vertices) != start_vertices
    assert all(is_closed(obj) for obj in outputs)


def test_invalid():
    reset()
    first = add()
    assert bpy.ops.mtk.boolean(operation="DIVIDE") == {"CANCELLED"}
    plane = add("PLANE")
    select(first, plane)
    assert bpy.ops.mtk.boolean(operation="DIVIDE") == {"CANCELLED"}
    second = add(x=5)
    select(first, second)
    before = len(bpy.data.objects), len(bpy.data.collections), len(bpy.data.meshes)
    assert bpy.ops.mtk.boolean(operation="DIVIDE") == {"CANCELLED"}
    assert (len(bpy.data.objects), len(bpy.data.collections), len(bpy.data.meshes)) == before
    assert set(bpy.context.selected_objects) == {first, second}
    assert not first.hide_get() and not second.hide_get()
    second.location.x = 1
    outputs = run("LIVE_DIVIDE")
    second.location.x = 5
    assert bpy.ops.mtk.finalize() == {"CANCELLED"}
    assert all(len(obj.modifiers) == 2 for obj in outputs)
    assert not job().mtk_job.finalized


def test_modeling_actions():
    reset()
    first, second = add(), add(x=4)
    for obj in (first, second):
        select(obj)
        assert bpy.ops.mtk.bake_primitive() == {"FINISHED"}
    select(first, second)
    assert bpy.ops.mtk.modeling_action(action="JOIN") == {"FINISHED"}
    assert len(first.data.polygons) == 12
    first.scale.x = 2
    assert bpy.ops.mtk.modeling_action(action="SCALE") == {"FINISHED"}
    assert tuple(first.scale) == (1, 1, 1)
    assert bpy.ops.mtk.modeling_action(action="ORIGIN") == {"FINISHED"}
    assert bpy.ops.mtk.modeling_action(action="SMOOTH") == {"FINISHED"}
    assert all(face.use_smooth for face in first.data.polygons)
    assert bpy.ops.mtk.modeling_action(action="ANGLE") == {"FINISHED"}
    assert bpy.ops.mtk.check_mesh() == {"FINISHED"}
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    assert bpy.ops.mesh.remove_doubles() == {"FINISHED"}
    assert bpy.ops.mesh.separate(type="LOOSE") == {"FINISHED"}
    bpy.ops.object.mode_set(mode="OBJECT")


def test_save_and_reopen():
    reset()
    first, second = add(), add(x=1)
    first_name, second_name = first.name, second.name
    select(first, second)
    run("LIVE_DIVIDE")
    job().name = "Printing Prototype"
    with tempfile.TemporaryDirectory() as directory:
        filepath = str(Path(directory) / "live.blend")
        assert bpy.ops.wm.save_as_mainfile(filepath=filepath) == {"FINISHED"}
        assert bpy.ops.wm.open_mainfile(filepath=filepath) == {"FINISHED"}
    assert job().name == "Printing Prototype"
    assert len(job().mtk_job.inputs) == 2
    assert bpy.data.objects[first_name].hide_get()
    bpy.data.objects[second_name].location.x = 1.5
    outputs = list(job().mtk_job.results.objects)
    assert_volumes(outputs, [6, 2, 6])
    assert bpy.ops.mtk.finalize(source_action="ARCHIVE") == {"FINISHED"}
    assert all(obj.hide_get() and obj.hide_render for obj in job().mtk_job.sources.objects)


def test_undo():
    reset()
    first, second = add(), add(x=1)
    original_names = {first.name, second.name}
    select(first, second)
    assert bpy.ops.ed.undo_push(message="Before Live Divide") == {"FINISHED"}
    run("LIVE_DIVIDE")
    assert bpy.ops.ed.undo_push(message="After Live Divide") == {"FINISHED"}
    assert bpy.ops.ed.undo() == {"FINISHED"}
    assert {obj.name for obj in bpy.context.scene.objects} == original_names
    assert all(not obj.hide_get() for obj in bpy.context.scene.objects)
    assert bpy.context.scene.mtk_current_job is None


modeling_toolkit.register()
for test in (
    test_primitives, test_boolean, test_live_finalize, test_live_cylinder, test_invalid,
    test_modeling_actions, test_save_and_reopen, test_undo,
):
    test()
    print("PASS", test.__name__, flush=True)
modeling_toolkit.unregister()
print("PASS unregister")
