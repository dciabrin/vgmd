from pathlib import Path

from vgmd.cli import VGMD

VGM_DIR = Path(__file__).parent / "vgm"


def test_vgmd_object_initialization_vgm():
    """Test that a VGMD object can be instantiated from a VGM file."""
    with open(VGM_DIR / "ym2610-fm.vgm", "rb") as f:
        _ = VGMD.new(f)


def test_vgmd_object_initialization_vgz():
    """Test that a VGMD object can be instantiated."""
    with open(VGM_DIR / "ym2610-fm.vgz", "rb") as f:
        _ = VGMD.new(f)
