import math
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from core import geometry as g  # noqa: E402
from core.document import Document  # noqa: E402


def box(dx=10, dy=20, dz=30):
    return g.make_primitive("box", {"dx": dx, "dy": dy, "dz": dz})


def find_face(shape, normal):
    for i in range(g.sub_map(shape, "face").Extent()):
        d = g.describe(shape, "face", i)
        if d["type"] == "평면" and all(abs(a - b) < 1e-6 for a, b in zip(d["normal"], normal)):
            return i
    raise AssertionError("face not found")


def test_step_roundtrip(tmp_path):
    p = tmp_path / "a.step"
    g.write_step([box(), g.make_primitive("cylinder", {"r": 5, "h": 10, "x": 50})], str(p))
    bodies = g.read_step(str(p))
    assert len(bodies) == 2
    assert g.mass_properties(bodies[0])["volume"] == pytest.approx(6000, rel=1e-6)


def test_tessellate_indices_match():
    s = box()
    m = g.tessellate(s)
    assert len(m["faces"]) == 6 and len(m["edges"]) == 12 and len(m["vertices"]) == 8 * 3
    assert all(len(f["idx"]) >= 6 for f in m["faces"])


def test_measure_parallel_faces_and_edge():
    s = box()
    top, bottom = find_face(s, [0, 0, 1]), find_face(s, [0, 0, -1])
    r = g.measure(s, "face", top, s, "face", bottom)
    assert r["distance"] == pytest.approx(30)
    assert r["parallel_distance"] == pytest.approx(30)
    assert r["angle"] == pytest.approx(180)
    lengths = sorted(g.describe(s, "edge", i)["length"] for i in range(12))
    assert lengths[0] == pytest.approx(10) and lengths[-1] == pytest.approx(30)


def test_hole_through_and_diameter():
    s = box(40, 40, 10)
    top = find_face(s, [0, 0, 1])
    h = g.hole(s, top, [20, 20, 10], 8)
    vol = g.mass_properties(h)["volume"]
    assert vol == pytest.approx(40 * 40 * 10 - math.pi * 16 * 10, rel=1e-4)
    cyl = [g.describe(h, "face", i) for i in range(g.sub_map(h, "face").Extent())]
    assert any(d["type"] == "원통면" and d["diameter"] == pytest.approx(8) for d in cyl)


def test_blind_hole_and_center_distance():
    s = box(40, 40, 10)
    top = find_face(s, [0, 0, 1])
    s = g.hole(s, top, [10, 20, 10], 6, depth=4)
    top = find_face(s, [0, 0, 1])
    s = g.hole(s, top, [30, 20, 10], 6, depth=4)
    assert g.mass_properties(s)["volume"] == pytest.approx(16000 - 2 * math.pi * 9 * 4, rel=1e-4)
    circles = [i for i in range(g.sub_map(s, "edge").Extent())
               if g.describe(s, "edge", i)["type"] == "원/호" and abs(g.describe(s, "edge", i)["center"][2] - 10) < 1e-6]
    r = g.measure(s, "edge", circles[0], s, "edge", circles[1])
    assert r["center_distance"] == pytest.approx(20)


def test_push_pull():
    s = box()
    top = find_face(s, [0, 0, 1])
    assert g.mass_properties(g.push_pull(s, top, 5))["volume"] == pytest.approx(10 * 20 * 35)
    assert g.mass_properties(g.push_pull(s, top, -5))["volume"] == pytest.approx(10 * 20 * 25)


def test_fillet_chamfer_shell():
    s = box()
    assert g.mass_properties(g.fillet(s, [0], 2))["volume"] < 6000
    assert g.mass_properties(g.chamfer(s, [0, 1], 1))["volume"] < 6000
    top = find_face(s, [0, 0, 1])
    sh = g.shell(s, [top], 1)
    assert g.mass_properties(sh)["volume"] == pytest.approx(6000 - 8 * 18 * 29, rel=1e-4)


def test_delete_faces_removes_hole():
    s = box(40, 40, 10)
    h = g.hole(s, find_face(s, [0, 0, 1]), [20, 20, 10], 8)
    cyl = [i for i in range(g.sub_map(h, "face").Extent()) if g.describe(h, "face", i)["type"] == "원통면"]
    healed = g.delete_faces(h, cyl)
    assert g.mass_properties(healed)["volume"] == pytest.approx(16000, rel=1e-5)


def test_booleans_and_transforms():
    a = box(10, 10, 10)
    b = g.translate(box(10, 10, 10), 5, 0, 0)
    assert g.mass_properties(g.boolean("union", a, b))["volume"] == pytest.approx(1500)
    assert g.mass_properties(g.boolean("cut", a, b))["volume"] == pytest.approx(500)
    assert g.mass_properties(g.boolean("intersect", a, b))["volume"] == pytest.approx(500)
    assert g.mass_properties(g.scale(a, 2))["volume"] == pytest.approx(8000)
    assert g.mass_properties(g.scale_xyz(a, 1, 2, 3))["volume"] == pytest.approx(6000, rel=1e-6)
    r = g.mass_properties(g.rotate(box(10, 20, 30), "z", 90))
    assert r["size"][0] == pytest.approx(20) and r["size"][1] == pytest.approx(10)
    m = g.mass_properties(g.mirror(a, "yz"))
    assert m["bbox_max"][0] == pytest.approx(0, abs=1e-6)


def test_document_undo_redo(tmp_path):
    d = Document()
    d.new()
    d.add_primitive("box", {"dx": 10, "dy": 10, "dz": 10})
    bid = d.bodies[0].id
    d.replace_shape(bid, g.scale(d.bodies[0].shape, 2), "scale", "scale")
    assert g.mass_properties(d.bodies[0].shape)["volume"] == pytest.approx(8000)
    d.undo()
    assert g.mass_properties(d.bodies[0].shape)["volume"] == pytest.approx(1000)
    d.redo()
    assert g.mass_properties(d.bodies[0].shape)["volume"] == pytest.approx(8000)
    d.undo(); d.undo()
    assert d.bodies == []
    with pytest.raises(g.GeometryError):
        d.undo()


def test_offset_face_and_set_distance():
    s = box(40, 40, 10)
    top = find_face(s, [0, 0, 1])
    r = g.offset_faces(s, {top: 5})
    assert g.mass_properties(r)["size"][2] == pytest.approx(15)
    bottom = find_face(s, [0, 0, -1])
    r = g.set_face_distance(s, top, bottom, 25)
    assert g.mass_properties(r)["size"][2] == pytest.approx(25)
    r = g.set_face_distance(s, top, bottom, 4)
    assert g.mass_properties(r)["size"][2] == pytest.approx(4)


def test_set_hole_and_boss_diameter():
    s = box(40, 40, 10)
    h = g.hole(s, find_face(s, [0, 0, 1]), [20, 20, 10], 8)
    cyl = [i for i in range(g.sub_map(h, "face").Extent()) if g.describe(h, "face", i)["type"] == "원통면"][0]
    for d in (12, 5):
        r = g.set_diameter(h, cyl, d)
        assert g.mass_properties(r)["volume"] == pytest.approx(16000 - math.pi * (d / 2) ** 2 * 10, rel=1e-4)
    c = g.make_primitive("cylinder", {"r": 10, "h": 20})
    side = [i for i in range(g.sub_map(c, "face").Extent()) if g.describe(c, "face", i)["type"] == "원통면"][0]
    r = g.set_diameter(c, side, 30)
    assert g.mass_properties(r)["volume"] == pytest.approx(math.pi * 225 * 20, rel=1e-4)


def test_patterns():
    b = box(5, 5, 5)
    assert len(g.pattern_linear(b, 4, 10, 0, 0)) == 3
    copies = g.pattern_circular(b, 6, "z", 360, [0, 0, 0])
    assert len(copies) == 5
    assert g.mass_properties(copies[2])["center"][0] == pytest.approx(-2.5, abs=1e-6)


def test_step_names_and_colors_roundtrip(tmp_path):
    from core import stepio
    p = tmp_path / "c.step"
    stepio.write_step([
        {"name": "베이스 플레이트", "shape": box(), "color": "#ff0000"},
        {"name": "Pin", "shape": g.translate(g.make_primitive("cylinder", {"r": 2, "h": 9}), 50, 0, 0), "color": "#0080ff"},
    ], str(p))
    parts = stepio.read_step(str(p))
    assert [x["name"] for x in parts] == ["베이스 플레이트", "Pin"]
    assert [x["color"] for x in parts] == ["#ff0000", "#0080ff"]
    assert g.mass_properties(parts[1]["shape"])["center"][0] == pytest.approx(50)


def test_read_assembly_with_locations(tmp_path):
    from OCP.STEPCAFControl import STEPCAFControl_Writer
    from OCP.STEPControl import STEPControl_AsIs
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDataStd import TDataStd_Name
    from OCP.TopLoc import TopLoc_Location
    from OCP.XCAFDoc import XCAFDoc_DocumentTool
    from OCP.gp import gp_Trsf, gp_Vec
    from core import stepio

    doc = stepio._doc()
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    part = st.AddShape(box(10, 10, 10), False)
    TDataStd_Name.Set_s(part, TCollection_ExtendedString("Cube", True))
    asm = st.NewShape()
    TDataStd_Name.Set_s(asm, TCollection_ExtendedString("ASM", True))
    for x in (0, 100):
        t = gp_Trsf()
        t.SetTranslation(gp_Vec(x, 0, 0))
        st.AddComponent(asm, part, TopLoc_Location(t))
    st.UpdateAssemblies()
    w = STEPCAFControl_Writer()
    w.Transfer(doc, STEPControl_AsIs)
    p = str(tmp_path / "asm.step")
    w.Write(p)
    parts = stepio.read_step(p)
    assert [x["name"] for x in parts] == ["Cube", "Cube"]
    xs = sorted(g.mass_properties(x["shape"])["center"][0] for x in parts)
    assert xs == [pytest.approx(5), pytest.approx(105)]


def test_document_goto_timeline():
    d = Document()
    d.new()
    d.add_primitive("box", {"dx": 10, "dy": 10, "dz": 10})
    bid = d.bodies[0].id
    rev0 = d.bodies[0].rev
    d.replace_shape(bid, g.scale(d.bodies[0].shape, 2), "크기", "scale")
    d.replace_shape(bid, g.scale(d.bodies[0].shape, 2), "크기", "scale")
    assert d.bodies[0].rev != rev0
    d.goto(1)
    assert g.mass_properties(d.bodies[0].shape)["volume"] == pytest.approx(1000)
    assert d.bodies[0].rev == rev0
    assert len(d.undone) == 2
    d.goto(3)
    assert g.mass_properties(d.bodies[0].shape)["volume"] == pytest.approx(64000)


def test_cantilever_matches_beam_theory():
    from core import fea
    s = box(100, 10, 10)
    fixed, tip = find_face(s, [-1, 0, 0]), find_face(s, [1, 0, 0])
    r = fea.static_analysis(s, [fixed], [{"faces": [tip], "type": "force", "value": 100, "dir": "-z"}],
                            {"E": 210000, "nu": 0.3, "yield": 275}, "coarse")
    # 오일러-베르누이: δ = FL³/(3EI) = 0.1905 mm, σ = M c / I = 60 MPa
    assert r["max_disp"] == pytest.approx(0.1905, rel=0.03)
    assert r["max_vm"] == pytest.approx(60, rel=0.1)
    assert r["fos"] == pytest.approx(275 / r["max_vm"])
    assert r["applied_force"] == pytest.approx([0, 0, -100], abs=1e-6)


def test_pressure_load_direction_on_concave_part():
    from core import fea
    # L자(오목) 형상에서도 '법선' 압력이 면을 누르는 방향인지
    s = g.boolean("union", box(60, 10, 10), box(10, 10, 40))
    top = [i for i in range(g.sub_map(s, "face").Extent()) if g.describe(s, "face", i).get("normal") == [0, 0, 1]
           and g.describe(s, "face", i)["center"][0] > 20][0]
    left = find_face(s, [-1, 0, 0])
    r = fea.static_analysis(s, [left], [{"faces": [top], "type": "pressure", "value": 1, "dir": "normal"}],
                            {"E": 210000, "nu": 0.3}, "coarse")
    assert r["applied_force"][2] == pytest.approx(-500, rel=1e-6)


def test_mates_coincident_and_concentric():
    from core import assembly
    plate = g.hole(box(40, 40, 10), find_face(box(40, 40, 10), [0, 0, 1]), [20, 20, 10], 10)
    pin = g.rotate(g.translate(g.make_primitive("cylinder", {"r": 5, "h": 30}), 100, 50, 7), "x", 33)
    hole_face = [i for i in range(g.sub_map(plate, "face").Extent()) if g.describe(plate, "face", i)["type"] == "원통면"][0]
    pin_side = [i for i in range(g.sub_map(pin, "face").Extent()) if g.describe(pin, "face", i)["type"] == "원통면"][0]
    pin_bottom = [i for i in range(g.sub_map(pin, "face").Extent())
                  if g.describe(pin, "face", i)["type"] == "평면"][0]
    plate_top = find_face(plate, [0, 0, 1])
    mates = [
        {"id": 1, "type": "concentric", "ref": {"body": 1, "kind": "face", "index": hole_face}, "mov": {"body": 2, "kind": "face", "index": pin_side}},
        {"id": 2, "type": "distance", "offset": 5, "aligned": True, "ref": {"body": 1, "kind": "face", "index": plate_top}, "mov": {"body": 2, "kind": "face", "index": pin_bottom}},
    ]
    shapes = {1: plate, 2: pin}
    res = assembly.solve(mates, shapes, fixed={1})
    assert max(res.values()) < 1e-6
    d = g.describe(shapes[2], "face", pin_side)
    assert d["axis_point"][0] == pytest.approx(20, abs=1e-6) and d["axis_point"][1] == pytest.approx(20, abs=1e-6)
    assert abs(d["axis"][2]) == pytest.approx(1, abs=1e-9)
    assert shapes[1] is plate  # 고정 부품은 그대로
    assert g.describe(shapes[2], "face", pin_bottom)["center"][2] == pytest.approx(15, abs=1e-6)


def test_interference():
    from core import assembly
    hits = assembly.interference([(1, "a", box(10, 10, 10)), (2, "b", g.translate(box(10, 10, 10), 5, 0, 0)),
                                  (3, "c", g.translate(box(10, 10, 10), 50, 0, 0))])
    assert len(hits) == 1 and hits[0]["volume"] == pytest.approx(500)


def test_document_mates_undo_and_fixed():
    d = Document()
    d.new()
    d.add_primitive("box", {"dx": 40, "dy": 40, "dz": 10})
    d.add_primitive("box", {"dx": 10, "dy": 10, "dz": 10, "x": 100, "y": 100, "z": 50})
    a, b = d.bodies
    d.set_fixed(a.id, True)
    top = find_face(a.shape, [0, 0, 1])
    bottom = find_face(b.shape, [0, 0, -1])
    d.add_mate("coincident", {"body": a.id, "kind": "face", "index": top}, {"body": b.id, "kind": "face", "index": bottom})
    assert g.mass_properties(d.body(b.id).shape)["bbox_min"][2] == pytest.approx(10)
    assert d.mate_list()[0]["ok"]
    # 메이트가 있는 부품을 옮겨도 재생성하면 다시 붙는다
    d.replace_shape(b.id, g.translate(d.body(b.id).shape, 0, 0, 30), "이동", "move")
    assert g.mass_properties(d.body(b.id).shape)["bbox_min"][2] == pytest.approx(10)
    assert g.mass_properties(d.body(b.id).shape)["bbox_min"][0] == pytest.approx(100)  # 평면 메이트라 X는 자유
    d.undo(); d.undo()
    assert d.mates == []
    assert g.mass_properties(d.body(b.id).shape)["bbox_min"][2] == pytest.approx(50)


def test_drawing_views_dims_and_exports(tmp_path):
    from core import drawing
    s = g.hole(box(80, 50, 12), find_face(box(80, 50, 12), [0, 0, 1]), [20, 25, 12], 8)
    d = drawing.make_drawing(s, "A3")
    views = {v["id"]: v for v in d["views"]}
    assert set(views) == {"front", "top", "right", "iso"}
    assert views["front"]["bbox"] == pytest.approx([0, 0, 80, 12], abs=1e-6)
    assert views["top"]["bbox"] == pytest.approx([0, 0, 80, 50], abs=1e-6)
    assert any(e["t"] == "circle" and e["r"] == pytest.approx(4) for e in views["top"]["visible"])
    assert views["front"]["hidden"]  # 구멍은 정면도에서 숨은선
    kinds = {(x["view"], x["type"]) for x in d["dims"]}
    assert ("front", "h") in kinds and ("front", "v") in kinds and ("top", "dia") in kinds
    assert d["scale"] in ([2, 1], [1, 1])
    W, H = d["sheet"]["w"], d["sheet"]["h"]
    # 모든 뷰가 윤곽선 안, 표제란과 겹치지 않음
    for v in d["views"]:
        x0, y0, x1, y1 = v["bbox"]
        sx0, sx1 = v["ox"] + x0 * v["scale"], v["ox"] + x1 * v["scale"]
        sy0, sy1 = v["oy"] - y1 * v["scale"], v["oy"] - y0 * v["scale"]
        assert 10 <= sx0 and sx1 <= W - 10 and 10 <= sy0 and sy1 <= H - 10
        assert not (sx1 > W - 10 - 180 and sy1 > H - 10 - 44)
    prims = {"sheet": d["sheet"], "prims": [
        {"t": "line", "p": [20, 20, 100, 20], "s": "thick"}, {"t": "circle", "c": [50, 50], "r": 5, "s": "thick"},
        {"t": "arc", "c": [80, 80], "r": 5, "a0": 0, "a1": 90, "s": "thick"},
        {"t": "poly", "p": [0, 0, 3, 1, 3, -1, 0, 0], "s": "dim", "fill": True},
        {"t": "text", "x": 60, "y": 30, "str": "Ø8 도면", "h": 3.5, "a": "middle", "rot": 90, "s": "dim"}]}
    drawing.export_pdf(prims, str(tmp_path / "a.pdf"))
    drawing.export_dxf(prims, str(tmp_path / "a.dxf"))
    assert (tmp_path / "a.pdf").read_bytes()[:4] == b"%PDF"
    import ezdxf
    msp = ezdxf.readfile(str(tmp_path / "a.dxf")).modelspace()
    assert {e.dxftype() for e in msp} >= {"LINE", "CIRCLE", "ARC", "TEXT"}


def test_sketch_extrude_boss_cut_and_holes():
    from core import sketch
    s = box(40, 40, 10)
    pl = sketch.plane_from_face(s, find_face(s, [0, 0, 1]))
    assert pl["origin"] == pytest.approx([0, 0, 10]) and pl["n"] == pytest.approx([0, 0, 1])
    # 사각형 안에 원 → 링 모양 보스(원은 구멍)
    ents = [{"t": "rect", "x": 10, "y": 10, "w": 20, "h": 20}, {"t": "circle", "c": [20, 20], "r": 5}]
    r = sketch.extrude(s, pl, ents, 5, "boss")
    assert g.mass_properties(r)["volume"] == pytest.approx(16000 + (400 - math.pi * 25) * 5, rel=1e-6)
    # 선 3개로 닫은 삼각형 컷(기본 방향: 면 안쪽)
    tri = [{"t": "line", "p": [5, 5, 15, 5]}, {"t": "line", "p": [15, 5, 5, 15]}, {"t": "line", "p": [5, 15, 5, 5]}]
    r = sketch.extrude(s, pl, tri, 4, "cut")
    assert g.mass_properties(r)["volume"] == pytest.approx(16000 - 50 * 4, rel=1e-6)
    r = sketch.extrude(s, pl, tri, 0, "cut", through=True)
    assert g.mass_properties(r)["volume"] == pytest.approx(16000 - 50 * 10, rel=1e-6)
    # 호 + 선으로 닫은 반원(D자) 새 바디
    d = [{"t": "arc", "c": [0, 0], "r": 10, "a0": 0, "a1": 180}, {"t": "line", "p": [-10, 0, 10, 0]}]
    nb = sketch.extrude(None, sketch.base_plane("xy"), d, 2, "new")
    assert g.mass_properties(nb)["volume"] == pytest.approx(math.pi * 100 / 2 * 2, rel=1e-4)
    with pytest.raises(g.GeometryError):
        sketch.extrude(s, pl, [{"t": "line", "p": [0, 0, 5, 5]}], 3, "boss")


def test_import_dxf_and_make_3d(tmp_path):
    import ezdxf
    from core import import2d, sketch
    d = ezdxf.new("R2010")
    d.header["$INSUNITS"] = 4
    d.layers.add("CENTER", linetype="CENTER" if "CENTER" in d.linetypes else "CONTINUOUS")
    msp = d.modelspace()
    # 60×40 판(폴리선, 한 모서리는 bulge 호 R10), 구멍 Ø10, 중심선(빠져야 함), 치수(빠져야 함)
    msp.add_lwpolyline([(0, 0, 0), (50, 0, 0.41421356), (60, 10, 0), (60, 40, 0), (0, 40, 0)], format="xyb", close=True)
    msp.add_circle((20, 20), 5)
    msp.add_line((-5, 20), (65, 20), dxfattribs={"layer": "CENTER"})
    msp.add_linear_dim(base=(0, -10), p1=(0, 0), p2=(60, 0)).render()
    path = str(tmp_path / "plate.dxf")
    d.saveas(path)
    r = import2d.read_dxf(path)
    assert r["counts"]["aux"] >= 1 and r["counts"]["circle"] == 1
    assert r["bbox"] == pytest.approx([0, 0, 60, 40], abs=1e-6)
    solid = sketch.extrude(None, sketch.base_plane("xy"), r["entities"], 5, "new")
    corner = 100 - math.pi * 100 / 4  # R10 모서리로 깎인 면적
    assert g.mass_properties(solid)["volume"] == pytest.approx((2400 - corner - math.pi * 25) * 5, rel=1e-5)


def test_dxf_inch_units(tmp_path):
    import ezdxf
    from core import import2d
    d = ezdxf.new("R2010")
    d.header["$INSUNITS"] = 1
    d.modelspace().add_circle((0, 0), 1)
    path = str(tmp_path / "inch.dxf")
    d.saveas(path)
    assert import2d.read_dxf(path)["entities"][0]["r"] == pytest.approx(25.4)


def test_revolve_profile():
    from core import sketch
    pl = sketch.base_plane("xz")
    ring = [{"t": "rect", "x": 10, "y": 0, "w": 10, "h": 30}]
    s = sketch.revolve(None, pl, ring, "y", 360)
    assert g.mass_properties(s)["volume"] == pytest.approx(math.pi * (400 - 100) * 30, rel=1e-6)
    half = sketch.revolve(None, pl, ring, "y", 180)
    assert g.mass_properties(half)["volume"] == pytest.approx(math.pi * 300 * 30 / 2, rel=1e-6)
    with pytest.raises(g.GeometryError):
        sketch.revolve(None, pl, [{"t": "rect", "x": -5, "y": 0, "w": 10, "h": 5}], "y", 360)


def test_dxf_wrong_meter_header_read_as_mm(tmp_path):
    import ezdxf
    from core import import2d
    d = ezdxf.new()
    d.header["$INSUNITS"] = 6  # m 로 잘못 적힌 도면
    m = d.modelspace()
    m.add_lwpolyline([(0, 0), (80, 0), (80, 50), (0, 50)], close=True)
    p = tmp_path / "m.dxf"
    d.saveas(p)
    r = import2d.read_dxf(str(p))
    assert r["bbox"] == pytest.approx([0, 0, 80, 50]) and r["note"]
