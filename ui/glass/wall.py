"""블렌더의 직교 카메라로 구부린 세 장의 면을 촬영한다. 사용법은 design/GLASS.md."""
from pathlib import Path
import sys

import bpy
from mathutils import Vector
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / 'shots/glass/study'
# 방향은 안쪽을 가리킨다. 경계는 (가로 또는 세로 위치, 반대축 위치, 기울기).
# 그 다음은 접힌 폭, 말아 올린 높이, 비틀림, 빛을 받는 면의 반사율.
LAYOUTS = {
    'sail': [
        ('up', [(-140, 307, .36), (130, 320, -.19), (410, 51, -.87), (720, -146, -.32), (1420, -210, 0)], 217, -88, .28, .87),
        ('right', [(-128, 944, -1.18), (135, 740, -.36), (319, 614, -1.30), (478, 467, -.74), (655, 251, -.90), (950, 146, -.04)], 316, 136, .21, 1.0),
        ('down', [(-140, 1090, 0), (423, 970, -.73), (807, 581, -.45), (1062, 545, -.04), (1420, 436, -.58)], 245, 117, -.30, .93),
    ],
    'bloom': [
        ('left', [(-124, 460, .42), (163, 486, -.21), (327, 342, -1.42), (480, 220, -.29), (940, 440, 1.33)], 222, -91, .21, .92),
        ('right', [(-124, 1033, -.47), (138, 954, -.26), (304, 767, -1.68), (505, 652, .1), (940, 1160, 1.5)], 348, 131, .24, 1.08),
        ('down', [(-140, 851, -.35), (169, 557, -.37), (486, 534, -.20), (932, 287, -.32), (1420, 418, .84)], 260, -69, .21, 1.04),
    ],
    'arc': [
        ('up', [(-140, 184, .53), (278, 346, .03), (620, 291, -.43), (896, -89, -1.92), (1420, -214, 0)], 201, 83, .24, .94),
        ('left', [(-124, 235, -.60), (182, 240, .51), (336, 481, 1.16), (583, 713, .67), (940, 744, -.53)], 225, -106, .19, 1.0),
        ('right', [(-124, 1331, -1.04), (175, 1008, -.54), (402, 976, .05), (729, 1148, 1.15), (940, 1354, 1.9)], 262, 116, -.28, 1.0),
    ],
}


def curve(t, knots):
    """기울기까지 잇는 3차 곡선."""
    x, y, slopes = np.array(knots).T
    i = np.clip(np.searchsorted(x, t) - 1, 0, len(x) - 2)
    dx = x[i + 1] - x[i]
    s = (t - x[i]) / dx
    return ((1 - s)**2 * ((1 + 2*s) * y[i] + dx * s * slopes[i])
            + s**2 * ((3 - 2*s) * y[i + 1] - dx * (1 - s) * slopes[i + 1]))


def sheet(side, knots, width, lift, twist, albedo, layer):
    vertical = side in ('left', 'right')
    direction = 1 if side in ('right', 'down') else -1
    # 화면 좌표에서 만들고 1280×800의 사방에 8%씩 더 남긴다.
    t, d = np.meshgrid(np.linspace(-120, 920 if vertical else 1400, 380),
                       1740 * np.linspace(0, 1, 260)**1.48)
    cross = curve(t, knots) + direction * d
    x, y = (cross, t) if vertical else (t, cross)
    # 끝은 살짝 말고, 안쪽은 폭이 길게 바뀌는 너울 하나만 남긴다.
    u = d / (width * (1 + twist * np.sin(t / 254 + layer * 2)))
    roll = lift * (1 - np.exp(-u * 1.7)) * np.exp(-.42 * u**2)
    z = (roll + 74 * np.sin(x / 217 + y / 323 + layer * 2.1)
         + 30 * np.cos(y / 144 - x / 365 + layer) + layer * 362)
    coords = np.stack((x - 640, 400 - y, z), -1).reshape(-1, 3).astype('f') / 400
    indices = np.arange(t.size, dtype=np.int32).reshape(t.shape)
    faces = np.stack((indices[:-1, :-1], indices[:-1, 1:], indices[1:, 1:], indices[1:, :-1]), -1)
    if (vertical and direction < 0) or (not vertical and direction > 0):
        faces = faces[..., ::-1]
    mesh = bpy.data.meshes.new(side)
    mesh.vertices.add(len(coords))
    mesh.vertices.foreach_set('co', coords.ravel())
    mesh.loops.add(faces.size)
    mesh.loops.foreach_set('vertex_index', faces.ravel())
    mesh.polygons.add(faces.size // 4)
    mesh.polygons.foreach_set('loop_start', np.arange(0, faces.size, 4, dtype=np.int32))
    mesh.update(calc_edges=True)
    mesh.shade_smooth()
    obj = bpy.data.objects.new(side, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(satin(side, albedo))


def satin(name, albedo):
    # 두 넓은 광원을 고정해 법선에 직접 비춘다. 광선 표본의 잡음이 16비트 지도로 남지 않는다.
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    normal = nodes.new('ShaderNodeNewGeometry').outputs['Normal']

    def facing(direction):
        dot = nodes.new('ShaderNodeVectorMath')
        dot.operation = 'DOT_PRODUCT'
        links.new(normal, dot.inputs[0])
        dot.inputs[1].default_value = direction.normalized()
        return dot.outputs['Value']

    def term(operation, a, b):
        node = nodes.new('ShaderNodeMath')
        node.operation = operation
        for socket, value in zip(node.inputs, (a, b)):
            if isinstance(value, (int, float)):
                socket.default_value = value
            else:
                links.new(value, socket)
        return node.outputs[0]

    luminance = .056
    for pos, energy, glint in [((-.73, .81, .59), .46, .126), ((.87, -.25, .55), .112, .048)]:
        direction = Vector(pos).normalized()
        half = direction + Vector((0, 0, 1))
        diffuse = term('MAXIMUM', facing(direction), 0)
        specular = term('POWER', term('MAXIMUM', facing(half), 0), 23)
        luminance = term('ADD', luminance, term('MULTIPLY', diffuse, energy * albedo))
        luminance = term('ADD', luminance, term('MULTIPLY', specular, glint))
    shader = nodes.new('ShaderNodeEmission')
    links.new(luminance, shader.inputs['Strength'])
    links.new(shader.outputs[0], nodes.new('ShaderNodeOutputMaterial').inputs[0])
    return mat


def studio():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    cam = bpy.data.cameras.new('1280 × 800')
    cam.type = 'ORTHO'
    cam.ortho_scale = 1280 / 400 * 1.16
    sc.camera = bpy.data.objects.new('정면', cam)
    sc.camera.location = (0, 0, 6)
    sc.collection.objects.link(sc.camera)
    sc.render.engine = 'CYCLES'
    sc.render.threads_mode = 'FIXED'
    sc.render.threads = 4
    sc.cycles.device = 'CPU'
    sc.cycles.max_bounces = 0
    sc.cycles.use_denoising = False
    sc.view_settings.view_transform = 'Raw'
    sc.render.dither_intensity = 0
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'BW'
    sc.render.image_settings.color_depth = '16'
    sc.render.resolution_percentage = 100
    return sc


def raw_png(path):
    # Raw로 뽑은 수치에는 sRGB 꼬리표나 촬영 시간이 필요 없다.
    data = path.read_bytes()
    chunks = [data[:8]]
    offset = 8
    while offset < len(data):
        end = offset + int.from_bytes(data[offset:offset + 4], 'big') + 12
        if data[offset + 4:offset + 8] in (b'IHDR', b'IDAT', b'IEND'):
            chunks.append(data[offset:end])
        offset = end
    path.write_bytes(b''.join(chunks))


def render(name, study):
    sc = studio()
    sheet('down', [(-140, -120, 0), (1420, -120, 0)], 264, 16, .08, .95, 0)
    for layer, params in enumerate(LAYOUTS[name], 1):
        sheet(*params, layer)
    sc.cycles.samples = 1 if study else 4
    sc.render.resolution_x, sc.render.resolution_y = (672, 420) if study else (1792, 1120)
    path = STUDY / (name + '.png') if study else ROOT / 'glass/light.png'
    path.parent.mkdir(parents=True, exist_ok=True)
    sc.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    raw_png(path)


if '--' in sys.argv and 'study' in sys.argv[sys.argv.index('--') + 1:]:
    for layout in LAYOUTS:
        render(layout, True)
else:
    render('bloom', False)
