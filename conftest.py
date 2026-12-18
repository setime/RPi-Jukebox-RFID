import sys
import os
sys.path.append(os.path.abspath('src/jukebox'))

# Several test modules install a MagicMock for 'jukebox.publishing' at import
# time (via sys.modules.setdefault) when zmq is unavailable. Import the real
# module first, where possible, so that those mocks never replace it and leak
# into unrelated tests.
try:
    import jukebox.publishing  # noqa: F401
except ImportError:
    pass
