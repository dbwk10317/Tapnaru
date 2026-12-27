"""시험의 손. 불러오기만 하면 Playwright의 tap과 click이 사람처럼 본 다음에 누른다.

막 바뀐 화면은 사람이 알아볼 수 없는 동안(0.28초) 누름을 받지 않는다(src/fresh.ts). 시험이 소식을 보내자마자 누르면 그 규칙에 걸린다.
"""
from playwright.async_api import Locator, Page


async def looked(page):
    """told는 시험이 소식을 보낸 때다. 언제 바뀌었는지 모르는 화면(체험판)에서는 늘 그만큼 기다린다."""
    await page.evaluate("new Promise(done=>setTimeout(done,Math.max(0,300-(performance.now()-(window.told??performance.now())))))")


async def click_seen(self, click=Locator.click, **options):
    await looked(self.page)
    await click(self, **options)


async def tap_at_rest(self, tap=Locator.tap, **options):
    """흐르는 목록 안의 것은 목록이 멎은 뒤에 누른다. Playwright는 끌어온 그 순간에 누르고, 화면은 그것을 흐르는 목록을 멈추려고 댄 손으로 본다."""
    await looked(self.page)
    if not options.get('force'):
        await tap(self, trial=True)      # 누르지 않고 끌어오기만 한다. 가려져 있으면 자리도 바꿔 본다
        if await self.evaluate("e=>{for(let p=e.parentElement;p;p=p.parentElement)if((p.scrollHeight>p.clientHeight+1||p.scrollWidth>p.clientWidth+1)&&/auto|scroll/.test(getComputedStyle(p).overflow))return true;return false}"):
            await self.page.wait_for_timeout(130)
    await tap(self, **options)


async def resized(self, size, resize=Page.set_viewport_size):
    """창의 크기도 화면을 바꾼다. 페이지는 그 소식을 다음 그림과 함께 받는다."""
    await resize(self, size)
    await self.evaluate("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>{window.told=performance.now();done()})))")


Locator.tap, Locator.click, Page.set_viewport_size = tap_at_rest, click_seen, resized
