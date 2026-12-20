"""gyeonggi.blend 점검: 문짝 오브젝트 원점 = 경첩, 닫힘 각도 = gyeonggi_doors.json.
"C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" -b out/keijo1938/gyeonggi/gyeonggi.blend -P scripts/keijo1938/check_gyeonggi_blend.py
"""
import bpy, json, os
OUT = os.path.dirname(bpy.data.filepath)
man = json.load(open(os.path.join(OUT, "gyeonggi_doors.json"), encoding="utf-8"))["doors"]
bad = 0
for d in man:
    o = bpy.data.objects.get(d["node"])
    if o is None:
        print("MISSING", d["node"]); bad += 1; continue
    h = d["hinge_local_m"]
    err = max(abs(o.location.x - h[0]), abs(o.location.y - h[1]), abs(o.location.z - h[2]))
    yaw = round((o.matrix_world.to_euler().z * 57.2958) % 360) % 360
    if err > 0.002 or yaw != d["yaw_closed_deg"] % 360:
        print("BAD", d["node"], tuple(round(v, 3) for v in o.location), h, yaw, d["yaw_closed_deg"]); bad += 1
print("PIVOT_CHECK doors", len(man), "bad", bad)
print("DOOR02", [o.name for o in bpy.data.objects if o.name.startswith("DOOR_02")])
