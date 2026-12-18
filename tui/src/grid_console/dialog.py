from typing import ClassVar

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Static


class Dialog(ModalScreen[bool]):
    BINDINGS: ClassVar = [("escape", "cancel", "Close"), ("q", "cancel", "Close")]

    def __init__(self, title: str, message: str, confirm: str | None = None):
        super().__init__()
        self.heading = title
        self.message = message
        self.confirm = confirm

    def compose(self) -> ComposeResult:
        with Vertical(id="panel"):
            yield Static(self.heading, id="title", markup=False)
            with VerticalScroll():
                yield Static(self.message, markup=False)
            with Horizontal(classes="bar"):
                yield Button("Cancel" if self.confirm else "Close", id="close", compact=True)
                if self.confirm:
                    yield Button(self.confirm, variant="warning", id="confirm", compact=True)

    def on_mount(self) -> None:
        self.query_one("#close").focus()

    def action_cancel(self) -> None:
        self.dismiss(False)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "confirm")
