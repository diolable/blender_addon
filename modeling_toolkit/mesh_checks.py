import bmesh
import bpy


class ModelingError(Exception):
    pass


def check_mesh(mesh):
    if not mesh.polygons:
        return "no faces (empty or open primitive)"
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        if any(not edge.is_manifold or not edge.is_contiguous for edge in bm.edges):
            return "boundary, non-manifold, or inconsistently oriented edges"
        if any(not vertex.is_manifold for vertex in bm.verts):
            return "loose or non-manifold vertices"
        if any(face.calc_area() == 0.0 for face in bm.faces):
            return "zero-area faces"
        # Compute volume separately for each shell. Oppositely oriented shells
        # can cancel in a single whole-mesh sum, even when both bound volume.
        unseen = set(bm.faces)
        while unseen:
            shell = [unseen.pop()]
            for face in shell:
                for edge in face.edges:
                    for neighbor in edge.link_faces:
                        if neighbor in unseen:
                            unseen.remove(neighbor)
                            shell.append(neighbor)
            reference = shell[0].verts[0].co
            volume_times_six = 0.0
            for face in shell:
                points = [vertex.co - reference for vertex in face.verts]
                first = points[0]
                for index in range(1, len(points) - 1):
                    volume_times_six += first.dot(points[index].cross(points[index + 1]))
            if volume_times_six == 0.0:
                return "a closed shell has zero volume"
        return None
    finally:
        bm.free()


def check_object(obj, depsgraph):
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    if mesh is None:
        return "no mesh"
    try:
        return check_mesh(mesh)
    finally:
        evaluated.to_mesh_clear()


def bake_mesh(obj, depsgraph):
    evaluated = obj.evaluated_get(depsgraph)
    mesh = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=True, depsgraph=depsgraph)
    issue = check_mesh(mesh)
    if issue:
        bpy.data.meshes.remove(mesh)
        raise ModelingError(f"{obj.name}: {issue}")
    mesh.name = obj.name
    return mesh


def remove_unused_mesh(mesh):
    if mesh and mesh.users == 0:
        bpy.data.meshes.remove(mesh)


class MTK_OT_check_mesh(bpy.types.Operator):
    bl_idname = "mtk.check_mesh"
    bl_label = "Check Closed Mesh"

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and any(obj.type == "MESH" for obj in context.selected_objects)

    def execute(self, context):
        depsgraph = context.evaluated_depsgraph_get()
        meshes = [obj for obj in context.selected_objects if obj.type == "MESH"]
        failures = []
        for obj in meshes:
            issue = check_object(obj, depsgraph)
            if issue:
                failures.append(f"{obj.name}: {issue}")
        if failures:
            self.report({"WARNING"}, "; ".join(failures))
            return {"CANCELLED"}
        self.report({"INFO"}, f"{len(meshes)} mesh(es) passed the closed-mesh check")
        return {"FINISHED"}


CLASSES = (MTK_OT_check_mesh,)
