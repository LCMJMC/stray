from scratch_helper import scratch

scratch("one")  # CALL:py-helper-one
scratch("two")  # CALL:py-helper-two


def setup():
    scratch("three")  # CALL:py-helper-three


setup()
