"""Visible Flow UI adapter; costs are read from the page before dispatch."""
import asyncio
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

from automation.browser import BrowserTaskError


class FlowEpisode:
    def __init__(self, session, check, progress=lambda text: None):
        self.session, self.check, self.progress = session, check, progress
        self.settings = ''
        self.resolution = ''

    def guard(self):
        self.check()
        url = urlsplit(self.session.page.url)
        if url.scheme != 'https' or url.netloc != 'flow.google.com':
            raise BrowserTaskError('Flow needs sign-in or moved away from its approved site.')

    async def unique(self, locator, label):
        if await locator.count() != 1 or not await locator.is_visible():
            raise BrowserTaskError(f'Flow did not expose one visible {label}. No control was guessed.')
        self.guard()
        return locator

    async def open(self, url='https://flow.google.com/'):
        self.check()
        await self.session.start()
        await self.session.page.goto(url, wait_until='domcontentloaded', timeout=30000)
        self.guard()

    async def project(self):
        page = self.session.page
        if not urlsplit(page.url).path.startswith('/project/'):
            button = page.get_by_role('button', name='New project', exact=True)
            await (await self.unique(button, 'New project button')).click()
            await page.get_by_role('textbox', name='What do you want to create?', exact=True).wait_for(timeout=30000)
        self.guard()
        return page.url

    async def balance(self):
        self.guard()
        page = self.session.page
        button = page.get_by_role('button', name='Account details', exact=True)
        await (await self.unique(button, 'account details button')).click()
        try:
            link = page.get_by_role('link', name=re.compile(r'^\d[\d,]* Google Flow credits$'))
            await link.wait_for(timeout=8000)
            label = await (await self.unique(link, 'credit balance')).inner_text()
            return int(re.search(r'[\d,]+', label).group().replace(',', ''))
        finally:
            close = page.get_by_role('button', name='Close account panel', exact=True)
            if await close.count() == 1:
                await close.click()

    async def configure(self, seconds, aspect, resolution):
        self.guard()
        if type(seconds) not in (int, float) or seconds != int(seconds):
            raise BrowserTaskError('Automatic Flow clips currently require whole-second scene lengths.')
        page = self.session.page
        toggle = page.get_by_role('button', name='Settings trigger', exact=True)
        await (await self.unique(toggle, 'video settings button')).click()
        async def radio(name):
            control = page.get_by_role('radio', name=name, exact=True)
            await (await self.unique(control, name + ' option')).click()
            if await control.get_attribute('aria-checked') != 'true':
                raise BrowserTaskError('Flow did not confirm the requested ' + name + ' setting.')
        try:
            await radio('Video')
            await radio(aspect)
            await radio('x1')
            resolution_option = page.get_by_role('radio', name=re.compile('^' + re.escape(resolution) + r'(?:\s|$)'))
            await (await self.unique(resolution_option, 'resolution option')).click()
            if await resolution_option.get_attribute('aria-checked') != 'true':
                raise BrowserTaskError('Flow resolution was not confirmed.')
            slider = page.get_by_role('slider', name='Length', exact=True)
            await (await self.unique(slider, 'clip length slider')).press('Home')
            for _ in range(20):
                self.guard()
                length = page.get_by_text(re.compile(r'^Length\s+\d+\s+Sec$'))
                label = await (await self.unique(length, 'clip length label')).inner_text()
                current = int(re.search(r'\d+', label).group())
                if current == seconds:
                    break
                if current > seconds:
                    raise BrowserTaskError('This Flow model cannot generate the requested clip length.')
                await slider.press('ArrowRight')
            else:
                raise BrowserTaskError('Flow did not reach the requested scene length.')
            cost_link = page.get_by_role('link', name=re.compile(r'^\d[\d,]* credits$'))
            cost_text = await (await self.unique(cost_link, 'generation cost')).inner_text()
            return int(re.search(r'[\d,]+', cost_text).group().replace(',', ''))
        finally:
            self.guard()
            await toggle.click()
            self.settings = await toggle.inner_text()
            self.resolution = resolution

    async def fill(self, prompt):
        self.guard()
        page = self.session.page
        agent = page.get_by_role('checkbox', name='Flow Agent', exact=True)
        if await agent.count() == 1:
            enabled = await agent.is_checked()
        else:
            agent = await self.unique(page.get_by_role('button', name='Flow Agent', exact=True), 'Flow Agent toggle')
            pressed = await agent.get_attribute('aria-pressed')
            if pressed not in ('true', 'false'):
                raise BrowserTaskError('Flow Agent state could not be verified.')
            enabled = pressed == 'true'
        if enabled:
            raise BrowserTaskError('Turn Flow Agent off so one request cannot trigger extra generations.')
        box = page.get_by_role('textbox', name='What do you want to create?', exact=True)
        await (await self.unique(box, 'prompt box')).fill(prompt)
        actual = await box.evaluate('e => e.value === undefined ? e.innerText : e.value')
        if actual.strip() != prompt.strip():
            raise BrowserTaskError('Flow did not hold the exact scene prompt.')

    async def attach(self, paths):
        """Upload only mission-reviewed references, never unrelated local files."""
        page = self.session.page
        for path in paths:
            self.guard()
            path = Path(path).resolve(strict=True)
            await (await self.unique(page.get_by_role('button', name='Add ingredients to the prompt box', exact=True), 'ingredient menu')).click()
            assets = page.get_by_role('list', name='Asset list', exact=True)
            item = assets.get_by_text(path.name, exact=True)
            if await item.count() == 0:
                upload = await self.unique(page.get_by_role('button', name='Upload media', exact=True), 'upload button')
                async with page.expect_file_chooser(timeout=8000) as waiting:
                    await upload.click()
                chooser = await waiting.value
                self.guard()
                await chooser.set_files(str(path))
                await item.wait_for(timeout=60000)
            await (await self.unique(item, 'uploaded reference')).click()
            preview = await self.unique(page.get_by_role('img', name='Preview of ' + path.name, exact=True), 'reference preview')
            preview_source = await preview.get_attribute('src')
            if not preview_source:
                raise BrowserTaskError('The selected reference preview has no image source.')
            expected_image = preview_source.split('=s', 1)[0]
            add = await self.unique(page.get_by_role('button', name='Add to prompt', exact=True), 'Add to prompt button')
            self.guard()
            await add.click()
            # A selected library item is not proof of an attached ingredient.
            # Compare the selected preview with the attached prompt image.
            images = page.get_by_role('button', name='Ingredient', exact=True).get_by_role('img', name='Ingredient image', exact=True)
            matches = 0
            for index in range(await images.count()):
                source = await images.nth(index).get_attribute('src')
                matches += bool(source and source.split('=s', 1)[0] == expected_image)
            if matches != 1:
                raise BrowserTaskError('The reference attachment could not be verified. No generation was sent.')

    async def videos(self):
        self.guard()
        page = self.session.page
        groups = page.get_by_role('group').filter(has=page.locator('video, img[alt="Generated video thumbnail"]'))
        names = []
        for index in range(await groups.count()):
            group = groups.nth(index)
            name = await group.get_attribute('aria-label')
            if name and await group.is_visible():
                names.append(name)
        if len(set(names)) != len(names):
            raise BrowserTaskError('Flow video names are ambiguous. Review the project before continuing.')
        return names

    async def generate(self, before):
        self.guard()
        toggle = self.session.page.get_by_role('button', name='Settings trigger', exact=True)
        if not self.settings or await toggle.inner_text() != self.settings:
            raise BrowserTaskError('Flow settings changed before generation. Review the quote again.')
        button = self.session.page.get_by_role('button', name='Start generation', exact=True)
        await (await self.unique(button, 'generation button')).click(timeout=8000)
        deadline = time.monotonic() + 900
        while time.monotonic() < deadline:
            self.guard()
            fresh = set(await self.videos()) - set(before)
            if len(fresh) > 1:
                raise BrowserTaskError('More than one new video appeared. Review Flow before continuing.')
            if fresh:
                return fresh.pop()
            await asyncio.sleep(.5)
        raise BrowserTaskError('Generation outcome is uncertain; no second generation was sent.')

    async def download(self, source, destination):
        self.guard()
        page = self.session.page
        group = await self.unique(page.get_by_role('group', name=source, exact=True), 'generated video tile')
        more = await self.unique(group.get_by_role('button', name='More options', exact=True), 'video options')
        await more.click(timeout=8000)
        download_menu = await self.unique(page.get_by_role('menuitem', name='Download', exact=True), 'Download menu')
        await download_menu.hover(timeout=8000)
        button = await self.unique(page.get_by_role('menuitem', name=re.compile('^' + re.escape(self.resolution) + r'\s+Original size$')), 'original-size download')
        self.guard()
        destination = Path(destination)
        if destination.exists() or destination.is_symlink():
            raise BrowserTaskError('The download destination already exists.')
        async with page.expect_download(timeout=60000) as waiting:
            await button.click(timeout=8000)
        download = await waiting.value
        self.guard()
        await download.save_as(str(destination))
        self.guard()
        return destination
