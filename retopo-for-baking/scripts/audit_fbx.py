"""Run in a disposable Blender background process. No file is saved."""
import argparse
import json
import sys
from pathlib import Path
import bpy
import bmesh
from bpy_extras.mesh_utils import mesh_linked_uv_islands

def audit(obj):
    mesh = obj.data
    mesh.calc_loop_triangles()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    edges = list(bm.edges)
    result = dict(name=obj.name, vertices=len(mesh.vertices),
                  polygons=len(mesh.polygons), triangles=len(mesh.loop_triangles),
                  tri_faces=sum(len(f.verts)==3 for f in bm.faces),
                  quads=sum(len(f.verts)==4 for f in bm.faces),
                  ngons=sum(len(f.verts)>4 for f in bm.faces),
                  boundary_edges=sum(e.is_boundary for e in edges),
                  loose_edges=sum(e.is_wire for e in edges),
                  multi_face_edges=sum(len(e.link_faces)>2 for e in edges),
                  inconsistent_edges=sum(e.is_manifold and not e.is_contiguous for e in edges),
                  nonmanifold_vertices=sum(not v.is_manifold for v in bm.verts),
                  zero_area_triangles=sum(t.area==0 for t in mesh.loop_triangles),
                  negative_transform=obj.matrix_world.to_3x3().determinant()<0,
                  uv_layers=list(mesh.uv_layers.keys()))
    bm.free()
    uv = mesh.uv_layers.active
    if uv:
        negative = flat = 0
        for t in mesh.loop_triangles:
            a,b,c = (uv.data[i].uv for i in t.loops)
            area = (b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x)
            negative += area < -1e-12
            flat += abs(area) <= 1e-12
        result.update(active_uv=uv.name, uv_islands=len(mesh_linked_uv_islands(mesh)),
                      negative_uv_triangles=negative, near_zero_uv_triangles=flat)
    else:
        result['active_uv'] = None
    return result

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('fbx',type=Path)
    parser.add_argument('--max-tris',type=int)
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    if not bpy.app.background or not args.fbx.is_file() or args.fbx.suffix.lower()!='.fbx':
        raise ValueError('Run Blender in background with one existing FBX')
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(args.fbx.resolve()),use_anim=False)
    rows = [audit(o) for o in bpy.context.scene.objects if o.type=='MESH']
    if not rows:
        raise RuntimeError('No meshes in FBX')
    total = sum(r['triangles'] for r in rows)
    data = dict(file=args.fbx.name,meshes=rows,total_triangles=total)
    if args.max_tris is not None:
        data.update(limit=args.max_tris,over_budget=total>args.max_tris)
    print('RETOPO_AUDIT '+json.dumps(data),flush=True)

if __name__ == '__main__':
    main()
