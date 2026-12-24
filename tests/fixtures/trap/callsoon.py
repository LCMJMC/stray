# The event loop runs a call that was handed over on another line.
import asyncio
import os
import tempfile


async def main():
    path = os.path.join(tempfile.gettempdir(), "sfx-callsoon")
    asyncio.get_running_loop().call_soon(os.mkdir, path)  # LEAK:callsoon
    await asyncio.sleep(0.01)


def run():
    asyncio.run(main())


run()
