from pathlib import Path

from vgmd.cli import extract_samples_from_vgm_blocks
from vgmd.core import VGMD
from vgmd.vgm import DataType

VGM_DIR = Path(__file__).parent / "vgm"


def test_vgmd_object_initialization_vgm():
    """Test that a VGMD object can be instantiated from a VGM file."""
    with open(VGM_DIR / "ym2610-fm.vgm", "rb") as f:
        _ = VGMD.new(f)


def test_vgmd_object_initialization_vgz():
    """Test that a VGMD object can be instantiated."""
    with open(VGM_DIR / "ym2610-fm.vgz", "rb") as f:
        _ = VGMD.new(f)


def test_vgmd_extract_samples(tmp_path):
    """Test that a the VGMD object can parse and extract samples from a VGZ."""
    # This VGM has a single ADPCM-A sample
    with open(VGM_DIR / "ym2610-adpcm.vgz", "rb") as f:
        v = VGMD.new(f)
        extract_samples_from_vgm_blocks(v, tmp_path)
        # after processing, the vgmd object recalls all the samples seen
        s = next(iter(v.state.samples[DataType.YM2610_ADPCM_ROM].values()))
        expected_name = f"{s.start:06x}-{s.stop:06x}.adpcma"
        for f in tmp_path.iterdir():
            if f.name == expected_name:
                print(len(f.read_bytes()))
                if len(f.read_bytes()) == (s.stop - s.start) + 1:
                    return
        assert False
