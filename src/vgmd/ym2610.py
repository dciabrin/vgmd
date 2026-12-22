import math
from dataclasses import dataclass

from .core import (
    ChipState,
    Command,
    CommandFormatter,
    CommandHandler,
    DataBlockHandler,
    Formatter,
    VGMStream,
)
from .vgm import DataType


def freq_to_note(freq: float) -> str:
    # semitone from A-4 (440hz)
    a4_semi = 12 * math.log2(freq / 440)
    c4_semi = int(a4_semi) + 9
    c0_semi = c4_semi + (12 * 4)
    o, s = c0_semi // 12, c0_semi % 12
    semitones = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    note = f"{semitones[s]}-{o}".replace("#-", "#")
    return note


@dataclass
class FMNote:
    block: int = 0
    fnum2: int = 0
    fnum1: int = 0

    def fnum(self) -> int:
        return (self.fnum2 << 8) + self.fnum1


@dataclass
class BigVal:
    msb: int = 0
    lsb: int = 0

    def value(self) -> int:
        return (self.msb << 8) + self.lsb


class YM2610State(ChipState):
    def __init__(self):
        super().__init__()
        # Allowed rom blocks for YM2610
        self.samples.update({DataType.YM2610_ADPCM_ROM: {}, DataType.YM2610_DELTA_T_ROM: {}})
        # Keep track of intermediate state for YM2610 settings
        # that require multiple byte writes
        # FM: F-num
        self.fm: dict[int, FMNote] = {i: FMNote() for i in range(1, 5)}
        # SSG: note and env
        self.ssg: dict[int, BigVal] = {i: BigVal() for i in range(1, 4)}
        self.ssgenv: BigVal = BigVal()
        # ADPCM-A: stop/start offsets
        self.astart: dict[int, BigVal] = {i: BigVal() for i in range(1, 7)}
        self.astop: dict[int, BigVal] = {i: BigVal() for i in range(1, 7)}
        # ADPCM-B: stop/start offsets, Delta_N
        self.bstart: BigVal = BigVal()
        self.bstop: BigVal = BigVal()
        self.bdelta: BigVal = BigVal()
        # Timer: A value (B is 8bit only, no tracking required)
        self.timera: BigVal = BigVal()


def ym2610_rom_data(
    s: VGMStream, btype: DataType, bext: str, vgm_block_size: int, state: YM2610State
):
    _rom_size = s.u4()
    block_start = s.u4()
    block_size = vgm_block_size - 4 - 4
    data = s.ubytes(block_size)
    state.define_rom_block(btype, bext, block_start, block_start + block_size - 1, data)


def ym2610_adpcm_rom_data(s: VGMStream, vgm_block_size: int, state: ChipState):
    assert isinstance(state, YM2610State)
    ym2610_rom_data(s, DataType.YM2610_ADPCM_ROM, "adpcma", vgm_block_size, state)


def ym2610_delta_t_rom_data(s: VGMStream, vgm_block_size: int, state: ChipState):
    assert isinstance(state, YM2610State)
    ym2610_rom_data(s, DataType.YM2610_DELTA_T_ROM, "adpcmb", vgm_block_size, state)


data_block_handlers: dict[int, DataBlockHandler] = {
    0x82: ym2610_adpcm_rom_data,
    0x83: ym2610_delta_t_rom_data,
}


@dataclass
class WritePort(Command):
    port: int
    register: int
    value: int


def cmd_ym2610_port(s: VGMStream, _state: YM2610State, vgm_cmd: int, port: int):
    register = s.u1()
    value = s.u1()
    return WritePort(vgm_cmd, port, register, value)


def cmd_ym2610_port_0(s: VGMStream, state: ChipState) -> Command:
    assert isinstance(state, YM2610State)
    return cmd_ym2610_port(s, state, 0x58, 0)


def cmd_ym2610_port_1(s: VGMStream, state: ChipState) -> Command:
    assert isinstance(state, YM2610State)
    return cmd_ym2610_port(s, state, 0x59, 1)


cmd_handlers: dict[int, CommandHandler] = {
    0x58: cmd_ym2610_port_0,
    0x59: cmd_ym2610_port_1,
}


def fallback_formatter(cmd: WritePort, fmt: Formatter, _state: YM2610State, **_kwargs):
    s = f"!!NO INFO!! [port {cmd.port}] (0x{cmd.register:02x}) = 0x{cmd.value:02x}"
    return fmt.warning(s)


## TIMER registers


def TIMER_FLAGS(cmd: WritePort, fmt: Formatter, _state: YM2610State, **_kwargs):
    v = cmd.value
    csm = fmt.bool(v >> 7 & 0b1)
    twoch = fmt.bool(v >> 6 & 0b1)
    resetb = fmt.bool(v >> 5 & 0b1)
    reseta = fmt.bool(v >> 4 & 0b1)
    irqb = fmt.bool(v >> 3 & 0b1)
    irqa = fmt.bool(v >> 2 & 0b1)
    loadb = fmt.bool(v >> 1 & 0b1)
    loada = fmt.bool(v >> 1 & 0b1)
    s = f"TIMER: CSM:{csm} - 2CH:{twoch} - Reset B:{resetb} A:{reseta} - Enable IRQ B:{irqb} A:{irqa} - Load B:{loadb} A:{loada} ({v:08b})"
    return fmt.col("timer", s)


## DEBUG


def TEST_ADPCM_A(cmd: WritePort, fmt: Formatter, _state: YM2610State, **_kwargs):
    s = f"TEST ADPCM_A: {cmd.value:08b}"
    return fmt.col("comment", s)


def TEST_LSI(cmd: WritePort, fmt: Formatter, _state: YM2610State, **_kwargs):
    s = f"TEST LSI: {cmd.value:08b}"
    return fmt.col("comment", s)


## TIMER


def TIMER_A_COUNTER_MSB(cmd: WritePort, fmt: Formatter, state: YM2610State, **_kwargs):
    imsb, msb = fmt.xval(cmd.value, 0, 7)
    state.timera.msb = imsb
    s = f"TIMER A: counter MSB: {msb}"
    return fmt.col("timer", s)


def TIMER_A_COUNTER_LSB(cmd: WritePort, fmt: Formatter, state: YM2610State, **_kwargs):
    ilsb, lsb = fmt.xval(cmd.value, 0, 1)
    state.timera.lsb = ilsb
    full = (state.timera.msb << 2) + ilsb
    s = f"TIMER A: counter LSB: {lsb} (full: {full})"
    return fmt.col("timer", s)


def TIMER_B_COUNTER(cmd: WritePort, fmt: Formatter, _state: YM2610State, **_kwargs):
    counter = fmt.val(cmd.value, 0, 7)
    s = f"TIMER B: counter: {counter}"
    return fmt.col("timer", s)


## SSG


def SSG_NOISE_TONE(cmd: WritePort, fmt: Formatter, _state: YM2610State, **_kwargs):
    noise = fmt.ival(cmd.value, 0, 4)
    s = f"SSG noise tone: 0x{noise:02x} ({noise:05b})"
    return fmt.col("ssg", s)


def SSG_ENABLE(cmd: WritePort, fmt: Formatter, _state: YM2610State, **_kwargs):
    v = cmd.value
    na = fmt.bool((v >> 5 & 0b1) == 0)
    nb = fmt.bool((v >> 4 & 0b1) == 0)
    nc = fmt.bool((v >> 3 & 0b1) == 0)
    ta = fmt.bool((v >> 3 & 0b1) == 0)
    tb = fmt.bool((v >> 3 & 0b1) == 0)
    tc = fmt.bool((v >> 3 & 0b1) == 0)
    s = f"SSG enable: noise: [A:{na} B:{nb} C:{nc}] - tone: [A:{ta} B:{tb} C:{tc}] ({v:06b})"
    return fmt.col("ssg", s)


def SSG_ENV_FINE_TUNE(cmd: WritePort, fmt: Formatter, state: YM2610State, **_kwargs):
    fine = cmd.value
    state.ssgenv.lsb = fine
    full = state.ssgenv.value()
    s = f"SSG envelope period fine tune: 0x{fine:02x} ({fine:08b}) (full: {full:016b})"
    return fmt.col("ssg", s)


def SSG_ENV_COARSE_TUNE(cmd: WritePort, fmt: Formatter, state: YM2610State, **_kwargs):
    # NOTE: this is always called prior to SSG_ENV_FINE_TUNE
    coarse = cmd.value
    state.ssgenv.msb = coarse
    s = f"SSG envelope period coarse tune: 0x{coarse:02x} ({coarse:08b})"
    return fmt.col("ssg", s)


def SSG_ENV_SHAPE(cmd: WritePort, fmt: Formatter, _state: YM2610State, **_kwargs):
    en = fmt.bool(fmt.ival(cmd.value, 3, 3))
    dir = fmt.bool(fmt.ival(cmd.value, 2, 2))
    alt = fmt.bool(fmt.ival(cmd.value, 1, 1))
    hold = fmt.bool(fmt.ival(cmd.value, 0, 0))
    s = f"SSG envelope shape: EN:{en} DIR:{dir} ALT:{alt} HOLD:{hold}"
    return fmt.col("ssg", s)


def SSG_FINE_TUNE(cmd: WritePort, fmt: Formatter, state: YM2610State, **kwargs):
    ch: int = kwargs["ch"]
    fine = cmd.value
    state.ssg[ch].lsb = fine
    full = state.ssg[ch].value()
    # freq = 8M / 2 / (16 * (Coarse * 256 + Fine))
    freq = 250000 / full
    s = f"SSG channel {ch}: coarse tune: 0x{fine:02x} ({fine:08b}) (full: {full}) ({freq:.2f} Hz)"
    return fmt.col("ssg", s)


def SSG_COARSE_TUNE(cmd: WritePort, fmt: Formatter, state: YM2610State, **kwargs):
    # NOTE: this is always called prior to SSG_FINE_TUNE
    ch: int = kwargs["ch"]
    coarse = fmt.ival(cmd.value, 0, 3)
    state.ssg[ch].msb = coarse
    s = f"SSG channel {ch}: coarse tune: 0x{coarse:02x} ({coarse:04b})"
    return fmt.col("ssg", s)


def SSG_VOLUME(cmd: WritePort, fmt: Formatter, _state: YM2610State, **kwargs):
    ch: int = kwargs["ch"]
    mode = fmt.ival(cmd.value, 4, 4)
    vol = fmt.val(cmd.value, 0, 3)
    s = f"SSG channel {ch}: mode :{mode} - volume: {vol}"
    return fmt.col("ssg", s)


# ADPCM-A


def ADPCM_A_VOLUME(cmd: WritePort, fmt: Formatter, _state: YM2610State, **kwargs):
    ch: int = kwargs["ch"]
    lf = fmt.bool(fmt.ival(cmd.value, 7, 7))
    ri = fmt.bool(fmt.ival(cmd.value, 6, 6))
    vol = fmt.val(cmd.value, 0, 4)
    s = f"ADPCM-A channel {ch}: Left:{lf} - Right:{ri} - Volume: {vol}"
    return fmt.col("adpcma", s)


def ADPCM_A_ADDR_START_LSB(cmd: WritePort, fmt: Formatter, state: YM2610State, **kwargs):
    # NOTE: this is always called prior to ADPCM_A_ADDR_START_MSB
    ch: int = kwargs["ch"]
    lsb = cmd.value
    state.astart[ch].lsb = lsb
    s = f"ADPCM-A channel {ch}: sample start LSB: {lsb:02x}"
    return fmt.col("adpcma", s)


def ADPCM_A_ADDR_START_MSB(cmd: WritePort, fmt: Formatter, state: YM2610State, **kwargs):
    ch: int = kwargs["ch"]
    msb = cmd.value
    state.astart[ch].msb = msb
    start = state.astart[ch].value() << 8
    s = f"ADPCM-A channel {ch}: sample start MSB: {msb:02x} (full start: {start:06x})"
    return fmt.col("adpcma", s)


def ADPCM_A_ADDR_STOP_LSB(cmd: WritePort, fmt: Formatter, state: YM2610State, **kwargs):
    # NOTE: this is always called prior to ADPCM_A_ADDR_STOP_MSB
    ch: int = kwargs["ch"]
    lsb = cmd.value
    state.astop[ch].lsb = lsb
    s = f"ADPCM-A channel {ch}: sample stop LSB: {lsb:02x}"
    return fmt.col("adpcma", s)


def ADPCM_A_ADDR_STOP_MSB(cmd: WritePort, fmt: Formatter, state: YM2610State, **kwargs):
    ch: int = kwargs["ch"]
    msb = cmd.value
    state.astop[ch].msb = msb
    stop = (state.astop[ch].value() << 8) + 0xFF
    start = state.astart[ch].value() << 8
    s = f"ADPCM-A channel {ch}: sample stop MSB: {msb:02x} (sample: {start:06x}..{stop:06x})"
    return fmt.col("adpcma", s)


def ADPCM_STATUS(cmd: WritePort, fmt: Formatter, _state: YM2610State, **_kwargs):
    v = cmd.value
    ch = ("A1", "A2", "A3", "A4", "A5", "A6", "  ", "B ")
    end = [ch[x] if v & (1 << (x)) else "__" for x in range(8)]
    strend = " | ".join(reversed(end))
    s = f"ADPCM end mask: {strend}  -  ({v:08b})"
    return fmt.col("adpcm", s)


def FM_OP_KEY_SCALE_ATTACK_RATE(cmd: WritePort, fmt: Formatter, _state: YM2610State, **kwargs):
    fm: int = kwargs["fm"]
    op: int = kwargs["op"]
    ks = fmt.val(cmd.value, 6, 7)
    at = fmt.val(cmd.value, 0, 5)
    s = f"FM channel {fm} [OP{op}]: Key scale: {ks} - Attack: {at}"
    return fmt.col("fm", s)


def FM_OP_AM_ON_DECAY_RATE(cmd: WritePort, fmt: Formatter, _state: YM2610State, **kwargs):
    fm: int = kwargs["fm"]
    op: int = kwargs["op"]
    am = fmt.val(cmd.value, 7, 7)
    de = fmt.val(cmd.value, 0, 4)
    s = f"FM channel {fm} [OP{op}]: AM:{am} - Decay: {de}"
    return fmt.col("fm", s)


def FM_OP_SUSTAIN_RATE(cmd: WritePort, fmt: Formatter, _state: YM2610State, **kwargs):
    fm: int = kwargs["fm"]
    op: int = kwargs["op"]
    sr = fmt.val(cmd.value, 0, 4)
    s = f"FM channel {fm} [OP{op}]: Sustain: {sr}"
    return fmt.col("fm", s)


def FM_OP_SUSTAIN_LEVEL_RELEASE_RATE(cmd: WritePort, fmt: Formatter, _state: YM2610State, **kwargs):
    fm: int = kwargs["fm"]
    op: int = kwargs["op"]
    sl = fmt.val(cmd.value, 4, 7)
    re = fmt.val(cmd.value, 0, 3)
    s = f"FM channel {fm} [OP{op}]: Sustain level: {sl}, Release: {re}"
    return fmt.col("fm", s)


def FM_OP_SSG_EG(cmd: WritePort, fmt: Formatter, _state: YM2610State, **kwargs):
    fm: int = kwargs["fm"]
    op: int = kwargs["op"]
    eg = fmt.val(cmd.value, 0, 3)
    s = f"FM channel {fm} [OP{op}]: envelope: {eg}"
    return fmt.col("fm", s)


def FM_OP_TOTAL_LEVEL(cmd: WritePort, fmt: Formatter, _state: YM2610State, **kwargs):
    fm: int = kwargs["fm"]
    op: int = kwargs["op"]
    tl = fmt.ival(cmd.value, 0, 6)
    s = f"FM channel {fm} [OP{op}]: Total level: {tl} (0x{tl:02x}) (Furnace: {127 - tl:02X})"
    return fmt.col("fm", s)


def FM_OP_DETUNE_MULTIPLY(cmd: WritePort, fmt: Formatter, _state: YM2610State, **kwargs):
    fm: int = kwargs["fm"]
    op: int = kwargs["op"]
    det = fmt.ival(cmd.value, 4, 6)
    mul = fmt.val(cmd.value, 0, 3)
    # detune formatted in Furnace value
    detune_fmt = [0, 1, 2, 3, 4, -1, -2, -3]
    s = f"FM channel {fm} [OP{op}]: Detune: {detune_fmt[det]} ({det:03b}), Multiply: {mul}"
    return fmt.col("fm", s)


def FM_FEEDBACK_ALGORITHM(cmd: WritePort, fmt: Formatter, _state: YM2610State, **kwargs):
    fm: int = kwargs["fm"]
    fb = fmt.val(cmd.value, 3, 5)
    al = fmt.val(cmd.value, 0, 2)
    s = f"FM channel {fm}: Feedback: {fb} - Algorithm: {al}"
    return fmt.col("fm", s)


def FM_L_R_AMSENSE_PMSENSE(cmd: WritePort, fmt: Formatter, _state: YM2610State, **kwargs):
    fm: int = kwargs["fm"]
    le = fmt.bool(fmt.ival(cmd.value, 7, 7))
    ri = fmt.bool(fmt.ival(cmd.value, 6, 6))
    ams = fmt.val(cmd.value, 4, 5)
    pms = fmt.val(cmd.value, 0, 2)
    s = f"FM channel {fm}: Left:{le} - Right:{ri} - AM Sense: {ams} - PM Sense: {pms}"
    return fmt.col("fm", s)


def FM_BLOCK_FNUM_2(cmd: WritePort, fmt: Formatter, state: YM2610State, **kwargs):
    # NOTE: this is always called prior to FM_BLOCK_FNUM_1
    fm: int = kwargs["fm"]
    iblock, block = fmt.xval(cmd.value, 3, 5)
    ifnum2, fnum2 = fmt.xval(cmd.value, 0, 2)
    key = fm
    s = f"FM channel {fm}: Block: {block} - F-Num 2: {fnum2}"
    state.fm[key].block = iblock
    state.fm[key].fnum2 = ifnum2
    return fmt.col("fm", s)


def FM_FNUM_1(cmd: WritePort, fmt: Formatter, state: YM2610State, **kwargs):
    fm: int = kwargs["fm"]
    ifnum1, fnum1 = fmt.xval(cmd.value, 0, 7)
    state.fm[fm].fnum1 = ifnum1
    block = state.fm[fm].block
    fnum = state.fm[fm].fnum()
    freq = 55555 * fnum / (2 ** (21 - block))
    note = freq_to_note(freq)
    s = f"FM channel {fm}: F-Num 1: {fnum1} (full: {block:3b}|{fnum:011b}) (freq: {freq:.2f} Hz) (note: {note})"

    return fmt.col("fm", s)


def FM_OP_ENABLED(cmd: WritePort, fmt: Formatter, _state: YM2610State, **_kwargs):
    ch = fmt.ival(cmd.value, 0, 2)
    o1 = fmt.ival(cmd.value, 4, 4)
    o2 = fmt.ival(cmd.value, 5, 5)
    o3 = fmt.ival(cmd.value, 6, 6)
    o4 = fmt.ival(cmd.value, 7, 7)
    # Channel number in YM2610 notation
    chans = {1: 1, 2: 2, 5: 3, 6: 4}
    s1 = "OP1" if o1 else "………"
    s2 = "OP2" if o2 else "………"
    s3 = "OP3" if o3 else "………"
    s4 = "OP4" if o4 else "………"
    # NOTE: report invalid channels (e.g. YM2612)
    ch = chans.get(ch, "INVALID")
    s = f"FM channel {ch} OPs: {s1} {s2} {s3} {s4} ({cmd.value:08b})"
    return fmt.col("fm", s)


def FM_LFO_ON_CONTROL(cmd: WritePort, fmt: Formatter, _state: YM2610State, **_kwargs):
    freqs = [3.98, 5.56, 6.02, 6.37, 6.88, 9.63, 48.1, 72.2]
    lfo = fmt.ival(cmd.value, 3, 3)
    freq = fmt.ival(cmd.value, 0, 2)
    s = f"FM LFO enabled:{fmt.bool(lfo)} frequency: {freqs[freq]}"

    return fmt.col("fm", s)


def ADPCM_B_ADDR_START_LSB(cmd: WritePort, fmt: Formatter, state: YM2610State, **_kwargs):
    lsb = cmd.value
    state.bstart.lsb = lsb
    s = f"ADPCM-B sample start LSB: {lsb:02x}"
    return fmt.col("adpcmb", s)


def ADPCM_B_ADDR_START_MSB(cmd: WritePort, fmt: Formatter, state: YM2610State, **_kwargs):
    msb = cmd.value
    state.bstart.msb = msb
    start = state.bstart.value() << 8
    s = f"ADPCM-B sample start MSB: {msb:02x} (full start: {start:06x})"
    return fmt.col("adpcmb", s)


def ADPCM_B_ADDR_STOP_LSB(cmd: WritePort, fmt: Formatter, state: YM2610State, **_kwargs):
    lsb = cmd.value
    state.bstop.lsb = lsb
    s = f"ADPCM-B sample stop LSB: {lsb:02x}"
    return fmt.col("adpcmb", s)


def ADPCM_B_ADDR_STOP_MSB(cmd: WritePort, fmt: Formatter, state: YM2610State, **_kwargs):
    msb = cmd.value
    state.bstop.msb = msb
    stop = state.bstop.value() << 8
    # NOTE: some drivers configure stop address to 0 before stopping
    # playback, this doesn't count as a sample
    if stop == 0:
        sfmt = ""
    else:
        start = state.bstart.value() << 8
        stop += 0xFF
        sfmt = f" (sample: {start:06x}..{stop:06x})"
    s = f"ADPCM-B sample stop MSB: {msb:02x} (full stop: {stop:06x}){sfmt}"
    return fmt.col("adpcmb", s)


def ADPCM_B_DELTA_N_LSB(cmd: WritePort, fmt: Formatter, state: YM2610State, **_kwargs):
    lsb = cmd.value
    state.bdelta.lsb = lsb
    s = f"ADPCM-B Delta-N LSB: {lsb:02x}"
    return fmt.col("adpcmb", s)


def ADPCM_B_DELTA_N_MSB(cmd: WritePort, fmt: Formatter, state: YM2610State, **_kwargs):
    msb = cmd.value
    state.bdelta.msb = msb
    delta = state.bdelta.value()
    freq = 55555 / 65536 * delta
    s = f"ADPCM-B Delta-N MSB: {msb:02x} (complete Delta-N: {delta:04x} - {freq:.2f} Hz)"
    return fmt.col("adpcmb", s)


def ADPCM_B_START_STOP(cmd: WritePort, fmt: Formatter, state: YM2610State, **_kwargs):
    start = fmt.ival(cmd.value, 7, 7)
    repeat = fmt.ival(cmd.value, 4, 4)
    reset = fmt.ival(cmd.value, 0, 0)
    if start:
        bstart = state.bstart.value() << 8
        bstop = state.bstop.value() << 8
        # NOTE: some drivers set stop to 0, this should not count
        # as a valid sample play, so do not record it
        if bstop != 0:
            bstop += 0xFF
            state.recall_sample(DataType.YM2610_DELTA_T_ROM, bstart, bstop)
        sfmt = f" (sample: {bstart:06x}..{bstop:06x})"
    else:
        sfmt = ""
    s = f"ADPCM-B start:{fmt.bool(start)} - repeat:{fmt.bool(repeat)} - reset:{fmt.bool(reset)}{sfmt}"
    return fmt.col("adpcmb", s)


def ADPCM_B_PAN(cmd: WritePort, fmt: Formatter, _state: YM2610State, **_kwargs):
    le = fmt.bool(fmt.ival(cmd.value, 7, 7))
    ri = fmt.bool(fmt.ival(cmd.value, 6, 6))
    s = f"ADPCM-B pan: L:{le} R:{ri}"
    return fmt.col("adpcmb", s)


def ADPCM_B_VOLUME(cmd: WritePort, fmt: Formatter, _state: YM2610State, **_kwargs):
    s = f"ADPCM-B volume: {cmd.value}"
    return fmt.col("adpcmb", s)


def ADPCM_A_START_STOP(cmd: WritePort, fmt: Formatter, state: YM2610State, **_kwargs):
    v = cmd.value
    op = "stop " if v & 0b10000000 else "start"
    names = ["A6", "A5", "A4", "A3", "A2", "A1", "A0"]
    ch_bits = v & 0b111111
    ch_nb = list(range(6, 0, -1))
    ch_on = [(ch_bits >> (x - 1)) & 1 for x in ch_nb]
    # recall samples played, so that we can identified all
    # samples used when the vgm stream is fully parsed
    if op == "start":
        for ch, on in zip(ch_nb, ch_on):
            if on:
                start = state.astart[ch].value() << 8
                stop = (state.astop[ch].value() << 8) + 0xFF
                state.recall_sample(DataType.YM2610_ADPCM_ROM, start, stop)
    ch_str = [a if ch_bits & e else "……" for (a, e) in zip(names, ch_on)]
    all_ch = " | ".join(ch_str)
    s = f"ADPCM-A {op}: {all_ch}   -  ({v:08b})"
    return fmt.col("adpcma", s)


def ADPCM_A_MASTER_VOLUME(cmd: WritePort, fmt: Formatter, _state: YM2610State, **_kwargs):
    s = f"ADPCM-A master volume: {cmd.value}"
    return fmt.col("adpcma", s)


def make_fmt(fun, **pp_kwargs):
    def _anon(cmd: WritePort, fmt: Formatter, state: YM2610State, **kwargs):
        all_kwargs = pp_kwargs | kwargs
        return fun(cmd, fmt, state, **all_kwargs)

    return _anon


FMT = {
    # SSG registers
    (0, 0x06): SSG_NOISE_TONE,
    (0, 0x07): SSG_ENABLE,
    (0, 0x0B): SSG_ENV_FINE_TUNE,
    (0, 0x0C): SSG_ENV_COARSE_TUNE,
    (0, 0x0D): SSG_ENV_SHAPE,
    # SSG A registers
    (0, 0x00): make_fmt(SSG_FINE_TUNE, ch="A"),
    (0, 0x01): make_fmt(SSG_COARSE_TUNE, ch="A"),
    (0, 0x08): make_fmt(SSG_VOLUME, ch="A"),
    # SSG B registers
    (0, 0x02): make_fmt(SSG_FINE_TUNE, ch="B"),
    (0, 0x03): make_fmt(SSG_COARSE_TUNE, ch="B"),
    (0, 0x09): make_fmt(SSG_VOLUME, ch="B"),
    # SSG C registers
    (0, 0x04): make_fmt(SSG_FINE_TUNE, ch="C"),
    (0, 0x05): make_fmt(SSG_COARSE_TUNE, ch="C"),
    (0, 0x0A): make_fmt(SSG_VOLUME, ch="C"),
    # Reserved
    (0, 0x21): TEST_LSI,
    (1, 0x02): TEST_ADPCM_A,
    # Timer registers
    (0, 0x24): TIMER_A_COUNTER_MSB,
    (0, 0x25): TIMER_A_COUNTER_LSB,
    (0, 0x26): TIMER_B_COUNTER,
    (0, 0x27): TIMER_FLAGS,
    # ADPCM-A registers
    (1, 0x00): ADPCM_A_START_STOP,
    (1, 0x01): ADPCM_A_MASTER_VOLUME,
    # ADPCM-A1 registers
    (1, 0x08): make_fmt(ADPCM_A_VOLUME, ch=1),
    (1, 0x10): make_fmt(ADPCM_A_ADDR_START_LSB, ch=1),
    (1, 0x18): make_fmt(ADPCM_A_ADDR_START_MSB, ch=1),
    (1, 0x20): make_fmt(ADPCM_A_ADDR_STOP_LSB, ch=1),
    (1, 0x28): make_fmt(ADPCM_A_ADDR_STOP_MSB, ch=1),
    # ADPCM-A2 registers
    (1, 0x09): make_fmt(ADPCM_A_VOLUME, ch=2),
    (1, 0x11): make_fmt(ADPCM_A_ADDR_START_LSB, ch=2),
    (1, 0x19): make_fmt(ADPCM_A_ADDR_START_MSB, ch=2),
    (1, 0x21): make_fmt(ADPCM_A_ADDR_STOP_LSB, ch=2),
    (1, 0x29): make_fmt(ADPCM_A_ADDR_STOP_MSB, ch=2),
    # ADPCM-A3 registers
    (1, 0x0A): make_fmt(ADPCM_A_VOLUME, ch=3),
    (1, 0x12): make_fmt(ADPCM_A_ADDR_START_LSB, ch=3),
    (1, 0x1A): make_fmt(ADPCM_A_ADDR_START_MSB, ch=3),
    (1, 0x22): make_fmt(ADPCM_A_ADDR_STOP_LSB, ch=3),
    (1, 0x2A): make_fmt(ADPCM_A_ADDR_STOP_MSB, ch=3),
    # ADPCM-A4 registers
    (1, 0x0B): make_fmt(ADPCM_A_VOLUME, ch=4),
    (1, 0x13): make_fmt(ADPCM_A_ADDR_START_LSB, ch=4),
    (1, 0x1B): make_fmt(ADPCM_A_ADDR_START_MSB, ch=4),
    (1, 0x23): make_fmt(ADPCM_A_ADDR_STOP_LSB, ch=4),
    (1, 0x2B): make_fmt(ADPCM_A_ADDR_STOP_MSB, ch=4),
    # ADPCM-A5 registers
    (1, 0x0C): make_fmt(ADPCM_A_VOLUME, ch=5),
    (1, 0x14): make_fmt(ADPCM_A_ADDR_START_LSB, ch=5),
    (1, 0x1C): make_fmt(ADPCM_A_ADDR_START_MSB, ch=5),
    (1, 0x24): make_fmt(ADPCM_A_ADDR_STOP_LSB, ch=5),
    (1, 0x2C): make_fmt(ADPCM_A_ADDR_STOP_MSB, ch=5),
    # ADPCM-A6 registers
    (1, 0x0D): make_fmt(ADPCM_A_VOLUME, ch=6),
    (1, 0x15): make_fmt(ADPCM_A_ADDR_START_LSB, ch=6),
    (1, 0x1D): make_fmt(ADPCM_A_ADDR_START_MSB, ch=6),
    (1, 0x25): make_fmt(ADPCM_A_ADDR_STOP_LSB, ch=6),
    (1, 0x2D): make_fmt(ADPCM_A_ADDR_STOP_MSB, ch=6),
    # # ADPCM-B registers
    (0, 0x10): ADPCM_B_START_STOP,
    (0, 0x11): ADPCM_B_PAN,
    (0, 0x12): ADPCM_B_ADDR_START_LSB,
    (0, 0x13): ADPCM_B_ADDR_START_MSB,
    (0, 0x14): ADPCM_B_ADDR_STOP_LSB,
    (0, 0x15): ADPCM_B_ADDR_STOP_MSB,
    (0, 0x19): ADPCM_B_DELTA_N_LSB,
    (0, 0x1A): ADPCM_B_DELTA_N_MSB,
    (0, 0x1B): ADPCM_B_VOLUME,
    # ADMPCM
    (0, 0x1C): ADPCM_STATUS,
    # FM registers
    (0, 0x28): FM_OP_ENABLED,
    (0, 0x22): FM_LFO_ON_CONTROL,
    # FM1 registers
    (0, 0x51): make_fmt(FM_OP_KEY_SCALE_ATTACK_RATE, fm=1, op=1),
    (0, 0x61): make_fmt(FM_OP_AM_ON_DECAY_RATE, fm=1, op=1),
    (0, 0x71): make_fmt(FM_OP_SUSTAIN_RATE, fm=1, op=1),
    (0, 0x81): make_fmt(FM_OP_SUSTAIN_LEVEL_RELEASE_RATE, fm=1, op=1),
    (0, 0x91): make_fmt(FM_OP_SSG_EG, fm=1, op=1),
    (0, 0x41): make_fmt(FM_OP_TOTAL_LEVEL, fm=1, op=1),
    (0, 0x31): make_fmt(FM_OP_DETUNE_MULTIPLY, fm=1, op=1),
    (0, 0x59): make_fmt(FM_OP_KEY_SCALE_ATTACK_RATE, fm=1, op=2),
    (0, 0x69): make_fmt(FM_OP_AM_ON_DECAY_RATE, fm=1, op=2),
    (0, 0x79): make_fmt(FM_OP_SUSTAIN_RATE, fm=1, op=2),
    (0, 0x89): make_fmt(FM_OP_SUSTAIN_LEVEL_RELEASE_RATE, fm=1, op=2),
    (0, 0x99): make_fmt(FM_OP_SSG_EG, fm=1, op=2),
    (0, 0x49): make_fmt(FM_OP_TOTAL_LEVEL, fm=1, op=2),
    (0, 0x39): make_fmt(FM_OP_DETUNE_MULTIPLY, fm=1, op=2),
    (0, 0x55): make_fmt(FM_OP_KEY_SCALE_ATTACK_RATE, fm=1, op=3),
    (0, 0x65): make_fmt(FM_OP_AM_ON_DECAY_RATE, fm=1, op=3),
    (0, 0x75): make_fmt(FM_OP_SUSTAIN_RATE, fm=1, op=3),
    (0, 0x85): make_fmt(FM_OP_SUSTAIN_LEVEL_RELEASE_RATE, fm=1, op=3),
    (0, 0x95): make_fmt(FM_OP_SSG_EG, fm=1, op=3),
    (0, 0x45): make_fmt(FM_OP_TOTAL_LEVEL, fm=1, op=3),
    (0, 0x35): make_fmt(FM_OP_DETUNE_MULTIPLY, fm=1, op=3),
    (0, 0x5D): make_fmt(FM_OP_KEY_SCALE_ATTACK_RATE, fm=1, op=4),
    (0, 0x6D): make_fmt(FM_OP_AM_ON_DECAY_RATE, fm=1, op=4),
    (0, 0x7D): make_fmt(FM_OP_SUSTAIN_RATE, fm=1, op=4),
    (0, 0x8D): make_fmt(FM_OP_SUSTAIN_LEVEL_RELEASE_RATE, fm=1, op=4),
    (0, 0x9D): make_fmt(FM_OP_SSG_EG, fm=1, op=4),
    (0, 0x4D): make_fmt(FM_OP_TOTAL_LEVEL, fm=1, op=4),
    (0, 0x3D): make_fmt(FM_OP_DETUNE_MULTIPLY, fm=1, op=4),
    (0, 0xB1): make_fmt(FM_FEEDBACK_ALGORITHM, fm=1),
    (0, 0xB5): make_fmt(FM_L_R_AMSENSE_PMSENSE, fm=1),
    (0, 0xA1): make_fmt(FM_FNUM_1, fm=1),
    (0, 0xA5): make_fmt(FM_BLOCK_FNUM_2, fm=1),
    # FM2 registers
    (0, 0x52): make_fmt(FM_OP_KEY_SCALE_ATTACK_RATE, fm=2, op=1),
    (0, 0x62): make_fmt(FM_OP_AM_ON_DECAY_RATE, fm=2, op=1),
    (0, 0x72): make_fmt(FM_OP_SUSTAIN_RATE, fm=2, op=1),
    (0, 0x82): make_fmt(FM_OP_SUSTAIN_LEVEL_RELEASE_RATE, fm=2, op=1),
    (0, 0x92): make_fmt(FM_OP_SSG_EG, fm=2, op=1),
    (0, 0x42): make_fmt(FM_OP_TOTAL_LEVEL, fm=2, op=1),
    (0, 0x32): make_fmt(FM_OP_DETUNE_MULTIPLY, fm=2, op=1),
    (0, 0x5A): make_fmt(FM_OP_KEY_SCALE_ATTACK_RATE, fm=2, op=2),
    (0, 0x6A): make_fmt(FM_OP_AM_ON_DECAY_RATE, fm=2, op=2),
    (0, 0x7A): make_fmt(FM_OP_SUSTAIN_RATE, fm=2, op=2),
    (0, 0x8A): make_fmt(FM_OP_SUSTAIN_LEVEL_RELEASE_RATE, fm=2, op=2),
    (0, 0x9A): make_fmt(FM_OP_SSG_EG, fm=2, op=2),
    (0, 0x4A): make_fmt(FM_OP_TOTAL_LEVEL, fm=2, op=2),
    (0, 0x3A): make_fmt(FM_OP_DETUNE_MULTIPLY, fm=2, op=2),
    (0, 0x56): make_fmt(FM_OP_KEY_SCALE_ATTACK_RATE, fm=2, op=3),
    (0, 0x66): make_fmt(FM_OP_AM_ON_DECAY_RATE, fm=2, op=3),
    (0, 0x76): make_fmt(FM_OP_SUSTAIN_RATE, fm=2, op=3),
    (0, 0x86): make_fmt(FM_OP_SUSTAIN_LEVEL_RELEASE_RATE, fm=2, op=3),
    (0, 0x96): make_fmt(FM_OP_SSG_EG, fm=2, op=3),
    (0, 0x46): make_fmt(FM_OP_TOTAL_LEVEL, fm=2, op=3),
    (0, 0x36): make_fmt(FM_OP_DETUNE_MULTIPLY, fm=2, op=3),
    (0, 0x5E): make_fmt(FM_OP_KEY_SCALE_ATTACK_RATE, fm=2, op=4),
    (0, 0x6E): make_fmt(FM_OP_AM_ON_DECAY_RATE, fm=2, op=4),
    (0, 0x7E): make_fmt(FM_OP_SUSTAIN_RATE, fm=2, op=4),
    (0, 0x8E): make_fmt(FM_OP_SUSTAIN_LEVEL_RELEASE_RATE, fm=2, op=4),
    (0, 0x9E): make_fmt(FM_OP_SSG_EG, fm=2, op=4),
    (0, 0x4E): make_fmt(FM_OP_TOTAL_LEVEL, fm=2, op=4),
    (0, 0x3E): make_fmt(FM_OP_DETUNE_MULTIPLY, fm=2, op=4),
    (0, 0xB2): make_fmt(FM_FEEDBACK_ALGORITHM, fm=2),
    (0, 0xB6): make_fmt(FM_L_R_AMSENSE_PMSENSE, fm=2),
    (0, 0xA2): make_fmt(FM_FNUM_1, fm=2, op=4),
    (0, 0xA6): make_fmt(FM_BLOCK_FNUM_2, fm=2, op=4),
    (0, 0xA8): make_fmt(FM_FNUM_1, fm=2, op=3),
    (0, 0xAC): make_fmt(FM_BLOCK_FNUM_2, fm=2, op=3),
    (0, 0xA9): make_fmt(FM_FNUM_1, fm=2, op=1),
    (0, 0xAD): make_fmt(FM_BLOCK_FNUM_2, fm=2, op=1),
    (0, 0xAA): make_fmt(FM_FNUM_1, fm=2, op=2),
    (0, 0xAE): make_fmt(FM_BLOCK_FNUM_2, fm=2, op=2),
    # FM3 registers
    (1, 0x41): make_fmt(FM_OP_TOTAL_LEVEL, fm=3, op=1),
    (1, 0x45): make_fmt(FM_OP_TOTAL_LEVEL, fm=3, op=3),
    (1, 0x49): make_fmt(FM_OP_TOTAL_LEVEL, fm=3, op=2),
    (1, 0x4D): make_fmt(FM_OP_TOTAL_LEVEL, fm=3, op=4),
    (1, 0x31): make_fmt(FM_OP_DETUNE_MULTIPLY, fm=3, op=1),
    (1, 0x35): make_fmt(FM_OP_DETUNE_MULTIPLY, fm=3, op=3),
    (1, 0x39): make_fmt(FM_OP_DETUNE_MULTIPLY, fm=3, op=2),
    (1, 0x3D): make_fmt(FM_OP_DETUNE_MULTIPLY, fm=3, op=4),
    (1, 0x51): make_fmt(FM_OP_KEY_SCALE_ATTACK_RATE, fm=3, op=1),
    (1, 0x55): make_fmt(FM_OP_KEY_SCALE_ATTACK_RATE, fm=3, op=3),
    (1, 0x59): make_fmt(FM_OP_KEY_SCALE_ATTACK_RATE, fm=3, op=2),
    (1, 0x5D): make_fmt(FM_OP_KEY_SCALE_ATTACK_RATE, fm=3, op=4),
    (1, 0x61): make_fmt(FM_OP_AM_ON_DECAY_RATE, fm=3, op=1),
    (1, 0x65): make_fmt(FM_OP_AM_ON_DECAY_RATE, fm=3, op=3),
    (1, 0x69): make_fmt(FM_OP_AM_ON_DECAY_RATE, fm=3, op=2),
    (1, 0x6D): make_fmt(FM_OP_AM_ON_DECAY_RATE, fm=3, op=4),
    (1, 0x71): make_fmt(FM_OP_SUSTAIN_RATE, fm=3, op=1),
    (1, 0x75): make_fmt(FM_OP_SUSTAIN_RATE, fm=3, op=3),
    (1, 0x79): make_fmt(FM_OP_SUSTAIN_RATE, fm=3, op=2),
    (1, 0x7D): make_fmt(FM_OP_SUSTAIN_RATE, fm=3, op=4),
    (1, 0x81): make_fmt(FM_OP_SUSTAIN_LEVEL_RELEASE_RATE, fm=3, op=1),
    (1, 0x85): make_fmt(FM_OP_SUSTAIN_LEVEL_RELEASE_RATE, fm=3, op=3),
    (1, 0x89): make_fmt(FM_OP_SUSTAIN_LEVEL_RELEASE_RATE, fm=3, op=2),
    (1, 0x8D): make_fmt(FM_OP_SUSTAIN_LEVEL_RELEASE_RATE, fm=3, op=4),
    (1, 0x91): make_fmt(FM_OP_SSG_EG, fm=3, op=1),
    (1, 0x95): make_fmt(FM_OP_SSG_EG, fm=3, op=3),
    (1, 0x99): make_fmt(FM_OP_SSG_EG, fm=3, op=2),
    (1, 0x9D): make_fmt(FM_OP_SSG_EG, fm=3, op=4),
    (1, 0xB1): make_fmt(FM_FEEDBACK_ALGORITHM, fm=3),
    (1, 0xB5): make_fmt(FM_L_R_AMSENSE_PMSENSE, fm=3),
    (1, 0xA1): make_fmt(FM_FNUM_1, fm=3),
    (1, 0xA5): make_fmt(FM_BLOCK_FNUM_2, fm=3),
    # FM4 registers
    (1, 0x32): make_fmt(FM_OP_DETUNE_MULTIPLY, fm=4, op=1),
    (1, 0x36): make_fmt(FM_OP_DETUNE_MULTIPLY, fm=4, op=3),
    (1, 0x3A): make_fmt(FM_OP_DETUNE_MULTIPLY, fm=4, op=2),
    (1, 0x3E): make_fmt(FM_OP_DETUNE_MULTIPLY, fm=4, op=4),
    (1, 0x52): make_fmt(FM_OP_KEY_SCALE_ATTACK_RATE, fm=4, op=1),
    (1, 0x56): make_fmt(FM_OP_KEY_SCALE_ATTACK_RATE, fm=4, op=3),
    (1, 0x5A): make_fmt(FM_OP_KEY_SCALE_ATTACK_RATE, fm=4, op=2),
    (1, 0x5E): make_fmt(FM_OP_KEY_SCALE_ATTACK_RATE, fm=4, op=4),
    (1, 0x62): make_fmt(FM_OP_AM_ON_DECAY_RATE, fm=4, op=1),
    (1, 0x66): make_fmt(FM_OP_AM_ON_DECAY_RATE, fm=4, op=3),
    (1, 0x6A): make_fmt(FM_OP_AM_ON_DECAY_RATE, fm=4, op=2),
    (1, 0x6E): make_fmt(FM_OP_AM_ON_DECAY_RATE, fm=4, op=4),
    (1, 0x72): make_fmt(FM_OP_SUSTAIN_RATE, fm=4, op=1),
    (1, 0x76): make_fmt(FM_OP_SUSTAIN_RATE, fm=4, op=3),
    (1, 0x7A): make_fmt(FM_OP_SUSTAIN_RATE, fm=4, op=2),
    (1, 0x7E): make_fmt(FM_OP_SUSTAIN_RATE, fm=4, op=4),
    (1, 0x82): make_fmt(FM_OP_SUSTAIN_LEVEL_RELEASE_RATE, fm=4, op=1),
    (1, 0x86): make_fmt(FM_OP_SUSTAIN_LEVEL_RELEASE_RATE, fm=4, op=3),
    (1, 0x8A): make_fmt(FM_OP_SUSTAIN_LEVEL_RELEASE_RATE, fm=4, op=2),
    (1, 0x8E): make_fmt(FM_OP_SUSTAIN_LEVEL_RELEASE_RATE, fm=4, op=4),
    (1, 0x92): make_fmt(FM_OP_SSG_EG, fm=4, op=1),
    (1, 0x96): make_fmt(FM_OP_SSG_EG, fm=4, op=3),
    (1, 0x9A): make_fmt(FM_OP_SSG_EG, fm=4, op=2),
    (1, 0x9E): make_fmt(FM_OP_SSG_EG, fm=4, op=4),
    (1, 0x42): make_fmt(FM_OP_TOTAL_LEVEL, fm=4, op=1),
    (1, 0x46): make_fmt(FM_OP_TOTAL_LEVEL, fm=4, op=3),
    (1, 0x4A): make_fmt(FM_OP_TOTAL_LEVEL, fm=4, op=2),
    (1, 0x4E): make_fmt(FM_OP_TOTAL_LEVEL, fm=4, op=4),
    (1, 0xB2): make_fmt(FM_FEEDBACK_ALGORITHM, fm=4),
    (1, 0xB6): make_fmt(FM_L_R_AMSENSE_PMSENSE, fm=4),
    (1, 0xA2): make_fmt(FM_FNUM_1, fm=4),
    (1, 0xA6): make_fmt(FM_BLOCK_FNUM_2, fm=4),
}


def cmd_formatter(cmd: Command, fmt: Formatter, state: ChipState):
    assert isinstance(cmd, WritePort)
    assert isinstance(state, YM2610State)
    key = (cmd.port, cmd.register)
    formatter = FMT.get(key, fallback_formatter)
    output = formatter(cmd, fmt, state)
    return output


cmd_formatters: dict[int, CommandFormatter] = {0x58: cmd_formatter, 0x59: cmd_formatter}

formatter_colors: dict[str, str] = {
    "timer": "134",
    "ssg": "214",
    "adpcm": "107",
    "adpcma": "150",
    "adpcmb": "194",
    "fm": "75",
}

chip_state: dict[str, type[ChipState]] = {"YM2610": YM2610State}
