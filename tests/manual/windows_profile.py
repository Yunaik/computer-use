# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Summarize local JSONL without printing commands, window contents, IDs or paths."""

import argparse
import json
from collections import defaultdict
from pathlib import Path


def summarize(paths):
    samples = defaultdict(list)
    for path in paths:
        pending = {}
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                row = json.loads(line)
                event = row.get("event")
                if event in ("model_call_ended", "tool_call", "apps_listed", "first_look"):
                    key = "bridge." + event
                    duration = row.get("ms")
                elif row.get("kind") == "command_start":
                    params = row.get("params") or {}
                    method = row.get("method")
                    if method == "inspect":
                        method = (params.get("query") or {}).get("kind")
                    elif method == "execute":
                        method = (params.get("command") or {}).get("kind")
                    pending[row["id"]] = method
                    continue
                elif row.get("kind") == "command_end":
                    operation = pending.pop(row["id"], None)
                    if operation not in ("capture", "nodes", "applications", "launch_application",
                                         "key_sequence", "pointer_sequence", "native_action", "surfaces"):
                        operation = "other"
                    key = "native." + operation
                    duration = row.get("durationMs")
                elif row.get("kind") == "execution_end":
                    key = "worker.execution"
                    duration = row.get("durationMs")
                else:
                    continue
                if isinstance(duration, (int, float)) and 0 <= duration < float("inf"):
                    samples[key].append(duration)
    return {
        name: {"n": len(values), "sum_ms": round(sum(values), 2), "max_ms": max(values),
               "over_1s": sum(value > 1000 for value in values)}
        for name, values in sorted(samples.items())
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", type=Path, nargs="+")
    print(json.dumps(summarize(parser.parse_args().logs), indent=2))  # noqa: T201 - numeric summary
