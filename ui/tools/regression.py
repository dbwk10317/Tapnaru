"""모의 네이티브 통로에 전체 상태와 부분 패치를 따로 보낸다.

  python -X utf8 tools/regression.py                 모두
  ONLY=steady,away python -X utf8 tools/regression.py    이름의 일부로 묶음 고르기
  PART=1/3 python -X utf8 tools/regression.py            셋으로 나눈 첫째만
"""
import asyncio
import itertools
import os
import traceback

from cases import (
    apps, computer, connection, controls, editor, gestures,
    layout, panels, press, targets, transitions,
)
from cases.common import Session
from contract_checks import contract_updates


async def contract(ctx):
    await contract_updates(ctx.fresh, ctx.audit, ctx.proofs)


async def regression(browser, base, mock, errors, audit, *, contract_only=False, proofs=None):
    ctx = Session(browser, base, mock, errors, audit, proofs)
    if contract_only:
        await contract(ctx)
        return

    wanted = [w for w in os.environ.get('ONLY', '').split(',') if w]

    part, parts = map(int, os.environ.get('PART', '1/1').split('/'))
    turn, broken, checked = itertools.count(), [], []
    # 각 묶음이 새 탭을 연다. 수십 개를 한꺼번에 열면 짧은 터치가 긴 누름이 된다.
    slots = asyncio.Semaphore(4)

    async def attempt(group):
        try:
            async with slots:
                await group(ctx)
                checked.append(group.__name__)
        except Exception:
            broken.append(group.__name__)
            print(f'실패 · {group.__name__}\n{traceback.format_exc()}')

    async def run(*groups):
        mine = [g for g in groups if next(turn) % parts == part - 1]
        await asyncio.gather(*(attempt(g) for g in mine if not wanted or any(w in g.__name__ for w in wanted)))

    await run(
        controls.drawer, panels.results, editor.edit, panels.input_focus,
        controls.rail, layout.try_layouts, layout.deck_shapes, controls.lock_dashboard,
        controls.app_audio, computer.desktop, apps.home_deck, apps.agent_limits, apps.agent_bar,
    )
    await run(
        computer.host_usage, computer.host_actions, connection.first_pairing, computer.web_form, computer.export_preview,
        apps.app_search, apps.shortcuts, connection.scanning, connection.early_scan,
        layout.theme_choices, apps.app_dock, layout.color_roles,
    )
    await run(
        connection.enrollment, computer.switches, layout.keyboard_height, gestures.explored,
        layout.long_labels,
    )
    await run(
        connection.match_feedback, panels.sheet_controls, controls.volume_input, controls.slide_positions,
        transitions.follows, transitions.host_follows,
    )
    await run(
        panels.tool_switching, gestures.touch_focus, gestures.steady_touch, gestures.lists,
        transitions.flips, transitions.doubled, transitions.appearing, transitions.shifted,
        transitions.uncovered, transitions.kept, transitions.fields, press.hands,
        gestures.pens, targets.reach, targets.gaps, press.press_rules,
        press.palms, press.resting, press.lingering, gestures.scrolls,
        panels.outside_focus, panels.called_sheets, panels.away, connection.approval_focus,
        connection.expiry,
    )
    await run(
        apps.catalog, layout.header_modes, layout.direction, layout.port_marks,
        panels.sheet_motion, panels.first_frame, apps.live_tiles,
    )
    await run(
        editor.sequences, editor.import_preview, editor.edit_columns, editor.live_choices,
        layout.message_space, computer.firewall, controls.work_rows,
    )
    await run(contract)
    # 하나가 어긋나도 나머지를 마저 본 뒤에 함께 알린다.
    assert not broken, '어긋난 묶음: ' + ', '.join(broken)
    assert checked, '조건에 맞는 회귀 시험이 없습니다.'
    print(f'회귀 {len(checked)}묶음 통과')


if __name__ == '__main__':
    from verify import main
    asyncio.run(main('regression'))
