"""독립 생성된 석재 꽃줄 에셋(gyeonggi_entrance_festoon.blend)을 기존 내부청사 씬(gyeonggi.blend)에 비파괴 통합·배치.

원칙:
- 기존 건물의 모든 컬렉션, 오브젝트, 머티리얼은 단 하나도 수정하거나 삭제하지 않음.
- 오직 전용 컬렉션 `Entrance_Festoon_Ornament` 하위에 `DET_Entrance_Festoon` 오브젝트만 배치.
- 머티리얼은 기존 씬의 `M_Stone__SRC` 데이터블록을 그대로 공유(1 UV = 1 m 'Float2' UV 규약 동일).

실행 예:
  blender -b --disable-autoexec out/gyeonggi.blend -P scripts/ornament_festoon/place_festoon_ornament.py
"""
import os
import sys
import bpy

BLD = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # 건물 폴더(이 레포)
ROOT = os.environ.get("KEIJO1938_ROOT") or os.path.join(os.path.dirname(os.path.dirname(BLD)), "Keijo1938")  # 메인 레포: 사료 data/ · 질감 out/textures
ASSET_BLEND = os.path.join(BLD, "out", "ornament_festoon", "gyeonggi_entrance_festoon.blend")
COLLECTION_NAME = "Entrance_Festoon_Ornament"
OBJECT_NAME = "DET_Entrance_Festoon"
MAT_NAME = "M_Stone__SRC"


def snapshot_existing_scene():
    """기존 건물 무결성 검증용 스냅샷(전용 컬렉션 제외)."""
    snap = {}
    for col in bpy.data.collections:
        if col.name == COLLECTION_NAME:
            continue
        snap[col.name] = sorted(o.name for o in col.objects)
    return snap


def place_ornament():
    if not os.path.isfile(ASSET_BLEND):
        raise FileNotFoundError(f"Standalone asset not found: {ASSET_BLEND}")

    before_snap = snapshot_existing_scene()

    # 1) 기존에 동일 전용 컬렉션이 있으면 해당 전용 컬렉션 내부만 깨끗이 교체(타 컬렉션 무간섭)
    old_col = bpy.data.collections.get(COLLECTION_NAME)
    if old_col is not None:
        for obj in list(old_col.objects):
            data = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            if data and data.users == 0:
                bpy.data.meshes.remove(data)
        bpy.data.collections.remove(old_col)

    # 2) 전용 컬렉션 생성
    orn_col = bpy.data.collections.new(COLLECTION_NAME)
    bpy.context.scene.collection.children.link(orn_col)

    # 3) 독립 에셋(.blend)에서 DET_Entrance_Festoon 오브젝트만 Append
    with bpy.data.libraries.load(ASSET_BLEND, link=False) as (data_from, data_to):
        if OBJECT_NAME not in data_from.objects:
            raise RuntimeError(f"Object {OBJECT_NAME} missing in {ASSET_BLEND}")
        data_to.objects = [OBJECT_NAME]

    orn_obj = data_to.objects[0]
    orn_col.objects.link(orn_obj)
    orn_obj.location = (0.0, 0.0, 0.0)
    orn_obj.rotation_euler = (0.0, 0.0, 0.0)
    orn_obj.scale = (1.0, 1.0, 1.0)

    # 4) 기존 씬의 석재 머티리얼(M_Stone__SRC)을 그대로 연결(중복 M_Stone__SRC.001 정리)
    scene_stone = bpy.data.materials.get(MAT_NAME)
    if scene_stone is None:
        raise RuntimeError(f"Expected existing stone material {MAT_NAME} not found in target scene")
    appended_mats = [s.material for s in orn_obj.material_slots if s.material and s.material != scene_stone]
    orn_obj.data.materials.clear()
    orn_obj.data.materials.append(scene_stone)
    for m in appended_mats:
        if m.users == 0:
            bpy.data.materials.remove(m)

    # 5) 무결성 검증: 기존 컬렉션·오브젝트 변경 0건 확인
    after_snap = snapshot_existing_scene()
    if before_snap != after_snap:
        raise RuntimeError("Integrity check failed: existing building collections changed!")

    print(f"[PLACE] Linked {orn_obj.name} into dedicated collection '{COLLECTION_NAME}'")
    print(f"[PLACE] Material unified to existing '{scene_stone.name}' (users={scene_stone.users})")
    print(f"[PLACE] Existing scene integrity verified OK ({len(after_snap)} untouched collections)")

    bpy.ops.wm.save_mainfile()
    print(f"[PLACE] Saved integrated scene: {bpy.data.filepath}")


if __name__ == "__main__":
    place_ornament()
