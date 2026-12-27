# SPDX-License-Identifier: GPL-3.0-or-later
"""태블릿의 동작 이름을 블렌더의 연산자로 옮긴다. 이름은 Deck의 Blender 배열과 같다.

키를 흉내 내지 않으므로 포인터가 어디에 있든, 단축키를 어떻게 바꿨든 3D 화면에서 실행된다.
"""
import sys

import bpy

VIEW, SCREEN, WINDOW = '3D View', 'Screen', 'Window'
OBJECT, MESH, SCULPT = 'Object Mode', 'Mesh', 'Sculpt'
FRAMES, POSE, NONMODAL = 'Frames', 'Pose', 'Object Non-modal'
BRUSHES = 'brushes/essentials_brushes-mesh_sculpt.blend/Brush/'


def _after(mark):
    """이름의 마지막 부분만 견준다. 앞부분은 판마다 다르다."""
    return lambda a, b: str(a).rpartition(mark)[2] == b.rpartition(mark)[2]


# 값이 똑같지 않아도 같은 동작인 속성
_ALIKE = {
    'relative_asset_identifier': _after('/Brush/'),
    'data_path_primary': _after('.brush.'),
    'scalar': lambda a, b: a is not None and (a < 1) == (b < 1),
}


class Act:
    """연산자 하나.

    사용자의 키맵에 같은 동작이 있으면 거기 적힌 속성으로 실행한다. props는 그것을 알아보는 값이고, 키맵에 없을 때는 그대로 쓴다.
    off에 적은 속성이 켜져 있으면 이름만 같은 다른 동작이다. 단축키가 다른 연산자에 걸려 있으면 key에 그 이름을 적는다. 조합만 읽고 실행은 op로 한다.
    """

    def __init__(self, keymap, op, *off, key=None, **props):
        self.keymap, self.op, self.off, self.props = keymap, op, off, props
        self.key = key or op

    @property
    def call(self):
        group, name = self.op.split('.')
        return getattr(getattr(bpy.ops, group), name)

    def items(self, config):
        """키맵에서 이 동작을 부르는 항목"""
        if keymap := config.keymaps.get(self.keymap):
            for k in keymap.keymap_items:
                if k.active and k.idname == self.key and k.map_type == 'KEYBOARD' and k.value == 'PRESS' and (self.key != self.op or self._same(k.properties)):
                    yield k

    def _same(self, p):
        if p is None:
            return False
        return not any(getattr(p, name, False) for name in self.off) \
            and all(_ALIKE.get(name, lambda a, b: a == b)(getattr(p, name, None), want) for name, want in self.props.items())

    def given(self):
        """실행할 때 줄 속성"""
        if self.key != self.op:
            return self.props
        kinds = bpy.context.window_manager.keyconfigs
        for config in (kinds.user, kinds.default):
            for k in self.items(config):
                p = k.properties
                return {r.identifier: getattr(p, r.identifier) for r in p.bl_rna.properties
                        if r.identifier != 'rna_type' and r.type not in {'POINTER', 'COLLECTION'} and p.is_property_set(r.identifier)}
        return self.props


def _axis(name): return Act(VIEW, 'view3d.view_axis', 'align_active', type=name)
def _menu(keymap, name): return Act(keymap, 'wm.call_menu', name=name)
def _pie(keymap, *names, key=None):
    """파이 메뉴. 판마다 이름이 다르면 있는 것을 쓴다."""
    return Act(keymap, 'wm.call_menu_pie', key=key, name=next((n for n in names if hasattr(bpy.types, n)), names[0]))
def _all(action):
    return {'OBJECT': Act(OBJECT, 'object.select_all', action=action), 'EDIT_MESH': Act(MESH, 'mesh.select_all', action=action), 'POSE': Act(POSE, 'pose.select_all', action=action)}
def _pick(kind): return Act(MESH, 'mesh.select_mode', 'use_extend', 'use_expand', type=kind)
def _brush(name): return Act(SCULPT, 'brush.asset_activate', asset_library_type='ESSENTIALS', relative_asset_identifier=BRUSHES + name)


# 동작 → 연산자. 모드마다 연산자가 다르면 모드 → 연산자
ACTS = {
    'undo': Act(SCREEN, 'ed.undo'),
    'redo': Act(SCREEN, 'ed.redo'),
    'save': Act(WINDOW, 'wm.save_mainfile', 'incremental'),
    'render': Act(SCREEN, 'render.render', 'animation', 'use_sequencer_scene', use_viewport=True),
    'maximize': Act(SCREEN, 'screen.screen_full_area', 'use_hide_panels'),
    'editMode': Act(NONMODAL, 'object.mode_set', mode='EDIT', toggle=True),

    'front': _axis('FRONT'),
    'right': _axis('RIGHT'),
    'top': _axis('TOP'),
    'camera': Act(VIEW, 'view3d.view_camera'),
    'frame': Act(VIEW, 'view3d.view_selected', 'use_all_regions'),
    'frameAll': Act(VIEW, 'view3d.view_all', 'use_all_regions', 'center'),
    'isolate': Act(VIEW, 'view3d.localview'),
    'wireframe': Act(VIEW, 'view3d.toggle_shading', type='WIREFRAME'),
    'xray': Act(VIEW, 'view3d.toggle_xray'),

    'move': Act(OBJECT, 'transform.translate'),
    'rotate': Act(OBJECT, 'transform.rotate'),
    'scale': Act(OBJECT, 'transform.resize'),
    'keyframe': Act(OBJECT, 'anim.keyframe_insert'),
    'duplicate': {'OBJECT': Act(OBJECT, 'object.duplicate_move'), 'EDIT_MESH': Act(MESH, 'mesh.duplicate_move')},
    'add': {'OBJECT': _menu(OBJECT, 'VIEW3D_MT_add'), 'EDIT_MESH': _menu(MESH, 'VIEW3D_MT_mesh_add')},
    'hide': {
        'OBJECT': Act(OBJECT, 'object.hide_view_set', 'unselected'),
        'EDIT_MESH': Act(MESH, 'mesh.hide', 'unselected'),
        'SCULPT': Act(SCULPT, 'sculpt.face_set_change_visibility', mode='HIDE_ACTIVE'),
        'POSE': Act(POSE, 'pose.hide', 'unselected'),
        'EDIT_ARMATURE': Act('Armature', 'armature.hide', 'unselected'),
        'EDIT_CURVE': Act('Curve', 'curve.hide', 'unselected'),
        'EDIT_SURFACE': Act('Curve', 'curve.hide', 'unselected'),
        'EDIT_META': Act('Metaball', 'mball.hide_metaelems', 'unselected'),
    },
    'reveal': {
        'OBJECT': Act(OBJECT, 'object.hide_view_clear'),
        'EDIT_MESH': Act(MESH, 'mesh.reveal'),
        'SCULPT': Act(SCULPT, 'paint.hide_show_all', action='SHOW'),
        'POSE': Act(POSE, 'pose.reveal'),
        'EDIT_ARMATURE': Act('Armature', 'armature.reveal'),
        'EDIT_CURVE': Act('Curve', 'curve.reveal'),
        'EDIT_SURFACE': Act('Curve', 'curve.reveal'),
        'EDIT_META': Act('Metaball', 'mball.reveal_metaelems'),
    },

    'extrude': Act(MESH, 'view3d.edit_mesh_extrude_move_normal'),
    'inset': Act(MESH, 'mesh.inset'),
    'bevel': Act(MESH, 'mesh.bevel', affect='EDGES'),
    'loopCut': Act(MESH, 'mesh.loopcut_slide'),
    'knife': Act(MESH, 'mesh.knife_tool', 'only_selected', use_occlude_geometry=True),
    'merge': _menu(MESH, 'VIEW3D_MT_edit_mesh_merge'),
    'fill': Act(MESH, 'mesh.edge_face_add'),
    'vertex': _pick('VERT'),
    'edge': _pick('EDGE'),
    'face': _pick('FACE'),
    'separate': Act(MESH, 'mesh.separate'),
    'normals': Act(MESH, 'mesh.normals_make_consistent', 'inside'),

    'draw': _brush('Draw'),
    'clay': _brush('Clay Strips'),
    'grab': _brush('Grab'),
    'smooth': _brush('Smooth'),
    'inflate': _brush('Inflate/Deflate'),
    'mask': _brush('Mask'),
    'crease': _brush('Crease Polish'),
    'snake': _brush('Snake Hook'),
    'pinch': _brush('Pinch/Magnify'),
    'scrape': _brush('Scrape/Fill'),
    'smaller': Act(SCULPT, 'brush.scale_size', scalar=0.9),
    'larger': Act(SCULPT, 'brush.scale_size', scalar=1 / 0.9),
    'strength': Act(SCULPT, 'wm.radial_control', data_path_primary='tool_settings.sculpt.brush.strength'),
    'remesh': Act(SCULPT, 'object.voxel_remesh'),
    'maskInvert': Act(SCULPT, 'paint.mask_flood_fill', mode='INVERT'),
    'maskClear': Act(SCULPT, 'paint.mask_flood_fill', mode='VALUE', value=0.0),

    # 보기와 모드
    'viewPie': _pie(VIEW, 'VIEW3D_MT_view_pie'),
    'shadingPie': _pie(VIEW, 'VIEW3D_MT_shading_pie'),
    'modePie': _pie(NONMODAL, 'VIEW3D_MT_object_mode_pie', key='view3d.object_mode_pie_or_toggle'),
    'perspOrtho': Act(VIEW, 'view3d.view_persportho'),
    'back': _axis('BACK'),
    'left': _axis('LEFT'),
    'bottom': _axis('BOTTOM'),

    # 시간
    'play': Act(FRAMES, 'screen.animation_play', 'reverse'),
    'prevKey': Act(FRAMES, 'screen.keyframe_jump', next=False),
    'nextKey': Act(FRAMES, 'screen.keyframe_jump', next=True),
    'firstFrame': Act(FRAMES, 'screen.frame_jump', end=False),
    'lastFrame': Act(FRAMES, 'screen.frame_jump', end=True),
    'keyDelete': Act(OBJECT, 'anim.keyframe_delete_v3d'),

    'selectAll': _all('SELECT'),
    'deselectAll': _all('DESELECT'),
    'join': Act(OBJECT, 'object.join'),
    'apply': _menu(OBJECT, 'VIEW3D_MT_object_apply'),
    'origin': Act(OBJECT, 'object.origin_set', type='ORIGIN_GEOMETRY'),
    'cursorPie': _pie(VIEW, 'VIEW3D_MT_snap_pie'),
    'parent': Act(OBJECT, 'object.parent_set'),
    'parentClear': Act(OBJECT, 'object.parent_clear'),
    'mirror': Act(OBJECT, 'transform.mirror'),
    'duplicateLinked': Act(OBJECT, 'object.duplicate_move_linked'),

    'bridge': Act(MESH, 'mesh.bridge_edge_loops'),
    # Alt+클릭과 같은 연산자. 포인터 아래의 모서리에서 시작하고, 면 모드에서는 면 띠를 고른다.
    'loopSelect': Act(MESH, 'mesh.loop_select', extend=False),
    'loopAdd': Act(MESH, 'mesh.loop_select', extend=True),
    'selectLinked': Act(MESH, 'mesh.select_linked_pick', deselect=False),
    'edgeMenu': _menu(MESH, 'VIEW3D_MT_edit_mesh_edges'),
    'deleteMenu': _menu(MESH, 'VIEW3D_MT_edit_mesh_delete'),
    'extrudeMenu': _menu(MESH, 'VIEW3D_MT_edit_mesh_extrude'),
    'bevelVertex': Act(MESH, 'mesh.bevel', affect='VERTICES'),

    'maskPie': _pie(SCULPT, 'VIEW3D_MT_sculpt_mask_edit_pie'),
    'faceSetPie': _pie(SCULPT, 'VIEW3D_MT_sculpt_face_sets_edit_pie'),
    'automaskPie': _pie(SCULPT, 'VIEW3D_MT_mesh_paint_automasking_pie', 'VIEW3D_MT_sculpt_automasking_pie'),
    'symmetryX': Act(SCULPT, 'wm.context_toggle', data_path='object.use_mesh_mirror_x'),

    'poseCopy': Act(POSE, 'pose.copy'),
    'posePaste': Act(POSE, 'pose.paste', 'flipped'),
    'posePasteFlipped': Act(POSE, 'pose.paste', flipped=True),
    'breakdown': Act(POSE, 'pose.breakdown'),
    'selectMirror': Act(POSE, 'pose.select_mirror'),
    'clearLoc': Act(POSE, 'pose.loc_clear'),
    'clearRot': Act(POSE, 'pose.rot_clear'),
    'clearScale': Act(POSE, 'pose.scale_clear'),
    'clearAll': Act(POSE, 'pose.transforms_clear'),
}
# 다이내믹 토폴로지를 켰으면 같은 키가 다른 연산자를 부른다.
_FLOOD = Act(SCULPT, 'sculpt.detail_flood_fill')
# 3D 화면이 없어도 되는 것
_ANYWHERE = {SCREEN, WINDOW, FRAMES}
# 옮기는 도중에 누르면 블렌더가 그 자리에서 종류를 바꾸는 것
_SWITCHING = {'move', 'rotate', 'scale'}
# 이미 그 선택 모드면 블렌더는 할 일이 없다며 CANCELLED를 돌려준다. 실패가 아니다.
_PICKED = {'vertex': (True, False, False), 'edge': (False, True, False), 'face': (False, False, True)}


def mode_of(window):
    """지금 모드. 메시를 편집하면 EDIT_MESH처럼 bpy.context.mode와 같은 이름을 쓴다."""
    ob = window.view_layer.objects.active
    mode = ob.mode if ob else 'OBJECT'
    return 'EDIT_' + ob.type if mode == 'EDIT' else mode


def _act(name, mode):
    act = ACTS.get(name)
    return act.get(mode) if isinstance(act, dict) else act


# ── 실행 ──

class DECK_OT_pointer(bpy.types.Operator):
    """포인터의 자리를 읽는다. 블렌더는 사건 안에서만 자리를 알려 준다."""
    bl_idname = 'deck.pointer'
    bl_label = 'Deck Pointer'
    bl_options = {'INTERNAL'}
    at = (0, 0)

    def invoke(self, _context, event):
        DECK_OT_pointer.at = (event.mouse_x, event.mouse_y)
        return {'CANCELLED'}


def _inside(r, at): return r.x <= at[0] < r.x + r.width and r.y <= at[1] < r.y + r.height


def _under(all, at):
    """포인터 아래에 있는 것. 없으면 가장 큰 것"""
    return next((a for a in all if _inside(a, at)), None) or max(all, key=lambda a: a.width * a.height, default=None)


def _working(window):
    """다 마칠 때까지 입력을 혼자 받는 조작. 렌더링처럼 뒤에서 도는 것과 다른 애드온이 늘 켜 두는 것은 세지 않는다."""
    for op in window.modal_operators:
        name = op.bl_idname
        if not name.startswith('RENDER_OT_') and '_bake' not in name and bpy.types.Operator.bl_rna_get_subclass_py(name) is None:
            return name
    return None


def run(name, window, visible):
    """실행한다. 하지 않았으면 그 까닭을 돌려준다.

    visible이 거짓이면 설정이나 렌더링 결과처럼 따로 뜬 창이 앞에 있다. 가려진 3D 화면을 움직이지 않는다.
    """
    if name not in ACTS:
        return 'unsupported_version'
    act = _act(name, mode_of(window))
    if act is None:
        return 'wrong_mode'
    if working := _working(window):
        return 'key' if name in _SWITCHING and working.startswith('TRANSFORM_OT_') else 'unfinished'
    if _PICKED.get(name) == tuple(window.scene.tool_settings.mesh_select_mode):
        return None

    context = bpy.context
    with context.temp_override(window=window):
        bpy.ops.deck.pointer('INVOKE_DEFAULT')
    areas = list(window.screen.areas)
    if act.keymap not in _ANYWHERE:
        areas = [a for a in areas if a.type == 'VIEW_3D'] if visible else []
    area = _under(areas, DECK_OT_pointer.at)
    if area is None:
        return 'wrong_area'
    region = _under([r for r in area.regions if r.type == 'WINDOW'], DECK_OT_pointer.at)
    with context.temp_override(window=window, area=area, region=region):
        if name == 'remesh' and _FLOOD.call.poll():
            act = _FLOOD
        try:
            # 두 번째 값이 참이어야 되돌리기에 한 단계로 남는다.
            if not act.call.poll() or 'CANCELLED' in act.call('INVOKE_DEFAULT', True, **act.given()):
                return 'app_refused'
        except (RuntimeError, TypeError, AttributeError):
            return 'app_refused'        # 고른 것이 없거나, 이 판에는 없는 연산자다.
    return None


# ── 단축키 ──

_NAMES = {
    'ZERO': '0', 'ONE': '1', 'TWO': '2', 'THREE': '3', 'FOUR': '4', 'FIVE': '5', 'SIX': '6', 'SEVEN': '7', 'EIGHT': '8', 'NINE': '9',
    'NUMPAD_PERIOD': 'NumDot', 'SPACE': 'Space', 'RET': 'Enter', 'ESC': 'Esc', 'TAB': 'Tab', 'BACK_SPACE': 'Backspace', 'DEL': 'Delete',
    'UP_ARROW': 'Up', 'DOWN_ARROW': 'Down', 'LEFT_ARROW': 'Left', 'RIGHT_ARROW': 'Right', 'HOME': 'Home', 'END': 'End', 'PAGE_UP': 'PageUp', 'PAGE_DOWN': 'PageDown',
    'COMMA': 'Comma', 'PERIOD': 'Period', 'SLASH': 'Slash', 'SEMI_COLON': 'Semicolon', 'QUOTE': 'Quote', 'LEFT_BRACKET': 'LBracket', 'RIGHT_BRACKET': 'RBracket',
    'BACK_SLASH': 'Backslash', 'MINUS': 'Minus', 'EQUAL': 'Equal', 'ACCENT_GRAVE': 'Backquote',
    **{f'NUMPAD_{n}': f'Num{n}' for n in range(10)}, **{f'F{n}': f'F{n}' for n in range(1, 25)}, **{c: c for c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'},
}
_MAC = sys.platform == 'darwin'
_MODS = (('ctrl', 'Ctrl'), ('alt', 'Opt' if _MAC else 'Alt'), ('shift', 'Shift'), ('oskey', 'Cmd' if _MAC else None))


def _chord(k):
    """항목의 조합을 Deck의 표기로 적는다. 적을 수 없으면 None"""
    held = [name for key, name in _MODS if getattr(k, key) == 1]
    if k.type not in _NAMES or None in held or k.key_modifier != 'NONE' or getattr(k, 'hyper', 0) == 1:
        return None
    return '+'.join((*held, _NAMES[k.type]))


def keys(mode):
    """동작 → 사용자의 키맵에 있는 단축키. 지웠거나 적을 수 없으면 None"""
    config = bpy.context.window_manager.keyconfigs.user
    found = {}
    for name, act in ACTS.items():
        act = act.get(mode) or next(iter(act.values())) if isinstance(act, dict) else act
        found[name] = next(filter(None, map(_chord, act.items(config))), None)
    return found
