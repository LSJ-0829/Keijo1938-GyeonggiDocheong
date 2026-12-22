"""경기도청 액터를 v3 FBX 메시로 바꿔 끼운다 — 실행 중인 에디터에 UE MCP 로 (v3.14, 2026-12-20).
.venv/Scripts/python -I ue/place_keijo_gyeonggi.py v3 [--dry]

레벨(/Game/Gyeongbokgung)은 'Gyeongseong1938' 배치로 다시 잡혀 있다(광화문 PlayerStart 원점, 지형 8064 m, 2026-12-20 새벽 다른 세션).
그 배치의 경기도청 묶음 = 폴더 Gyeongseong1938/Keijo1938_Gyeonggi:
  Gyeonggi_Exterior_Shell · Interior_Shell · Windows · Door_Frames (+ Gyeonggi_DET_Entrance_Festoon) 모두 (6640, 5010, 3500) yaw 90,
  문짝 71 개 Gyeonggi_DOOR_xx_leaf_y (…/DoorLeaves).
위치 · 방향은 ue/placement.json 을 따른다(2026-12-22 1/600 실측도에 맞춰 옮김. 그 전 (6640, 5010) yaw 90 은 근거 없는 값이었다).
하는 일: 이름이 같은 액터는 StaticMesh 만 /…/{VER}/Meshes 로 바꾸고 변환을 다시 맞춘다, 없는 액터는 새로 놓는다,
  목록에 없는 액터(따로 놓였던 꽃줄 장식 — v3 는 외피 메시에 합쳐 내보냄)는 지운다. 바꾼 액터 패키지는 저장한다.
처음 실행 때 원래 상태를 out/ue/ue_placement_before_v3.json 에 남긴다(있으면 그대로 둠). 옛 에셋은 지우지 않는다.
문 상호작용(여닫기)은 다음 단계(README: UE 단계에서 만든다).
"""
import sys, json, math, os, re, glob
BLD = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/")  # 건물 폴더(이 레포)
sys.path.insert(0, BLD + "/scripts")
from ue_mcp import UeMcp, UeMcpError

VER = next((a for a in sys.argv[1:] if not a.startswith("--")), "v3")
DRY = "--dry" in sys.argv
FOLDER = "Gyeongseong1938/Keijo1938_Gyeonggi"
DOORS = FOLDER + "/DoorLeaves"
MESH = f"/Game/OpenWorldSeoul/Keijo1938/Gyeonggi/{VER}/Meshes"
PROJ = os.environ.get("UE_PROJECT_DIR", os.path.expanduser("~/Documents/Unreal Projects/OpenWorldSeoul")).replace("\\", "/")
EXT = PROJ + "/Content/__ExternalActors__/Gyeongbokgung"
OUTD = BLD + "/out/ue"
man = json.load(open(OUTD + "/gyeonggi_ue_manifest.json", encoding="utf-8"))


def ref(p):
    return {"refPath": p}


def xf(loc, yaw, scale=(1, 1, 1)):
    return {"location": {"x": loc[0], "y": loc[1], "z": loc[2]}, "rotation": {"pitch": 0, "yaw": yaw, "roll": 0},
            "scale": {"x": scale[0], "y": scale[1], "z": scale[2]}}


PK = {}                                                             # 액터 이름 → 외부 액터 패키지(/Game/__ExternalActors__/…)
for _f in glob.glob(EXT + "/**/*.uasset", recursive=True):
    _d = open(_f, "rb").read()
    for _n in set(re.findall(rb"StaticMeshActor_UAID_[0-9A-F]+_[0-9]+", _d)):
        PK.setdefault(_n.decode(), ("/Game/" + os.path.relpath(_f, PROJ + "/Content").replace("\\", "/")[:-len(".uasset")], _f))


def meshof(pr):
    """get_properties 결과 → StaticMesh 경로(비었으면 None; UE 는 빈 값을 'None' 글로 돌려준다)."""
    v = pr.get("StaticMesh")
    return v.get("refPath") if isinstance(v, dict) else None


def save(m, a):
    """MCP save_actor · 패키지 경로 save_assets 는 '에셋 없음'으로 실패 → '패키지.액터이름' 개체 경로로 저장(파일 시각으로 확인)."""
    nm = a["refPath"].rsplit(".", 1)[-1]
    pk, f = PK[nm]
    t0 = os.path.getmtime(f)
    m.asset("save_assets", asset_paths=[f"{pk}.{nm}"])
    assert os.path.getmtime(f) > t0, ("not saved", nm, f)
    return pk


m = UeMcp()
cur = []
for a in (m.scene("get_actors_in_folder", folder_path=FOLDER, recursive=True) or []):
    rc = m.actor("get_root_component", actor=a)
    pr = m.obj("get_properties", instance=rc, properties=["StaticMesh"])
    pr = json.loads(pr) if isinstance(pr, str) else pr
    cur.append(dict(actor=a, label=m.actor("get_label", actor=a), rc=rc, mesh=meshof(pr),
                    xform=m.actor("get_actor_transform", actor=a)))
by = {c["label"]: c for c in cur}
bk = OUTD + "/ue_placement_before_v3.json"
if not os.path.exists(bk) and not DRY:
    json.dump(cur, open(bk, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

pl = json.load(open(BLD + "/ue/placement.json", encoding="utf-8"))     # 1/600 실측도에 맞춘 위치 · 방향(근거는 그 파일 안)
LOC, YAW = tuple(pl["loc_cm"]), pl["yaw_deg"]
c_, s_ = math.cos(math.radians(YAW)), math.sin(math.radians(YAW))
want = {}
for part in ("Exterior_Shell", "Interior_Shell", "Windows", "Door_Frames"):
    an = f"gyeonggi_building_{part}"
    want[f"Gyeonggi_{part}"] = dict(mesh=f"{MESH}/{an}.{an}", xform=xf(LOC, YAW), folder=FOLDER)
for r in man["doorleaves"]:
    x, y, z = r["loc_m"]
    lx, ly, lz = 100 * x, -100 * y, 100 * z                        # 건물 로컬 m → UE 로컬 cm (Y 뒤집힘)
    w = (LOC[0] + lx * c_ - ly * s_, LOC[1] + lx * s_ + ly * c_, LOC[2] + lz)
    rx, ry, rz = r["rot_deg"]
    assert abs(rx) < 0.01 and abs(ry) < 0.01, (r["node"], rx, ry)
    an = f"gyeonggi_doorleaves_{r['asset']}"
    want[f"Gyeonggi_{r['node']}"] = dict(mesh=f"{MESH}/{an}.{an}", xform=xf(w, YAW - rz, r.get("scale", (1, 1, 1))), folder=DOORS)

# 모델 판이 바뀌어 문 번호가 달라지면, 남는 문짝 액터의 이름을 바꿔 새 문짝으로 다시 쓴다(지우고 새로 놓지 않음)
RENAME = list(zip(sorted(k for k in want if k not in by and want[k]["folder"] == DOORS), sorted(k for k in by if k not in want and "_DOOR_" in k)))
for new, old in RENAME:
    by[new] = by.pop(old)
print("문짝 액터 이름 바꿈", len(RENAME))
swap = [k for k in want if k in by]
add = [k for k in want if k not in by]
drop = [k for k in by if k not in want]
dpos = max((math.dist([by[k]["xform"]["location"][a] for a in "xyz"], [want[k]["xform"]["location"][a] for a in "xyz"]) for k in swap), default=0)
print(f"base LOC {LOC} YAW {YAW:.4f} | swap {len(swap)} add {len(add)} drop {drop} | max move {dpos:.2f} cm")
if DRY:
    sys.exit(0)

log = dict(base=dict(loc=LOC, yaw=YAW), renamed=RENAME, swapped=[], added=[], removed=[], saved={})
for k in swap:
    c = by[k]
    if c["label"] != k:
        m.actor("set_label", actor=c["actor"], label=k)
    m.obj("set_properties", instance=c["rc"], values=json.dumps({"StaticMesh": ref(want[k]["mesh"])}))   # values = JSON 글(사전은 False)
    m.actor("set_actor_transform", actor=c["actor"], xform=want[k]["xform"], worldspace=True)
    pr = m.obj("get_properties", instance=c["rc"], properties=["StaticMesh"])
    pr = json.loads(pr) if isinstance(pr, str) else pr
    assert pr["StaticMesh"]["refPath"] == want[k]["mesh"], (k, pr)
    log["saved"][k] = save(m, c["actor"])
    log["swapped"].append(k)
for k in add:
    a = m.scene("add_to_scene_from_asset", asset_path=want[k]["mesh"], name=k, xform=want[k]["xform"])
    m.actor("set_label", actor=a, label=k)
    m.scene("set_actor_folder", actor=a, folder_path=want[k]["folder"])
    log["saved"][k] = save(m, a)
    log["added"].append(k)
for k in drop:                                                      # 지운 액터는 MCP 로 저장할 수 없다(개체 경로가 사라짐) →
    c = by[k]                                                       #   메시를 비워(그림 · 충돌 없음) 저장하고, 패키지 파일은 에디터를 닫은 뒤 지운다
    m.obj("set_properties", instance=c["rc"], values=json.dumps({"StaticMesh": None}))
    pr = m.obj("get_properties", instance=c["rc"], properties=["StaticMesh"])
    pr = json.loads(pr) if isinstance(pr, str) else pr
    assert pr.get("StaticMesh") in (None, "None", ""), (k, pr)
    pk = save(m, c["actor"])
    log["removed"].append(dict(label=k, package=pk, file=PK[c["actor"]["refPath"].rsplit(".", 1)[-1]][1], mesh_cleared=True, delete_file_after_editor_close=True))

# 검증: 폴더 액터가 모두 {VER} 메시를 쓰는지
fin = []
for a in (m.scene("get_actors_in_folder", folder_path=FOLDER, recursive=True) or []):
    rc = m.actor("get_root_component", actor=a)
    pr = m.obj("get_properties", instance=rc, properties=["StaticMesh"])
    pr = json.loads(pr) if isinstance(pr, str) else pr
    fin.append(dict(label=m.actor("get_label", actor=a), mesh=meshof(pr), xform=m.actor("get_actor_transform", actor=a)))
bad = [f["label"] for f in fin if not (f["mesh"] or "").startswith(MESH + "/") and f["label"] not in drop]
log["by_label_before"] = {k: by[k]["mesh"] for k in by}
log["final"] = fin
log["bad"] = bad
json.dump(log, open(OUTD + f"/ue_placement_{VER}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"swapped {len(log['swapped'])} added {len(log['added'])} removed {log['removed']} | final {len(fin)} bad {bad}")
