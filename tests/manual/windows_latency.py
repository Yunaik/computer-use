# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Windows developer benchmark. Default runs a worker no-op. Desktop access requires --calculator."""

import argparse
import asyncio
import json
import math
import statistics
import time

from computer_use_mcp.session import ExecutionSession


def report(operation, values):
    ordered = sorted(values)
    print(json.dumps({  # noqa: T201 - numeric benchmark output
        "operation": operation,
        "samples": len(values),
        "median_ms": round(statistics.median(values), 2),
        "p95_ms": round(ordered[math.ceil(0.95 * len(values)) - 1], 2),
        "raw_ms": [round(value, 2) for value in values],
    }), flush=True)


async def run(args):
    session = ExecutionSession(allow_global_input=False)

    async def measure(name, code, count=1):
        times = []
        for _ in range(count):
            start = time.perf_counter_ns()
            response = await session.execute(code)
            times.append((time.perf_counter_ns() - start) / 1e6)
            if response.get("isError"):
                raise RuntimeError(f"{name} failed. Inspect the local driver log before sharing results.")
        report(name, times)

    try:
        await measure("worker start", "pass")
        await measure("warm worker", "pass", args.samples)
        if not args.calculator:
            return
        await measure("first app read", "app = computer.app('Calculator')\ntree = app.read(view='tree')\n"
                      "assert 'Display is' in tree.text and 'button' in tree.text")
        await measure("first image", "image = app.read(view='image')")
        await measure("warm tree", "tree = app.read(view='tree')", args.samples)
        await measure("warm image", "image = app.read(view='image')", args.samples)
        if args.element is not None:
            await measure("element", f"field = app.element({args.element})\nresult = field.read()", args.samples)
        if args.input_window is not None:
            window = args.input_window
            await measure("clear key", f"key = app.press_key('Escape', window={window})")
            await measure("type expression", f"receipt = app.type_text('123+456+789=', window={window})")
            await measure("verify", "import re\nresult = app.read(view='tree')\n"
                          "assert re.search(r'Display is 1[,.\\s]?368(?!\\d)', result.text)")
    finally:
        await session.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=5, choices=range(1, 101), metavar="N")
    parser.add_argument("--calculator", action="store_true", help="Open and observe the Windows Calculator.")
    parser.add_argument("--element", type=int, help="Optional numbered Calculator control in a repeatable fixture.")
    parser.add_argument("--input-window", type=int, help="Clear this Calculator window and enter a test calculation.")
    options = parser.parse_args()
    for number in (options.element, options.input_window):
        if number is not None and (not options.calculator or number < 0):
            parser.error("Use --calculator and a nonnegative ID.")
    asyncio.run(run(options))
