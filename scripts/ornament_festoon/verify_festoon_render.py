"""중앙 현관 석재 꽃줄 장식 자체 검증(Self-Verification) 렌더 스크립트.

기존 gyeonggi.blend 를 변경하지 않고(읽기 전용), 메모리 상에서 Blender Essentials 석재/벽돌 재질과
물리 하늘·사광 조명을 적용하여 다음 검수 뷰를 렌더링함:
1. 정면 직교 뷰 (verify_front_ortho.png) + 47425 원도면 1:1 대조/겹침 (verify_bp_front_sbs/ovl.png)
2. 측면 직교 뷰 — 전체 측면(중앙 꽃다발+이맛돌+띠A 밀착) (verify_side_ortho.png) + 47425 단면 1:1 대조/겹침 (verify_bp_sec_sbs/ovl.png)
3. 측면 직교 뷰 — 우측 늘어뜨림 단독 프로파일(띠A 감싸기 및 벽면 밀착 확인) (verify_side_drop_ortho.png)
4. 평면 직교 뷰 — 띠B 아래 슬라이스(활꼴 돌출 및 대칭 확인) (verify_top_ortho.png)
5. 3/4 아이소메트릭 뷰 — 레퍼런스 3D ISOMETRIC VIEW 동일 각도 클로즈업 (verify_iso_34.png)
6. 중앙 현관 건축 맥락 뷰 — 아치·이맛돌·2층 발코니와 함께 확인 (verify_context_34.png)

실행 예:
  blender -b --disable-autoexec out/gyeonggi.blend -P scripts/ornament_festoon/verify_festoon_render.py
"""
import os
import sys
import math
import bpy
from mathutils import Vector

BLD = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # 건물 폴더(이 레포)
ROOT = os.environ.get("KEIJO1938_ROOT") or os.path.join(os.path.dirname(os.path.dirname(BLD)), "Keijo1938")  # 메인 레포: 사료 data/ · 질감 out/textures
OUT_DIR = os.path.join(BLD, "out", "ornament_festoon")
DWG_47425 = os.path.join(
    ROOT, "data", "buildings", "30_경기도청", "drawings_nara",
    "1909_0000047425_내부청사신축공사설계도_현관정면상세_7.jpg",
)
sys.path.insert(0, os.path.join(BLD, "scripts"))


def setup_cycles_and_lighting(samples: int = 96):
    import essentials_gyeonggi
    for line in essentials_gyeonggi.apply(bpy):
        print("ESS:", line)

    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    cy = sc.cycles
    prefs = bpy.context.preferences.addons["cycles"].preferences
    cy.device = "CPU"
    for dev in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = dev
            prefs.get_devices()
            if any(d.type == dev for d in prefs.devices):
                for d in prefs.devices:
                    d.use = (d.type == dev)
                cy.device = "GPU"
                break
        except TypeError:
            continue
    print("VERIFY DEVICE:", cy.device)

    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.02
    cy.samples = samples
    cy.use_denoising = True
    try:
        cy.denoiser = "OPTIX" if cy.device == "GPU" else "OPENIMAGEDENOISE"
    except TypeError:
        pass
    cy.max_bounces = 8
    cy.diffuse_bounces = 4
    cy.glossy_bounces = 3
    sc.render.image_settings.file_format = "PNG"
    sc.view_settings.view_transform = "AgX"
    try:
        sc.view_settings.look = "AgX - Base Contrast"
    except TypeError:
        pass
    sc.view_settings.exposure = -0.45

    # 부조 음영과 조각 깊이가 선명히 드러나는 사광(좌상단 전방 사선 태양광 + 물리 하늘)
    d_sun = Vector((-0.62, -0.44, 0.65)).normalized()
    world = bpy.data.worlds.new("_VWorld")
    sc.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    sky = nt.nodes.new("ShaderNodeTexSky")
    try:
        sky.sky_type = "NISHITA"
        sky.sun_disc = False
    except (TypeError, AttributeError):
        pass
    sky.sun_elevation = math.asin(d_sun.z)
    sky.sun_rotation = math.atan2(d_sun.x, d_sun.y)
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs[1].default_value = 0.38
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(sky.outputs[0], bg.inputs[0])
    nt.links.new(bg.outputs[0], out.inputs[0])

    # 단면/측면 클리핑 시 건물 벽/띠의 뒷면(Backfacing)이 시커멓게 보이지 않도록 부드러운 단면 회색 셰이더 믹스(메모리 전용)
    for m_name in ("M_Stone__SRC", "M_Brick__SRC", "M_BrickArch__SRC"):
        m = bpy.data.materials.get(m_name)
        if not m or not m.node_tree:
            continue
        nt = m.node_tree
        out_n = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if not out_n or not out_n.inputs["Surface"].is_linked:
            continue
        orig_sock = out_n.inputs["Surface"].links[0].from_socket
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        back_em = nt.nodes.new("ShaderNodeEmission")
        back_em.inputs["Color"].default_value = (0.32, 0.30, 0.28, 1.0) if "Stone" in m_name else (0.28, 0.20, 0.18, 1.0)
        back_em.inputs["Strength"].default_value = 0.65
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(geo.outputs["Backfacing"], mix.inputs["Fac"])
        nt.links.new(orig_sock, mix.inputs[1])
        nt.links.new(back_em.outputs["Emission"], mix.inputs[2])
        nt.links.new(mix.outputs["Shader"], out_n.inputs["Surface"])

    sun = bpy.data.objects.new("_VSun", bpy.data.lights.new("_VSun", "SUN"))
    sc.collection.objects.link(sun)
    sun.data.energy = 4.2
    sun.data.angle = math.radians(1.2)
    sun.rotation_euler = (-d_sun).to_track_quat("-Z", "Y").to_euler()

    cam = bpy.data.objects.new("_VCam", bpy.data.cameras.new("_VCam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    return sc, cam


def look_at(cam, loc, target):
    cam.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def render_ortho(sc, cam, loc, target, ortho_scale, res_x, res_y, path, clip_start=0.05, clip_end=100.0):
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = ortho_scale
    cam.data.clip_start = clip_start
    cam.data.clip_end = clip_end
    look_at(cam, loc, target)
    sc.render.resolution_x = res_x
    sc.render.resolution_y = res_y
    sc.render.resolution_percentage = 100
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print("RENDERED:", path)


def render_persp(sc, cam, loc, target, lens, res_x, res_y, path):
    cam.data.type = "PERSP"
    cam.data.lens = lens
    cam.data.clip_start = 0.05
    cam.data.clip_end = 200.0
    look_at(cam, loc, target)
    sc.render.resolution_x = res_x
    sc.render.resolution_y = res_y
    sc.render.resolution_percentage = 100
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print("RENDERED:", path)


def make_blueprint_overlays(sc, cam):
    """47425 원도면(정면 + 단면)과 픽셀 1:1 비등방 축척 보정 정사영 렌더 저장."""
    # compare_gyeonggi.py 국소 보정(gate_orn_local)과 동일 기준 + 비등방 세로 비율 반영
    cx, kx, gy, kz = 844.5, 111.95, 1819.0, 7.705 / 0.0697
    x0, y0, x1, y1 = 710, 1210, 980, 1410
    w_m = (x1 - x0) / kx
    h_m = (y1 - y0) / kz
    x_mid = ((x0 + x1) * 0.5 - cx) / kx
    z_mid = (gy - (y0 + y1) * 0.5) / kz
    out_w, out_h = (x1 - x0) * 4, (y1 - y0) * 4
    out_h_iso = max(1, int(round(out_w * h_m / w_m)))
    raw_f = os.path.join(OUT_DIR, "verify_bp_front_raw.png")
    cam.data.sensor_fit = "HORIZONTAL"
    render_ortho(
        sc, cam,
        loc=(x_mid, -3.5, z_mid),
        target=(x_mid, 0.0, z_mid),
        ortho_scale=w_m,
        res_x=out_w, res_y=out_h_iso,
        path=raw_f,
    )

    sx0, sy0, sx1, sy1 = 1315, 1220, 1435, 1430
    cy_s = 1375.6 + 0.23 * 111.95
    gz_s = 1819.0 + 0.054 * 110.55
    sw_m = (sx1 - sx0) / kx
    sh_m = (sy1 - sy0) / kz
    y_mid = ((sx0 + sx1) * 0.5 - cy_s) / kx
    sz_mid = (gz_s - (sy0 + sy1) * 0.5) / kz
    sout_w, sout_h = (sx1 - sx0) * 5, (sy1 - sy0) * 5
    sout_h_iso = max(1, int(round(sout_w * sh_m / sw_m)))
    raw_s = os.path.join(OUT_DIR, "verify_bp_sec_raw.png")
    cam.data.sensor_fit = "HORIZONTAL"
    render_ortho(
        sc, cam,
        loc=(1.35, y_mid, sz_mid),
        target=(-1.0, y_mid, sz_mid),
        ortho_scale=sw_m,
        res_x=sout_w, res_y=sout_h_iso,
        path=raw_s,
        clip_start=0.05, clip_end=3.5,
    )

    try:
        from PIL import Image, ImageChops
    except ImportError:
        print("Saved raw blueprint renders (composite with system python3 + PIL).")
        return

    dwg = Image.open(DWG_47425).convert("RGB")
    for tag, crop_box, ren_path, target_sz in (
        ("front", (x0, y0, x1, y1), raw_f, (out_w, out_h)),
        ("sec", (sx0, sy0, sx1, sy1), raw_s, (sout_w, sout_h)),
    ):
        d_im = dwg.crop(crop_box).resize(target_sz, Image.LANCZOS)
        r_im = Image.open(ren_path).convert("RGB").resize(target_sz, Image.LANCZOS)
        sbs = Image.new("RGB", (target_sz[0] * 2, target_sz[1]))
        sbs.paste(d_im, (0, 0))
        sbs.paste(r_im, (target_sz[0], 0))
        sbs.save(os.path.join(OUT_DIR, f"verify_bp_{tag}_sbs.png"))
        ovl = ImageChops.multiply(r_im, d_im)
        ovl.save(os.path.join(OUT_DIR, f"verify_bp_{tag}_ovl.png"))
        print(f"SAVED BLUEPRINT COMPARE: verify_bp_{tag}_sbs.png & _ovl.png")


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    samples = 64 if "--fast" in sys.argv else 112
    sc, cam = setup_cycles_and_lighting(samples=samples)

    # 1. 정면 직교 뷰 (Front Orthographic)
    render_ortho(
        sc, cam,
        loc=(0.0, -4.0, 4.72),
        target=(0.0, 0.0, 4.72),
        ortho_scale=1.78,
        res_x=1440, res_y=1080,
        path=os.path.join(OUT_DIR, "verify_front_ortho.png"),
    )

    # 2. 측면 직교 뷰 — 전체 측면 프로파일 (+X -> -X, 벽면 밀착 및 최대 돌출 깊이 확인)
    render_ortho(
        sc, cam,
        loc=(1.45, -0.35, 4.72),
        target=(0.0, -0.35, 4.72),
        ortho_scale=1.15,
        res_x=1080, res_y=1200,
        path=os.path.join(OUT_DIR, "verify_side_ortho.png"),
        clip_start=0.05, clip_end=3.5,
    )

    # 3. 측면 직교 뷰 — 우측 늘어뜨림 단독 (+X=1.05 에서 X=0.35 까지만 깊이 제한 -> 띠 A 감싸기 단독 검수)
    render_ortho(
        sc, cam,
        loc=(1.05, -0.33, 4.72),
        target=(0.612, -0.33, 4.72),
        ortho_scale=1.02,
        res_x=1000, res_y=1150,
        path=os.path.join(OUT_DIR, "verify_side_drop_ortho.png"),
        clip_start=0.05, clip_end=0.72,
    )

    # 4. 평면 직교 뷰 (Top Orthographic, 띠 B(Z=5.154) 바로 아래 Z=5.145 에서 클립하여 평면 활꼴 돌출 확인)
    render_ortho(
        sc, cam,
        loc=(0.0, -0.34, 5.145),
        target=(0.0, -0.34, 4.30),
        ortho_scale=1.65,
        res_x=1400, res_y=620,
        path=os.path.join(OUT_DIR, "verify_top_ortho.png"),
        clip_start=0.005, clip_end=1.20,
    )

    # 5. 3/4 아이소메트릭 뷰 (레퍼런스 3D ISOMETRIC VIEW 와 동일 사선 방향: 우상단 전방에서 좌하단으로)
    render_ortho(
        sc, cam,
        loc=(-1.55, -1.75, 5.38),
        target=(0.02, -0.30, 4.70),
        ortho_scale=1.65,
        res_x=1440, res_y=1080,
        path=os.path.join(OUT_DIR, "verify_iso_34.png"),
        clip_start=0.1, clip_end=12.0,
    )

    # 6. 중앙 현관 건축 맥락 3/4 뷰 (정문 홍예·이맛돌·2층 발코니와 조화 검수)
    render_persp(
        sc, cam,
        loc=(-2.6, -4.4, 3.85),
        target=(0.0, -0.25, 4.68),
        lens=45,
        res_x=1440, res_y=1080,
        path=os.path.join(OUT_DIR, "verify_context_34.png"),
    )

    # 7. 원도면 47425 1:1 대조 및 겹침(SBS & OVL)
    make_blueprint_overlays(sc, cam)


if __name__ == "__main__":
    main()
