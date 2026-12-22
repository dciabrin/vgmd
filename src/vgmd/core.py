import importlib
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from gzip import GzipFile
from io import BufferedIOBase, BufferedReader, IOBase, RawIOBase
from struct import unpack
from typing import ClassVar, Self

from .vgm import DataType


@dataclass
class Command:
    cmd: int


@dataclass
class DataBlock(Command):
    pass


# ---- Python API ----


class VGMStream:
    """Minimal packet-based VGM stream reader"""

    def __init__(self, stream: IOBase):
        self.stream: IOBase = stream
        self.pos: int = 0

    def seek(self, newpos: int, cur=False):
        # use read instead of seek because some streams
        # might not support it
        if cur:
            self.stream.read(newpos)
            self.pos += newpos
        else:
            tmppos = newpos - self.pos
            assert tmppos >= 0
            self.stream.read(tmppos)
            self.pos = newpos

    def ubytes(self, len) -> bytes:
        self.pos += len
        return self.stream.read(len)

    def b4(self) -> bytes:
        self.pos += 4
        return self.stream.read(4)

    def u1(self) -> int:
        self.pos += 1
        return unpack("B", self.stream.read(1))[0]

    def u2(self) -> int:
        self.pos += 2
        return unpack("<H", self.stream.read(2))[0]

    def u4(self) -> int:
        self.pos += 4
        return unpack("<I", self.stream.read(4))[0]

    def bcd4(self) -> int:
        value = unpack("<I", self.stream.read(4))[0]
        reverse = 0
        res = 0
        for _ in range(8):
            reverse <<= 4
            reverse += value & 0xF
            value >>= 4
        for _ in range(8):
            res *= 10
            res += reverse & 0xF
            reverse >>= 4
        self.pos += 4
        return res


@dataclass
class VGMHeader:
    version: float
    data: int
    chip: str


def parse_vgm_header(s: VGMStream) -> VGMHeader:
    chips: list[str] = []
    clocks: list[int] = []

    def read_clocks(*names):
        for c in names:
            chips.append(c)
            clocks.append(s.u4())

    assert s.b4() == b"Vgm "
    _eof_offset = s.u4()
    version = s.bcd4()
    assert version >= 1.50
    read_clocks("SN76489", "YM2413")
    _gd3_offset = s.u4()
    _total_samples = s.u4()
    _loop_offset = s.u4()
    _loop_samples = s.u4()
    if version >= 101:
        _rate = s.u4()
    if version >= 110:
        _sn_feedback = s.u2()
        _sn_shift_width = s.u1()
    _sn_flags = s.u1()
    read_clocks("YM2612", "YM2151")
    if version >= 150:
        data_offset = s.u4() + 0x34  # absolute pos in stream
    if version >= 151:
        read_clocks("SegaPCM")
        _spcm_interface = s.u4()
        read_clocks(
            "RF5C68",
            "YM2203",
            "YM2608",
            "YM2610",
            "YM3812",
            "YM3526",
            "Y8950",
            "YMF262",
            "YMF278B",
            "YMF271",
            "YMZ280B",
            "RF5C164",
            "PWM",
            "AY8910",
        )
        _ay_type = s.u1()
        _ay_flags1 = s.u1()
        _ay_flags2 = s.u1()
        _ay_flags3 = s.u1()
    if version >= 160:
        _vol_modifier = s.u1()
        assert s.u1() == 0  # reserved bit, must be 0
        _loop_base = s.u1()
    elif version >= 151:
        # skip unused up to next 1.51 field
        s.ubytes(3)
    if version >= 151:
        _loop_modifier = s.u1()
    if version >= 161:
        read_clocks("GB_DMG", "NES_APU", "MultiPCM", "uPD7759", "MSM6258")
        _Msm6258_flags = s.u1()
        _k054539_flags = s.u1()
        _c140_type = s.u1()
        assert s.u1() == 0  # reserved bit, must be 0
        read_clocks(
            "MSM6295",
            "K051649",
            "K054539",
            "HuC6280",
            "C140",
            "K053260",
            "Pokey",
            "QSound",
        )
    if version >= 171:
        read_clocks("SCSP")
    elif version >= 170:
        # skip unused up to next 1.70 field
        s.ubytes(3)
    if version >= 170:
        _extra_hdr = s.u4() + 0xBC  # absolute pos in stream
    if version >= 171:
        read_clocks("WonderSwan", "VSU", "SAA1099", "ES5503", "ES5506")
        _es5503_nb_output = s.u1()
        _es5506_nb_output = s.u1()
        _c352_clock_divider = s.u1()
        s.u1()  # unused
        read_clocks("X1-010", "C352", "GA20")
    if version >= 172:
        read_clocks("Mikey")

    # now that all custom flags are parsed, autodetect the chip
    # in use in this VGM
    used: list[tuple[str, int]] = [(x, y) for x, y in zip(chips, clocks) if y != 0]
    assert len(used) == 1
    chip, _ = used[0]
    header = VGMHeader(version, data_offset, chip)
    return header


VGM_END_OF_SOUND = 0x66


@dataclass
class ROMBlock:
    id: int
    type: DataType
    extension: str
    beg: int
    end: int
    data: bytes = field(repr=False)

    def slice(self, start: int, stop: int) -> bytes:
        if not (self.beg <= start and stop <= self.end):
            raise IndexError(
                f"Block [{self.beg:06x}..{self.end:06x}] does not contain requested slice [{start:06x}..{stop:06x}]"
            )
        return self.data[start - self.beg : stop - self.beg + 1]


@dataclass
class Sample:
    block_id: int
    start: int
    stop: int

    def __lt__(self, other):
        if not isinstance(other, Sample):
            return NotImplemented
        return self.start < other.start


class ChipState:
    """Base class for keeping track of chip settings that are
    configured over multiple VGM commands.
    Each chip must extends it.
    """

    def __init__(self):
        self._block_id = 0
        self.blocks: dict[int, ROMBlock] = {}
        self.samples: dict[DataType, dict[tuple[int, int], Sample]] = {}

    def _gen_id(self) -> int:
        self._block_id += 1
        return self._block_id

    def define_rom_block(self, type: DataType, ext: str, beg: int, end: int, data: bytes):
        bid = self._gen_id()
        block = ROMBlock(bid, type, ext, beg, end, data)
        self.blocks[bid] = block

    def recall_sample(self, type, start: int, stop: int):
        type_samples: dict[tuple[int, int], Sample] = self.samples[type]
        # nothing to do if the sample was already accounted for
        if (start, stop) in type_samples:
            return
        bid: int = next((b.id for _, b in self.blocks.items() if b.beg <= start <= b.end), -1)
        assert bid != -1
        s = Sample(bid, start, stop)
        type_samples[(start, stop)] = s
        self.samples[type] = type_samples


type DataBlockHandler = Callable[[VGMStream, int, ChipState], None]

data_block_handlers: dict[int, DataBlockHandler] = {}


def cmd_data_block(s: VGMStream, state: ChipState):
    assert s.u1() == 0x66  # compatibility byte for old VGM parsers
    datatype = s.u1()
    datalen = s.u4()
    old_pos = s.pos
    handler = data_block_handlers.get(datatype, False)
    if handler:
        handler(s, datalen, state)
        assert s.pos - old_pos == datalen
    else:
        s.seek(datalen, cur=True)
    return DataBlock(0x67)


type CommandHandler = Callable[[VGMStream, ChipState], Command]

cmd_handlers: dict[int, CommandHandler] = {
    0x67: cmd_data_block,
}


class Formatter(ABC):
    colors: ClassVar[dict[str, str]] = {
        "warning": "9",
        "comment": "243",
    }

    def __init__(self, color: bool = True):
        self.use_color: bool = color

    def bool(self, val: int | bool) -> str:
        return "✔" if val else "…"

    def xval(self, value: int, bit_start: int, bit_end: int) -> tuple[int, str]:
        assert bit_end >= bit_start
        bit_len = bit_end + 1 - bit_start
        bit_mask = (1 << bit_len) - 1
        out = (value >> bit_start) & bit_mask
        fmt_out = f"{0:>0{bit_len}b}".format(out)
        return out, f"{out} ({fmt_out})"

    def ival(self, value: int, bit_start: int, bit_end: int) -> int:
        v, _ = self.xval(value, bit_start, bit_end)
        return v

    def val(self, value: int, bit_start: int, bit_end: int) -> str:
        _, fmt = self.xval(value, bit_start, bit_end)
        return fmt

    @abstractmethod
    def col(self, coltype, x) -> str:
        pass

    def warning(self, x) -> str:
        return self.col("warning", x)


class ANSITermFormatter(Formatter):
    def col(self, coltype, x) -> str:
        col_t = Formatter.colors[coltype]
        return f"\x1b[38;5;{col_t}m{x}\x1b[39m" if self.use_color else x


def fmt_eos(_cmd: Command, fmt: Formatter, _state: ChipState):
    return fmt.col("comment", "---- END OF VGM STREAM ----")


type CommandFormatter = Callable[[Command, Formatter, ChipState], str]

cmd_formatters: dict[int, CommandFormatter] = {
    0x66: fmt_eos,
}


chip_state: dict[str, type[ChipState]] = {}


_init_done = False


def init():
    global _init_done
    global cmd_handlers, cmd_formatters, data_block_handlers, chip_state
    if _init_done:
        return

    for chip in ["basecmd", "ym2610"]:
        mod = importlib.import_module(f"vgmd.{chip}")
        if hasattr(mod, "data_block_handlers"):
            data_block_handlers |= mod.data_block_handlers
        if hasattr(mod, "data_block_handlers"):
            data_block_handlers |= mod.data_block_handlers
        if hasattr(mod, "cmd_handlers"):
            cmd_handlers |= mod.cmd_handlers
        if hasattr(mod, "cmd_formatters"):
            cmd_formatters |= mod.cmd_formatters
        if hasattr(mod, "chip_state"):
            chip_state |= mod.chip_state
        if hasattr(mod, "formatter_colors"):
            Formatter.colors |= mod.formatter_colors
    _init_done = True


init()


class VGMD:
    def __init__(self, s: VGMStream, state: ChipState, fmt: Formatter):
        self.s = s
        self.state = state
        self.fmt = fmt
        self._cmd = 0

    @classmethod
    def new(
        cls,
        input: str | RawIOBase | BufferedIOBase,
        formatter: Formatter | None = None,
        chip: str = "",
    ) -> Self:
        if formatter is None:
            formatter = ANSITermFormatter()

        # raw binary stream used to read VGM data (either full VGM file,
        # or VGM command stream)
        if isinstance(input, str):
            stream = open(input, "rb")  # noqa
        else:
            stream = input
            if not isinstance(stream, BufferedReader):
                stream = BufferedReader(stream)

        # if we see a gzip, assume it's a vgz and uncompress it
        header: bytes = stream.peek(4)[:2]
        if header == b"\x1f\x8b":
            gz = GzipFile(fileobj=stream, mode="rb")
            stream = BufferedReader(gz)
        vs = VGMStream(stream)

        if chip != "":
            # stream mode: assume the stream begins with raw VGM
            # commands from the specified chip
            state = chip_state[chip]()
        else:
            # normal mode: parse VGM file, auto detect chip used
            # and start of VGM commands
            metadata = parse_vgm_header(vs)
            state = chip_state[metadata.chip]()
            vs.seek(metadata.data)

        return cls(vs, state, formatter)

    def _raw_commands(self):
        while self._cmd != VGM_END_OF_SOUND:
            self._cmd = self.s.u1()
            if self._cmd == VGM_END_OF_SOUND:
                yield Command(VGM_END_OF_SOUND)
            else:
                handler = cmd_handlers[self._cmd]
                yield handler(self.s, self.state)

    def commands(self):
        for cmd in self._raw_commands():
            formatter = cmd_formatters.get(cmd.cmd, False)
            if formatter:
                cmd.__desc__ = formatter(cmd, self.fmt, self.state)
            yield cmd
