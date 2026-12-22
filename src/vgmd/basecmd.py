from dataclasses import dataclass

from .core import (
    ChipState,
    Command,
    CommandFormatter,
    CommandHandler,
    Formatter,
    VGMStream,
)


@dataclass
class WaitN(Command):
    samples: int


@dataclass
class Wait0(WaitN):
    samples: int = 0


@dataclass
class Wait1(WaitN):
    samples: int = 1


@dataclass
class Wait2(WaitN):
    samples: int = 2


@dataclass
class Wait3(WaitN):
    samples: int = 3


@dataclass
class Wait4(WaitN):
    samples: int = 4


@dataclass
class Wait5(WaitN):
    samples: int = 5


@dataclass
class Wait6(WaitN):
    samples: int = 6


@dataclass
class Wait7(WaitN):
    samples: int = 7


@dataclass
class Wait8(WaitN):
    samples: int = 8


@dataclass
class Wait9(WaitN):
    samples: int = 9


@dataclass
class Wait10(WaitN):
    samples: int = 10


@dataclass
class Wait11(WaitN):
    samples: int = 11


@dataclass
class Wait12(WaitN):
    samples: int = 12


@dataclass
class Wait13(WaitN):
    samples: int = 13


@dataclass
class Wait14(WaitN):
    samples: int = 14


@dataclass
class Wait15(WaitN):
    samples: int = 15


@dataclass
class Wait16(WaitN):
    samples: int = 16


def cmd_wait_n(s: VGMStream, _state: ChipState) -> Command:
    n = s.u2()
    return WaitN(0x61, n)


def cmd_wait_vbl_60(_s: VGMStream, _state: ChipState) -> Command:
    return WaitN(0x62, 735)


def cmd_wait_vbl_50(_s: VGMStream, _state: ChipState) -> Command:
    return WaitN(0x63, 882)


def cmd_wait_1(_s: VGMStream, _state: ChipState) -> Command:
    return Wait1(0x70)


def cmd_wait_2(_s: VGMStream, _state: ChipState) -> Command:
    return Wait2(0x71)


def cmd_wait_3(_s: VGMStream, _state: ChipState) -> Command:
    return Wait3(0x72)


def cmd_wait_4(_s: VGMStream, _state: ChipState) -> Command:
    return Wait4(0x73)


def cmd_wait_5(_s: VGMStream, _state: ChipState) -> Command:
    return Wait5(0x74)


def cmd_wait_6(_s: VGMStream, _state: ChipState) -> Command:
    return Wait6(0x75)


def cmd_wait_7(_s: VGMStream, _state: ChipState) -> Command:
    return Wait7(0x76)


def cmd_wait_8(_s: VGMStream, _state: ChipState) -> Command:
    return Wait8(0x77)


def cmd_wait_9(_s: VGMStream, _state: ChipState) -> Command:
    return Wait9(0x78)


def cmd_wait_10(_s: VGMStream, _state: ChipState) -> Command:
    return Wait10(0x79)


def cmd_wait_11(_s: VGMStream, _state: ChipState) -> Command:
    return Wait11(0x7A)


def cmd_wait_12(_s: VGMStream, _state: ChipState) -> Command:
    return Wait12(0x7B)


def cmd_wait_13(_s: VGMStream, _state: ChipState) -> Command:
    return Wait13(0x7C)


def cmd_wait_14(_s: VGMStream, _state: ChipState) -> Command:
    return Wait14(0x7D)


def cmd_wait_15(_s: VGMStream, _state: ChipState) -> Command:
    return Wait15(0x7E)


def cmd_wait_16(_s: VGMStream, _state: ChipState) -> Command:
    return Wait16(0x7F)


cmd_handlers: dict[int, CommandHandler] = {
    0x61: cmd_wait_n,
    0x62: cmd_wait_vbl_60,
    0x63: cmd_wait_vbl_50,
    0x70: cmd_wait_1,
    0x71: cmd_wait_2,
    0x72: cmd_wait_3,
    0x73: cmd_wait_4,
    0x74: cmd_wait_5,
    0x75: cmd_wait_6,
    0x76: cmd_wait_7,
    0x77: cmd_wait_8,
    0x78: cmd_wait_9,
    0x79: cmd_wait_10,
    0x7A: cmd_wait_11,
    0x7B: cmd_wait_12,
    0x7C: cmd_wait_13,
    0x7D: cmd_wait_14,
    0x7E: cmd_wait_15,
    0x7F: cmd_wait_16,
}


def fmt_wait(cmd: Command, _fmt: Formatter, _state: ChipState):
    assert isinstance(cmd, WaitN)
    ms: float = (cmd.samples / 44100) * 1000
    return f"Wait {cmd.samples} samples ({ms:.3f} ms)"


cmd_formatters: dict[int, CommandFormatter] = {
    0x61: fmt_wait,
    0x62: fmt_wait,
    0x63: fmt_wait,
    0x70: fmt_wait,
    0x71: fmt_wait,
    0x72: fmt_wait,
    0x73: fmt_wait,
    0x74: fmt_wait,
    0x75: fmt_wait,
    0x76: fmt_wait,
    0x77: fmt_wait,
    0x78: fmt_wait,
    0x79: fmt_wait,
    0x7A: fmt_wait,
    0x7B: fmt_wait,
    0x7C: fmt_wait,
    0x7D: fmt_wait,
    0x7E: fmt_wait,
    0x7F: fmt_wait,
}
