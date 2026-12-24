import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "site-packages"))
import sfxpydep  # noqa: E402

sfxpydep.scratch("one")  # LEAK:py-dep-one
sfxpydep.save("two")  # LEAK:py-dep-two
