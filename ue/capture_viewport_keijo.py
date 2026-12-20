import sys, base64, json, os
import os; ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, "scripts"))
from ue_mcp import UeMcp
m = UeMcp()
def cap(name, loc, rot):
    r = m.call("EditorToolset.EditorAppToolset", "CaptureViewport", {
        "captureTransform": {"location": dict(zip("xyz", loc)), "rotation": dict(zip(("pitch", "yaw", "roll"), rot)),
                             "scale": {"x": 1, "y": 1, "z": 1}},
        "annotations": {"gridSpacing": 0, "gridExtent": 0, "gridHeight": 0, "maxLabelDistance": 0,
                        "classFilter": {"refPath": "/Script/Engine.StaticMeshActor"}, "maxLabels": 0}})
    rv = r["returnValue"] if isinstance(r, dict) and "returnValue" in r else r
    if isinstance(rv, str): rv = json.loads(rv)
    if "returnValue" in rv: rv = rv["returnValue"]
    open(os.path.join(ROOT, "out", "keijo1938", "gyeonggi", f"ue_{name}.png"), "wb").write(base64.b64decode(rv["image"]["data"]))
    print(name, "ok")
for a in sys.argv[1:]:
    n, *v = a.split(","); v = list(map(float, v)); cap(n, v[:3], v[3:])
