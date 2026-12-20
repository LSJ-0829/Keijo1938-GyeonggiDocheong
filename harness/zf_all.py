"""qa_check 의 z-fighting 판정을 그대로(eps 1 mm, |n·n2| > .999, 같은 방향) 상한 없이: 모든 물체 쌍 + 위치 표본.
blender -b f.blend -P zf_all.py -- out.json [eps]"""
import bpy, sys, json, time
from collections import Counter, defaultdict
from mathutils.bvhtree import BVHTree
from mathutils.geometry import intersect_point_tri
argv = sys.argv[sys.argv.index("--") + 1:]
out = argv[0]
eps = float(argv[1]) if len(argv) > 1 else 0.001
cols = tuple(c for c in ("Exterior_Shell", "Interior_Shell", "Openings_Windows", "Openings_Doors", "Entrance_Festoon_Ornament") if c in bpy.data.collections)
names = sorted({o.name for c in cols for o in bpy.data.collections[c].all_objects if o.type == "MESH"})
dg = bpy.context.evaluated_depsgraph_get()
verts, tris, meta = [], [], []
t0 = time.time()
for oi, n in enumerate(names):
    o = bpy.data.objects[n]
    m = o.evaluated_get(dg).to_mesh()
    m.calc_loop_triangles()
    W = o.matrix_world
    base = len(verts)
    verts += [W @ v.co for v in m.vertices]
    for lt in m.loop_triangles:
        a, b, c = (verts[base + k] for k in lt.vertices)
        nn = (b - a).cross(c - a)
        tris.append(tuple(base + k for k in lt.vertices))
        meta.append((oi, nn.normalized() if nn.length > 1e-12 else nn))
    o.evaluated_get(dg).to_mesh_clear()
bvh = BVHTree.FromPolygons(verts, tris, epsilon=0.0)
sets = [set(t) for t in tris]
pairs = set()
for ti, t in enumerate(tris):
    n = meta[ti][1]
    if n.length < 0.5:
        continue
    a, b, c = (verts[i] for i in t)
    cen = (a + b + c) / 3
    for p in (cen, cen.lerp(a, .6), cen.lerp(b, .6), cen.lerp(c, .6)):
        for _, _, tj, _ in bvh.find_nearest_range(p, eps):
            if tj is None or tj == ti or sets[ti] & sets[tj]:
                continue
            n2 = meta[tj][1]
            if n.dot(n2) < 0.999:
                continue
            a2, b2, c2 = (verts[i] for i in tris[tj])
            q = p - n2 * n2.dot(p - a2)
            if intersect_point_tri(q, a2, b2, c2) is not None:
                pairs.add((min(ti, tj), max(ti, tj)))
cnt = Counter(); where = defaultdict(list)
for i, j in pairs:
    oa, ob = names[meta[i][0]], names[meta[j][0]]
    k = f"{oa}<->{ob}" if oa != ob else oa
    cnt[k] += 1
    if len(where[k]) < 400:
        c = sum((verts[x] for x in tris[i]), verts[tris[i][0]] * 0) / 3
        where[k].append([round(c.x, 3), round(c.y, 3), round(c.z, 3)] + [round(x) for x in meta[i][1]])
res = {"n_tris": len(tris), "n_obj": len(names), "s": round(time.time() - t0, 1),
       "pairs": [{"where": k, "n": v, "samples": where[k]} for k, v in cnt.most_common()]}
json.dump(res, open(out, "w", encoding="utf-8"), ensure_ascii=False)
print("ZF_DONE", len(cnt), "object pairs", len(pairs), "tri pairs", res["s"], "s")
