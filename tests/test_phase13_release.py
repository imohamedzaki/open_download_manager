from odm import __version__
from odm.release import RELEASE_CHANNEL, VERSION


def test_release_metadata():
    assert __version__ == "1.0.0"
    assert VERSION == "1.0.0"
    assert RELEASE_CHANNEL == "stable"
