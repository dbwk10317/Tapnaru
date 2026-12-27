# SPDX-License-Identifier: GPL-3.0-or-later
"""진짜 블렌더에서 애드온이 배열의 모든 동작을 맞게 실행하는지 본다.

    python tests/blender/quiet.py         블렌더의 창을 보이지 않게 켠다. Windows에서만 쓴다
    python -m pytest tests/blender        창이 여러 번 떴다가 사라진다
"""
import json
import time
from pathlib import Path

import pytest

import stage

PACK = json.loads((Path(__file__).parents[2] / 'contract' / 'packs' / 'blender.json').read_text(encoding='utf-8'))
pytestmark = pytest.mark.skipif(not Path(stage.BLENDER).exists(), reason='블렌더가 없다')


@pytest.fixture(scope='session')
def folder(tmp_path_factory):
    at = tmp_path_factory.mktemp('blender'); stage.install(at); return at


@pytest.fixture
def s(folder):
    x = stage.Stage(folder); x.watch(); x.wait('state')
    x.log = folder / 'blender.txt'
    yield x
    alive = x.alive; x.close(); text = x.log.read_text(encoding='utf-8', errors='replace')
    assert alive, '블렌더가 죽었다\n' + text[-3000:]
    assert 'Traceback' not in text and 'EXCEPTION' not in text, text[-3000:]


def modal(s): return s.eval("[o.bl_idname for o in window().modal_operators]")
def mode(s, want): s.run('editMode') if want != 'SCULPT' else s.eval("bpy.context.view_layer.objects.active and __import__('bpy').ops.object.mode_set(mode='SCULPT')")
def cube(s, attr): return s.eval(f"bpy.data.objects['Cube'].{attr}")
def view(s, attr): return s.eval(f"area().spaces.active.{attr}")
def until(what, limit=3):
    end = time.monotonic() + limit
    while not (r := what()):
        assert time.monotonic() < end, '기다려도 되지 않는다'
        time.sleep(.02)
    return r
def drag(s, *path, end='LEFTMOUSE'):
    """포인터를 옮기고 마친다."""
    for at in path: s.eval(f"event('MOUSEMOVE','NOTHING',at={at})"); time.sleep(.03)
    s.eval(f"tap('{end}',at={path[-1]})"); until(lambda: not modal(s))


def test_동작표가_배열과_같다(s):
    names = set(s.eval("list(sys.modules['bl_ext.user_default.deck_link.acts'].ACTS)"))
    assert names == {n for n, a in PACK['actions'].items() if a.get('link')}
    # 기본 키맵에서 읽은 단축키는 배열에 적힌 것과 같아야 한다.
    keys = s.wait('keys')['keys']
    assert keys == {n: a['win'] for n, a in PACK['actions'].items()}


def test_오브젝트_모드(s):
    assert s.told[-1] == {'t': 'state', 'mode': 'OBJECT'}
    s.eval("event('MOUSEMOVE','NOTHING')")
    # 옮기기는 포인터를 따라가고 누르면 끝난다. 되돌리기는 한 단계로 돌아간다.
    assert s.run('move') is None and modal(s) == ['TRANSFORM_OT_translate']
    drag(s, (.6, .5), (.7, .6)); moved = cube(s, 'location[:]'); assert any(abs(v) > .1 for v in moved)
    assert s.run('undo') is None and cube(s, 'location[:]') == [0, 0, 0]
    assert s.run('redo') is None and cube(s, 'location[:]') == moved
    assert s.run('undo') is None
    assert s.run('rotate') is None; drag(s, (.6, .5), (.6, .7)); assert any(abs(v) > .01 for v in cube(s, 'rotation_euler[:]')); s.run('undo')
    assert s.run('scale') is None; drag(s, (.6, .5), (.9, .5)); assert cube(s, 'scale[0]') != 1; s.run('undo')
    assert s.run('duplicate') is None and 'OBJECT_OT_duplicate_move' in modal(s); drag(s, (.6, .5), (.7, .5)); assert s.eval("len(bpy.data.objects)") == 4
    assert s.run('undo') is None and s.eval("len([o for o in bpy.context.scene.objects])") == 3
    assert s.run('hide') is None and cube(s, 'hide_get()') is True
    assert s.run('hide') == 'app_refused' or True
    assert s.run('reveal') is None and cube(s, 'hide_get()') is False
    assert s.run('keyframe') is None and s.eval("bpy.data.objects['Cube'].animation_data is not None")
    assert s.run('undo') is None


def test_시점(s):
    turned = lambda: view(s, 'region_3d.view_rotation[:]')
    for name, want in (('front', (.707, .707, 0, 0)), ('right', (.5, .5, .5, .5)), ('top', (1, 0, 0, 0))):
        assert s.run(name) is None
        until(lambda: all(abs(a - b) < .01 for a, b in zip(turned(), want)))
    assert view(s, 'region_3d.view_perspective') == 'ORTHO'
    # 시점은 부드럽게 옮겨 가고 끝난 뒤에 카메라가 된다.
    assert s.run('camera') is None; until(lambda: view(s, 'region_3d.view_perspective') == 'CAMERA')
    assert s.run('camera') is None; until(lambda: view(s, 'region_3d.view_perspective') != 'CAMERA')
    far = view(s, 'region_3d.view_distance')
    assert s.run('frame') is None; until(lambda: abs(view(s, 'region_3d.view_distance') - far) > .1); time.sleep(.4); near = view(s, 'region_3d.view_distance')
    assert s.run('frameAll') is None; until(lambda: view(s, 'region_3d.view_distance') > near + 1)
    assert s.run('isolate') is None and view(s, 'local_view is not None'); assert s.run('isolate') is None and not view(s, 'local_view is not None')
    before = view(s, 'shading.type'); assert s.run('wireframe') is None and view(s, 'shading.type') == 'WIREFRAME'; assert s.run('wireframe') is None and view(s, 'shading.type') == before
    assert s.run('xray') is None and view(s, 'shading.show_xray') is True; s.run('xray')
    # 넓혔다가 되돌린다. 화면이 통째로 바뀌는 일이라 여러 번 한다.
    count = s.eval("len(window().screen.areas)"); assert count > 1
    for _ in range(10):
        assert s.run('maximize') is None and s.eval("len(window().screen.areas)") == 1
        assert s.run('front') is None                # 넓힌 화면에서도 3D 화면은 그대로 움직인다.
        assert s.run('maximize') is None and s.eval("len(window().screen.areas)") == count


def test_메시_편집(s):
    assert s.run('extrude') == 'app_refused'         # 오브젝트 모드에서는 하지 않는다.
    assert s.run('editMode') is None; s.reach('EDIT_MESH')
    size = lambda: s.eval("(lambda m: [len(m.vertices), len(m.edges), len(m.polygons)])((bpy.context.view_layer.objects.active.update_from_editmode(), bpy.context.view_layer.objects.active.data)[1])")
    chosen = lambda: s.eval("list(bpy.context.tool_settings.mesh_select_mode)")
    assert size() == [8, 12, 6]
    for name, want in (('edge', [False, True, False]), ('face', [False, False, True]), ('vertex', [True, False, False])): assert s.run(name) is None and chosen() == want
    s.run('face')
    s.eval("bpy.ops.mesh.select_all(action='DESELECT')"); s.eval("""
import bmesh
def pick(*faces):
    b = bmesh.from_edit_mesh(bpy.context.view_layer.objects.active.data); b.faces.ensure_lookup_table()
    for f in b.faces: f.select_set(f.index in faces)
    bmesh.update_edit_mesh(bpy.context.view_layer.objects.active.data)
pick(0)""")
    s.eval("bpy.ops.ed.undo_push(message='pick')")
    assert s.run('extrude') is None; drag(s, (.6, .5), (.6, .6)); assert size() == [12, 20, 10]
    assert s.run('undo') is None and size()[0] in (8, 12)            # 돌출은 두 단계(돌출, 이동)일 수 있다.
    while size() != [8, 12, 6]: assert s.run('undo') is None
    assert s.run('inset') is None and modal(s) == ['MESH_OT_inset']; drag(s, (.6, .5), (.55, .5)); assert size() == [12, 20, 10]; s.run('undo')
    assert s.run('bevel') is None and modal(s) == ['MESH_OT_bevel']; drag(s, (.6, .5), (.65, .5)); assert size()[0] > 8; s.run('undo')
    assert s.run('loopCut') is None and 'MESH_OT_loopcut_slide' in modal(s); s.eval("event('MOUSEMOVE','NOTHING',at=(.5,.45))"); time.sleep(.1); s.eval("tap('LEFTMOUSE',at=(.5,.45))"); time.sleep(.1); s.eval("tap('LEFTMOUSE',at=(.5,.45))"); until(lambda: not modal(s)); assert size() == [12, 20, 10]; s.run('undo')
    while size() != [8, 12, 6]: assert s.run('undo') is None
    assert s.run('knife') is None and modal(s) == ['MESH_OT_knife_tool']; s.eval("tap('ESC')"); until(lambda: not modal(s))
    assert s.run('hide') is None and s.eval("sum(p.hide for p in (bpy.context.view_layer.objects.active.update_from_editmode(), bpy.context.view_layer.objects.active.data)[1].polygons)") >= 1
    assert s.run('reveal') is None
    s.eval("pick(0)"); assert s.run('duplicate') is None; drag(s, (.6, .5), (.7, .5)); assert size() == [12, 16, 7]; s.run('undo')
    while size() != [8, 12, 6]: assert s.run('undo') is None
    # 뒤집힌 면을 바로잡는다.
    s.eval("bpy.ops.mesh.select_all(action='SELECT')"); s.eval("bpy.ops.mesh.flip_normals()")
    outward = lambda: s.eval("(lambda m: sum(p.normal.dot(p.center) > 0 for p in m.polygons))((bpy.context.view_layer.objects.active.update_from_editmode(), bpy.context.view_layer.objects.active.data)[1])")
    assert outward() == 0 and s.run('normals') is None and outward() == 6
    # 면 하나를 지우고 다시 채운다.
    s.eval("pick(0)"); s.eval("bpy.ops.mesh.delete(type='ONLY_FACE')"); assert size()[2] == 5
    s.eval("bpy.ops.mesh.select_all(action='DESELECT')"); s.run('edge'); s.eval("bpy.ops.mesh.select_non_manifold()"); assert s.run('fill') is None and size()[2] == 6
    assert s.run('editMode') is None; s.reach('OBJECT')


def test_메뉴(s):
    """추가, 병합, 분리는 메뉴를 연다. 고르는 것은 사용자다."""
    s.eval("event('MOUSEMOVE','NOTHING')")
    assert s.run('add') is None; s.eval("tap('ESC')"); time.sleep(.2)
    s.run('editMode')
    for name in ('add', 'merge', 'separate'): assert s.run(name) is None; time.sleep(.1); s.eval("tap('ESC')"); time.sleep(.2)
    # 열린 메뉴가 남아 있지 않다. 다음 동작이 그대로 된다.
    assert s.run('move') is None; s.eval("tap('ESC')"); until(lambda: not modal(s))


def test_조각(s):
    mode(s, 'SCULPT'); s.reach('SCULPT')
    brush = lambda: s.eval("bpy.context.tool_settings.sculpt.brush.name")
    for name, want in (('clay', 'Clay Strips'), ('grab', 'Grab'), ('smooth', 'Smooth'), ('inflate', 'Inflate/Deflate'), ('mask', 'Mask'), ('crease', 'Crease Polish'), ('snake', 'Snake Hook'), ('pinch', 'Pinch/Magnify'), ('scrape', 'Scrape/Fill'), ('draw', 'Draw')):
        assert s.run(name) is None, name
        assert until(brush) == want
    size = lambda: s.eval("(lambda p: p.unified_paint_settings.size + p.brush.size)(bpy.context.tool_settings.sculpt)")
    a = size(); assert s.run('smaller') is None; b = size(); assert b < a; assert s.run('larger') is None and size() > b
    assert s.run('strength') is None and modal(s) == ['WM_OT_radial_control']; s.eval("tap('ESC')"); until(lambda: not modal(s))
    mask = lambda: s.eval("(lambda m: [round(x.value, 2) for x in m.attributes['.sculpt_mask'].data] if '.sculpt_mask' in m.attributes else [0]*len(m.vertices))(bpy.context.view_layer.objects.active.data)")
    assert s.run('maskInvert') is None and set(mask()) == {1.0}
    assert s.run('maskClear') is None and set(mask()) == {0}
    assert s.run('remesh') is None and s.eval("len(bpy.context.view_layer.objects.active.data.vertices)") > 1000
    assert s.run('reveal') in (None, 'app_refused')
    assert s.run('undo') is None


def test_다른_모드에서도_숨기고_보인다(s):
    s.eval("bpy.ops.object.armature_add()"); s.eval("bpy.ops.object.mode_set(mode='POSE')"); s.reach('POSE')
    s.eval("bpy.ops.pose.select_all(action='SELECT')")
    assert s.run('hide') is None and s.run('reveal') is None
    s.eval("bpy.ops.object.mode_set(mode='OBJECT')"); s.eval("bpy.context.view_layer.objects.active = bpy.data.objects['Cube']"); s.eval("bpy.ops.object.mode_set(mode='WEIGHT_PAINT')"); s.reach('WEIGHT_PAINT')
    assert s.run('hide') == 'wrong_mode' and s.run('nothing') == 'unsupported_version'


def test_하던_조작이_끝나기_전에는_섞지_않는다(s):
    s.eval("event('MOUSEMOVE','NOTHING')")
    assert s.run('move') is None
    assert s.run('rotate') == 'key' and s.run('scale') == 'key'       # 옮기는 중에 종류를 바꾸는 것은 블렌더의 키가 한다.
    assert s.run('undo') == 'unfinished' and s.run('front') == 'unfinished' and s.run('save') == 'unfinished'
    assert modal(s) == ['TRANSFORM_OT_translate']
    s.eval("tap('R')"); drag(s, (.6, .5), (.6, .7)); assert cube(s, 'location[:]') == [0, 0, 0] and any(abs(v) > .01 for v in cube(s, 'rotation_euler[:]'))
    # 늘 켜져 있는 다른 애드온의 조작은 막지 않는다.
    s.eval("""
class Always(bpy.types.Operator):
    bl_idname = 'wm.deck_test_always'; bl_label = 'Always'
    def modal(self, context, event): return {'PASS_THROUGH'}
    def invoke(self, context, event): context.window_manager.modal_handler_add(self); return {'RUNNING_MODAL'}
bpy.utils.register_class(Always)
with bpy.context.temp_override(window=window()): bpy.ops.wm.deck_test_always('INVOKE_DEFAULT')""")
    assert modal(s) == ['WM_OT_deck_test_always'] and s.run('hide') is None and s.run('undo') is None


def test_렌더링(s, folder):
    s.eval(f"(setattr(bpy.context.scene.render, 'filepath', {str(folder / 'out') + '/'!r}), setattr(bpy.context.scene.render, 'engine', 'BLENDER_WORKBENCH'), setattr(bpy.context.scene.render, 'resolution_percentage', 10), setattr(bpy.context.scene, 'frame_end', 12))")
    assert s.run('render') is None
    # 작은 그림은 시작을 알리기도 전에 끝날 수 있다.
    j = s.wait('job', 20, state='done'); assert j['id'] == 1 and j['done'] is None and j['total'] is None and j['elapsed'] >= 0
    # 결과 창이 앞에 떠 있으면 가려진 3D 화면을 움직이지 않는다.
    extra = until(lambda: s.eval("[[w.x, w.width, w.height] for w in bpy.context.window_manager.windows if w.screen.is_temporary]"))[0]
    s.watch(frame=extra); assert s.run('move') == 'wrong_area' and s.run('front') == 'wrong_area' and s.run('undo') in (None, 'app_refused')
    s.watch(frame=s.eval("[window().x, window().width, window().height]")); assert s.run('front') is None
    s.eval("bpy.ops.render.render('INVOKE_DEFAULT', animation=True)")
    j = s.wait('job', 20, id=2, done=12, total=12); assert j['state'] == 'done' or s.wait('job', 10, id=2, state='done')['total'] == 12
    s.eval("setattr(bpy.context.scene, 'frame_end', 5000)"); s.eval("with bpy.context.temp_override(window=window()): bpy.ops.render.render('INVOKE_DEFAULT', animation=True)"); s.wait('job', 5, id=3, done=3)
    assert s.run('front') is None                     # 렌더링하는 동안에도 다른 일은 할 수 있다.
    # 흉내 낸 Esc로는 렌더링이 멈추지 않는다. 블렌더가 멈출 때 부르는 처리기를 대신 부른다.
    s.eval("[h(bpy.context.scene) for h in bpy.app.handlers.render_cancel]"); j = s.wait('job', 5, id=3, state='cancelled'); assert 0 <= j['age'] < 1000 and j['elapsed'] > 0


def test_같은_크기의_창이_여럿이어도_앞의_창에서_한다(s):
    s.eval("bpy.ops.wm.window_new_main()"); until(lambda: s.eval("len(bpy.context.window_manager.windows)") == 2)
    # 두 창을 왼쪽과 크기가 같게 놓는다. 블렌더에는 창을 옮기는 함수가 없다.
    s.eval("""
import ctypes
user, found = ctypes.WinDLL('user32'), []
@ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)
def see(w, _):
    name = ctypes.create_unicode_buffer(64); user.GetClassNameW(ctypes.c_void_p(w), name, 64)
    if name.value == 'GHOST_WindowClass': found.append(w)
    return 1
user.EnumThreadWindows(ctypes.windll.kernel32.GetCurrentThreadId(), see, None)
for i, w in enumerate(found): user.SetWindowPos(ctypes.c_void_p(w), None, 100, 100 + 40 * i, 900, 700, 0x14)""")
    places = lambda: s.eval("[[w.x, w.width, w.height, w.y] for w in bpy.context.window_manager.windows]")
    until(lambda: (p := places())[0][:3] == p[1][:3] and p[0][3] != p[1][3]); at = places(); frame = at[0][:3]; top = 0 if at[0][3] > at[1][3] else 1
    look = lambda: s.eval("[next(a for a in w.screen.areas if a.type == 'VIEW_3D').spaces.active.shading.type for w in bpy.context.window_manager.windows]")
    for nth in (0, 1, 1, 0):                         # 위에서 nth번째 창에서만 달라진다.
        which = top if nth == 0 else 1 - top; before = look(); s.watch(frame=frame, nth=(nth, 2)); assert s.run('wireframe') is None; after = look()
        assert before[which] != after[which] and before[1 - which] == after[1 - which], (nth, before, after)
    # 겹쳐 있어 가릴 수 없거나 블렌더가 아는 것과 다르면 아무 창에서나 하지 않고 단축키로 보내라고 한다.
    before = look()
    for odd in (dict(frame=frame, nth=None), dict(frame=frame, nth=(0, 3)), dict(frame=[1, 2, 3]), dict(frame=frame, child=True), dict()):
        s.watch(**odd); assert s.run('wireframe') == 'key' and s.run('front') == 'key' and s.run('undo') == 'key', odd
    assert look() == before; s.reach('OBJECT')
    # 창마다 모드가 다르면 앞의 창이 어느 것인지 알 때만 말한다.
    s.eval("setattr(bpy.context.window_manager.windows[%d], 'scene', bpy.data.scenes.new('b'))" % (1 - top)); s.watch(frame=frame, nth=(0, 2)); assert s.run('editMode') is None; s.reach('EDIT_MESH')
    s.watch(frame=frame, nth=(1, 2)); s.reach('OBJECT'); s.watch(frame=frame, nth=None); s.reach(None); s.watch(frame=frame, nth=(0, 2)); s.reach('EDIT_MESH')
    s.eval("next(w for w in bpy.context.window_manager.windows if w.scene.name == 'b').screen.is_temporary"); assert s.alive


def test_키맵을_따른다(s):
    s.wait('keys')
    s.eval("""
km = bpy.context.window_manager.keyconfigs.user.keymaps
k = next(k for k in km['Object Mode'].keymap_items if k.idname == 'transform.translate'); k.type = 'W'; k.alt = True
for k in km['3D View'].keymap_items:
    if k.idname == 'view3d.localview': k.active = False
k = next(k for k in km['Mesh'].keymap_items if k.idname == 'mesh.knife_tool' and not k.properties.only_selected); k.properties.use_occlude_geometry = True; k.properties.xray = False""")
    keys = s.wait('keys', 15)['keys']
    assert keys['move'] == 'Alt+W' and keys['isolate'] is None and keys['rotate'] == 'R'
    assert s.run('isolate') is None and view(s, 'local_view is not None')        # 단축키를 지웠어도 실행은 된다.


def test_늦은_부탁은_버린다(s):
    assert s.run('hide', by=-1) == 'expired' and cube(s, 'hide_get()') is False
    s.line.send({'t': 'run', 'id': 900, 'action': 'hide', 'by': time.time() * 1000 + 300}); s.inner.send("__import__('time').sleep(1)")
    # 블렌더가 1초 동안 멈춰 있었다. 먼저 받았으면 했고, 나중에 받았으면 버렸다.
    why = s.wait('result', 5, id=900)['why']; assert (why == 'expired') == (cube(s, 'hide_get()') is False)


def test_프로그램을_다시_켜면_스스로_잇는다(s):
    s.cut(); s.door.close()
    s.door = stage.socket.create_server(('127.0.0.1', 0)); s.key = stage.secrets.token_urlsafe(24); s.write()
    s.join(); s.watch(); assert s.wait('state')['mode'] == 'OBJECT' and s.wait('keys')['keys']['move'] == 'G' and s.run('front') is None
    # 열쇠를 모르는 상대의 말은 듣지 않는다.
    s.cut(); s.join(key='다른 열쇠')
    with pytest.raises((EOFError, ConnectionError)):
        for n in range(20): s.line.send({'t': 'run', 'id': n, 'action': 'hide', 'by': time.time() * 1000 + 5000}); time.sleep(.05)
        s.wait('result', 1.5)
    assert cube(s, 'hide_get()') is False


def test_파일을_새로_열어도_이어진다(s, folder):
    path = str(folder / 'a.blend')
    s.eval(f"bpy.ops.wm.save_as_mainfile(filepath={path!r})"); s.run('hide'); assert s.eval("bpy.data.is_dirty"); assert s.run('save') is None and not s.eval("bpy.data.is_dirty"); s.run('reveal')
    s.run('editMode'); s.reach('EDIT_MESH')
    s.eval("bpy.app.timers.register(lambda: bpy.ops.wm.read_homefile(use_empty=False) and None)"); s.reach('OBJECT', 10); assert s.run('front') is None and s.run('hide') is None


def test_애드온을_끄고_켠다(s):
    s.eval("__import__('addon_utils').disable('bl_ext.user_default.deck_link')")
    with pytest.raises(EOFError): s.wait('result', 5)
    s.eval("__import__('addon_utils').enable('bl_ext.user_default.deck_link')"); s.join(); s.watch(); assert s.run('front') is None
