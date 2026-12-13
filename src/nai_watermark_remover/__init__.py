"""Remove a known translucent watermark by registration and inverse compositing."""

__version__ = "0.1.0"

from .api import RemovalResult, remove_watermark
from .files import CleanResult, clean_file
from .profiles import Profile, load_profile

__all__ = [
    "CleanResult",
    "clean_file",
    "Profile",
    "RemovalResult",
    "__version__",
    "load_profile",
    "remove_watermark",
]
