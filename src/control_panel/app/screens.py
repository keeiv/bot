"""The screens behind the menu: status, host, guide, log, data and workers."""

from collections.abc import Callable
import time
from typing import Optional

import psutil  # type: ignore[import-untyped]  # no typing metadata
from rich.console import RenderableType
from rich.live import Live

from src.control_panel import actions
from src.control_panel import data_browser
from src.control_panel import menu
from src.control_panel import render
from src.control_panel import theme
from src.control_panel.state import recent_events


class Screens:
    """Each screen runs until the operator leaves it."""

    # generic full-screen page
    def _page(
        self,
        build: Callable[[], RenderableType],
        on_key: Optional[Callable[[str], bool]],
        *,
        interval: float = 0.5,
    ) -> None:
        """Draw ``build()`` until a key is pressed (``on_key`` returns True to stay)."""
        with Live(
            console=self.console, screen=True, auto_refresh=False, transient=True
        ) as live:
            last = 0.0
            while True:
                now = time.monotonic()
                if now - last >= interval:
                    last = now
                    live.update(build(), refresh=True)
                key = self.keyboard.poll(0.05)
                if key is None:
                    continue
                if on_key is not None and on_key(key):
                    last = 0.0  # redraw at once
                    continue
                return

    def _status_page(self) -> RenderableType:
        size = self.console.size
        return render.status_detail(
            self.reader.read(), self.paths, self.clock(), size.width
        )

    def _host_page(self) -> RenderableType:
        return render.host_page(
            self.host_reader.info,
            self.paths,
            self.clock(),
            self.console.size.width,
            memory_percent=psutil.virtual_memory().percent,
        )

    def _guide_page(self) -> RenderableType:
        return render.guide_page(self.paths, self.clock(), self.console.size.width)

    def _log_viewer(self) -> None:
        state = {"warnings": False}

        def build() -> RenderableType:
            size = self.console.size
            records = recent_events(
                self.paths.runtime_log,
                max(size.height - 5, 3),
                min_level="WARNING" if state["warnings"] else "DEBUG",
            )
            return render.log_page(
                records,
                state["warnings"],
                self.paths,
                self.clock(),
                size.width,
                size.height,
            )

        def on_key(key: str) -> bool:
            if key == "w":
                state["warnings"] = not state["warnings"]
                return True
            if key == "o":
                outcome = actions.open_folder(self.paths.logs)
                if not outcome.ok:
                    self.say("err", outcome.message)
                return True
            return key not in ("q", "esc", "ctrl-c")

        self._page(build, on_key)

    # data browser
    def _data_browser(self, store: Optional[data_browser.Store] = None) -> None:
        """Browse the stored documents; leave the page only to type a new value."""
        browser = data_browser.Browser(
            store or data_browser.Store(self.paths.root),
            lambda: data_browser.read_only_reason(self.reader.read()),
        )
        try:
            browser.load()
        except Exception as exc:  # shown to the user, never fatal
            self.say("err", f"無法讀取資料庫：{exc}")
            return
        editing: list[Optional[data_browser.Row]] = [None]

        def build() -> RenderableType:
            size = self.console.size
            return data_browser.page(browser, self.clock(), size.width, size.height)

        def on_key(key: str) -> bool:
            if key in ("q", "ctrl-c"):
                return False
            if key == "e":
                return not self._pick_edit(browser, editing)
            try:
                return browser.on_key(key)
            except Exception as exc:  # a broken document must not close the page
                browser.notice = ("err", f"讀取失敗：{exc}")
                return True

        while True:
            editing[0] = None
            self._page(build, on_key)
            row = editing[0]
            if row is None:
                return
            self._edit_value(browser, row)

    @staticmethod
    def _pick_edit(
        browser: data_browser.Browser, editing: list[Optional[data_browser.Row]]
    ) -> bool:
        """True when the selected row can be edited now (it is then remembered)."""
        browser.notice = None
        row = browser.edit_target()
        if row is None:
            browser.notice = ("info", "選一個單一的值再按 E；分組與清單要先展開")
            return False
        reason = browser.read_only()
        if reason:
            browser.notice = ("warn", reason)
            return False
        editing[0] = row
        return True

    def _edit_value(self, browser: data_browser.Browser, row: data_browser.Row) -> None:
        current = browser.node()[row.key]
        width = self.console.size.width
        self.console.clear()
        self.console.print(render.page_title("資料庫管理", width))
        self.console.print()
        self.console.print(data_browser.edit_card(browser, row, current, width))
        try:
            with self.keyboard.cooked():
                text = self.console.input(f"[bold {theme.ACCENT}]新的值[/] › ")
        except (KeyboardInterrupt, EOFError):
            text = ""
        if text.strip() == "":
            browser.notice = ("info", "已取消，沒有修改")
            return
        try:
            value = data_browser.parse_value(text, current)
        except ValueError as exc:
            browser.notice = ("err", f"沒有修改：{exc}")
            return
        if value == current and type(value) is type(current):
            browser.notice = ("info", "值沒有改變")
            return
        self.console.print()
        self.console.print(data_browser.change_line(row, current, value))
        self.console.print(f"[{theme.DIM}]按 Y 寫入，其他鍵取消[/]")
        if self.keyboard.poll(3600) != "y":
            browser.notice = ("info", "已取消，沒有修改")
            return
        try:
            backup = browser.apply(row, value)
        except data_browser.ReadOnly as exc:
            browser.notice = ("warn", str(exc))
        except data_browser.Conflict:
            browser.reload()
            browser.notice = (
                "err",
                "這份資料在開啟後被改動過，沒有寫入。已重新讀取，請確認後再改一次。",
            )
        except Exception as exc:  # shown to the user, never fatal
            browser.notice = ("err", f"寫入失敗，沒有修改：{exc}")
        else:
            browser.notice = ("ok", f"已儲存「{row.label}」，舊版本在 {backup}")

    def _worker_menu(self, title: str, choices: tuple[menu.Choice, ...]) -> None:
        position = [0]
        chosen: list[Optional[menu.Choice]] = [None]

        def build() -> RenderableType:
            return render.choice_page(
                title,
                choices,
                position[0],
                self.paths,
                self.clock(),
                self.console.size.width,
            )

        def on_key(key: str) -> bool:
            if key in ("up", "down"):
                step = -1 if key == "up" else 1
                position[0] = (position[0] + step) % len(choices)
                return True
            if key == "enter":
                chosen[0] = choices[position[0]]
                return False
            if key in ("esc", "ctrl-c"):
                chosen[0] = choices[-1]
                return False
            for number, choice in enumerate(choices):
                if key == choice.key:
                    position[0] = number
                    chosen[0] = choice
                    return False
            return True

        while True:
            chosen[0] = None
            self._page(build, on_key)
            choice = chosen[0]
            if choice is None or choice.action == "back":
                return
            if choice.action == "worker_packages":
                folder = self.paths.root / "data" / "worker-packages"
                outcome = actions.open_folder(folder)
                self.say("ok" if outcome.ok else "err", outcome.message)
                return
            self._run_in_terminal(choice.action)
