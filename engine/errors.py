from __future__ import annotations


class EngineError(Exception):
    """Structured, agent-readable failure. Never leak a traceback to the host."""

    def __init__(
        self,
        code: str,
        message: str,
        slide: int | None = None,
        slot: str | None = None,
        hint: str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.slide = slide
        self.slot = slot
        self.hint = hint

    def to_dict(self) -> dict:
        data: dict = {"ok": False, "code": self.code, "message": self.message}
        if self.slide is not None:
            data["slide"] = self.slide
        if self.slot is not None:
            data["slot"] = self.slot
        if self.hint:
            data["hint"] = self.hint
        return data