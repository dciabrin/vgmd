import argparse
import os.path
import sys

from .core import VGMD, ANSITermFormatter


def cli_arguments_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Multi-chip VGM decoder")

    parser.add_argument(
        "-b",
        "--blocks",
        dest="blocks",
        action="store_true",
        help="Only print sample/data blocks statistics",
    )

    parser.add_argument(
        "-e",
        "--extract",
        metavar="DIR",
        type=str,
        dest="extract_dir",
        help="save samples from data blocks to disk",
    )

    parser.add_argument(
        "-C",
        "--color",
        nargs="?",
        choices=["auto", "always", "never"],
        default="auto",
        dest="color",
        help="Use color output for decoding VGM commands",
    )

    parser.add_argument(
        "-s",
        "--stream",
        dest="stream",
        metavar="CHIP",
        type=str,
        default="",
        help="Process a stream of VGM commands from chip CHIP",
    )

    parser.add_argument(
        "FILE",
        default=None,
        help="VGM file to process. Use '-' to process stdin",
    )

    parser.add_argument(
        "-v",
        "--verbose",
        dest="verbose",
        action="store_true",
        help="print details of processing",
    )
    return parser


def print_vgm_blocks_statistics(v: VGMD):
    # decode the entire stream to gather stats
    for _ in v.commands():
        pass

    state = v.state
    for key in state.samples:
        blocks = [b for b in state.blocks.values() if b.type == key]
        if len(blocks) == 0:
            continue
        else:
            print(f"BLOCKS FOR {key.name}")
            for b in blocks:
                print(f"   block {b.id:2d}: {b.beg:06x}..{b.end:06x}")
        samples = sorted(state.samples[key].values())
        if len(samples) > 0:
            print(f"samples played for {key.name}")
            for s in samples:
                print(f"   {s.start:06x}..{s.stop:06x} [{s.block_id}]")
        print()


def extract_samples_from_vgm_blocks(v: VGMD, output_dir: str):
    # decode the entire stream to gather stats
    for _ in v.commands():
        pass

    state = v.state
    for key in state.samples:
        print(f"Extracting samples for block {key.name}")
        for s in sorted(state.samples[key].values()):
            block = state.blocks[s.block_id]
            filename = f"{s.start:06x}-{s.stop:06x}.{block.extension}"
            destname = os.path.join(output_dir, filename)
            data = block.slice(s.start, s.stop)
            with open(destname, "wb") as of:
                of.write(data)
            print(f"  [{s.start:06x}..{s.stop:06x}] saved as {destname} ({len(data)} bytes)")
    print("All samples extracted")


def print_decoded_vgm_stream(v: VGMD):
    for cmd in v.commands():
        desc: str = getattr(cmd, "__desc__", "")
        if desc:
            print(cmd.__desc__)


def error(str: str, error_code: int = 1):
    prog_name = os.path.basename(sys.argv[0])
    print(f"{prog_name}: error: {str}", file=sys.stderr)
    sys.exit(error_code)


def error_from_assert(e: AssertionError):
    import linecache
    import traceback

    tb = traceback.extract_tb(e.__traceback__)[-1]
    if tb.lineno:
        source_line = linecache.getline(tb.filename, tb.lineno).strip()
    else:
        source_line = ""
    msg = f"failed assertion @ {tb.filename}:{tb.name}():{tb.lineno}, {source_line}"
    if str(e) != "":
        msg += f" ({e!s})"
    error(msg)


def main():

    arguments = cli_arguments_parser().parse_args()

    if arguments.color is None:
        # no value with --color --> --color=always
        use_color = True
    elif arguments.color == "never":
        use_color = False
    elif arguments.color == "always":
        use_color = True
    else:
        if os.environ.get("NO_COLOR") or os.environ.get("TERM") == "dumb":
            use_color = False
        else:
            use_color = True
    fmt = ANSITermFormatter(use_color)

    if arguments.extract_dir is not None:
        print(arguments.extract_dir)
        if not os.path.exists(arguments.extract_dir):
            error(f"directory '{arguments.extract_dir}' does not exist")
        elif not os.path.isdir(arguments.extract_dir):
            error(f"argument '{arguments.extract_dir}' must be to a directory")

    try:
        if arguments.FILE == "-":
            input = open(sys.stdin.fileno(), "rb", closefd=False)  # noqa
        else:
            input = open(arguments.FILE, "rb")  # noqa

        chip = arguments.stream
        if chip != "" and chip not in ["YM2610"]:
            error(f"unsupported chip: {chip}")

        v = VGMD.new(input, formatter=fmt, chip=chip)

        if arguments.blocks:
            print_vgm_blocks_statistics(v)
        elif arguments.extract_dir:
            extract_samples_from_vgm_blocks(v, arguments.extract_dir)
        else:
            print_decoded_vgm_stream(v)

    except BrokenPipeError:
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
        sys.exit(1)
    except AssertionError as e:
        error_from_assert(e)


if __name__ == "__main__":
    main()
