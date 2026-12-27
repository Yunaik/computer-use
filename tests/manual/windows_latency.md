# Investigating Windows observation latency

The user-visible symptom is a quick keypress followed by a slow observation. Measure the input, image and accessibility work separately. The desktop agent may request several reads inside one tool call. Worker and native spans nest inside that call, so adding those numbers double counts time.

## Run without a model

Use a Windows x64 test account with .NET Framework 4.8, the build prerequisites in the repository README and English Windows Calculator in Standard mode. Use the same checkout and binaries for both settings. A separate process is necessary because the capture worker reads the setting at startup.

```powershell
uv sync
uv run --no-dev computer-use-build
uv run python tests/manual/windows_latency.py --samples 30
$env:COMPUTER_USE_WINDOWS_PREPARE_CAPTURE = '0'
uv run python tests/manual/windows_latency.py --calculator --samples 5
$env:COMPUTER_USE_WINDOWS_PREPARE_CAPTURE = '1'
uv run python tests/manual/windows_latency.py --calculator --samples 5
Remove-Item Env:COMPUTER_USE_WINDOWS_PREPARE_CAPTURE
```

The first invocation only measures a local worker executing pass. The other invocations can launch Calculator and read its window and images. Close the test app between runs to compare cold launches. Keep it open for a separate warm series. Alternate the order over at least five pairs. Compare worker startup, first app read and first image separately from the warm medians. A first image has one sample per process. Do not infer a tail distribution from one process.

On a disposable Calculator window only, add `--input-window 0` if its window number is 0. This clears the current calculation and enters 123+456+789=. The check requires a display of 1,368. To time a control read, add `--element N` with a current numbered control in a repeatable test setup. IDs can change between runs. The script refuses incomplete first reads with no display or buttons. Never share raw UI logs or screenshots. The script reports numeric samples and does not call a model.

For native worker tests run `dotnet run --project tests/native/windows/IntentTests.csproj` with the .NET 8 SDK. Tests cover cold fallback, preparation, wrong response identity, expiration and replacement of a failed helper.

## Local results

[Raw numeric samples](windows_latency_samples.csv) cover ten fresh worker processes and ten closed-app starts on one Windows 11 PC. This is the fork build based on 0f3daaae. The switch order was 0, 1, 1, 0, 0, 1, 1, 0, 0, 1. Set `--samples 3` to reproduce the sample count. Each cell below is the median across five processes of that process's median in milliseconds. Warm operations ran three times per process. Other operations ran once.

| Measurement | Lazy | Prepared |
|---|---:|---:|
| Start worker | 642.45 | 623.51 |
| Warm worker pass | 1.25 | 1.30 |
| First app tree including launch | 3235.38 | 3288.46 |
| First image | 429.61 | 267.55 |
| Warm tree | 519.80 | 507.86 |
| Warm image | 217.80 | 221.15 |

The first image was 162 ms faster at the median. Warm pictures took about the same time. The first lazy run included a 9498 ms launch and a 2413 ms image. Both are retained. The sample is too small to characterize the tail. Preparation has a resource cost and remains optional.

A separate smoke test with preparation enabled used `--calculator --samples 2 --element 5 --input-window 0` on this fixture. Element reads took 23 ms at the median, Escape took 423 ms, expression input took 817 ms and verifying the result took 427 ms. Each input measurement includes the SDK's own observation and is one sample only.

## Interpret the change

With the flag set, the driver starts its existing capture subprocess on a background thread. The prepare message names no window. The helper initializes its Direct3D device, obtains the capture activation factory and encodes a blank 1×1 bitmap. It sends a request ID and readiness acknowledgement. The first capture still needs its own fresh frame. It checks the acknowledgement within the original request deadline and picture budget. Disposing the owner stops the helper.

The default remains lazy. Early startup can cost CPU, memory and a graphics device even if the session never requests an image. Overlap with startup is the hypothesis to test. No input, observation or approval is skipped.

## Reproduce the integration measurement

The integration host is [openSkydive at 21a60732](https://github.com/ThinkFlowLab/openSkydive/tree/21a60732c28dfb8df78ccf31274f8ebeb6db1a3e). Its Windows setup uses openJiuwen computer-use at a42ba925 with patches through 0086. Keep these patches for this comparison. The unmodified upstream checkout has different SDK behavior.

1. In a separate checkout, follow that OSD revision's Windows setup. Use a disposable desktop and a dedicated driver checkout. Set up the normal patched driver before applying this experiment. Keep the same Rust engine and OSD revision across runs.
2. Export only the native changes from this fork with `git diff --output=C:/Temp/capture.patch 0f3daaae HEAD -- os_adapter/windows` using an existing scratch folder. In the dedicated patched driver run `git apply --check C:/Temp/capture.patch`, then `git apply C:/Temp/capture.patch`. Rebuild using the Python environment that loads this driver with `computer-use-build`. Verify the imported package location with `python -c "import computer_use; print(computer_use.__file__)"`. Avoid running setup again between arms.
3. Start a fresh bridge per arm. Use Act mode, the general agent, OpenRouter Haiku 5.5, OPENSKYDIVE_LOCATE=off and OPENSKYDIVE_PLAN_FAST_KEYS=1. Compare the ordinary pinned build with the capture patch and COMPUTER_USE_WINDOWS_PREPARE_CAPTURE=1. Keep test windows isolated. Live runs send app text and possibly images to the chosen provider and submit a Google search. Use only authorized test data and a configured credential. No key belongs in a command, report or fixture.
4. Ask the agent to open Calculator and compute 123+456+789, create deme.txt containing exactly hello world in a fresh local folder, then open Chrome and search for 华为mate80手机价格. Use three separate tasks. Begin with Calculator and Chrome closed and Notepad running. Verify the display, saved bytes and submitted Google query. Leave any unrelated windows alone.
5. Record elapsed time from each start command to its terminal event. Exclude bridge warmup and independent verification. Sum tool and model spans separately. Count model calls and report all failed or paused attempts. Keep the initial app list and first look outside the tool sum. These measurements vary with the generated plan, app state and machine load.

Use `python tests/manual/windows_profile.py <path-to-jsonl>` with a local bridge run log or native SDK trace. It emits only counts and durations for known event categories. Pass a single task log for per-task totals. A worker trace can include warmup and multiple tasks. Use distinct runs or split it at task boundaries before comparing per-task native spans.

## Follow-up for the SDK team

- Time UI Automation acquisition, native serialization, worker delivery and rendering independently. Record tree size and partial status with timings. A small transport no-op cannot explain seconds spent walking a window.
- Investigate an explicit SDK option for callers already performing their own targeted verification. Preserve delivery receipts, error recovery, authorization and pause behavior. Avoid rewriting generated Python.
- Retain the complete first observation. A rejected one-node launch experiment returned a partial Calculator tree without its display and buttons. The first observation can be reused by read_initial_window. The next agent turn had to read the entire window again.
- The host also requests repeated full-window reads before and after planned actions. A future host change needs fresh evidence of window identity, focus and modal state before narrower checks can replace these reads.
