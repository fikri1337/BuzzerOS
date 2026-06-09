from collections.abc import Callable


LogFn = Callable[[str], None]


class LogCollector:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def __call__(self, message: str) -> None:
        self.lines.append(message)

    def extend(self, messages: list[str]) -> None:
        self.lines.extend(messages)
