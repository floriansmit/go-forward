"""Copied into a run folder and executed by the external Badlands interpreter."""
from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import platform
from pathlib import Path


def run_through_final_interval(model):
    run = model.run_to_time
    if importlib.metadata.version("badlands") == "2.3.1":
        # The upstream loop jumps straight to tEnd when the next event is the
        # end of the run. Apply the one-condition fix to this instance only.
        import inspect
        import textwrap

        source = textwrap.dedent(inspect.getsource(run))
        guard = "if tStop < tEnd:"
        if source.count(guard) == 1:
            source = source.replace(guard, "if tStop <= tEnd:")
            namespace = {}
            exec(compile(source, inspect.getfile(run), "exec"), run.__globals__, namespace)
            run = namespace["run_to_time"].__get__(model)
    run(model.input.tEnd, verbose=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("xml", type=Path)
    args = parser.parse_args()
    if Path("cancel.request").exists():
        raise SystemExit(130)
    if os.name == "posix" and os.getpgrp() != os.getpid():
        os.setsid()
    Path("model_pid.json").write_text(json.dumps({"pid": os.getpid()}), encoding="utf-8")
    import badlands
    from badlands.model import Model

    model = Model()
    model.load_xml(str(args.xml), verbose=True)
    # gFlex 1.3.0 leaves q0=None after solving a direct qs load. Its next
    # initialize() accepts an absent q0 with qs, but rejects that stale None.
    if getattr(model, "flex", None) is not None and hasattr(model.flex, "flex") and importlib.metadata.version("gflex") == "1.3.0":
        plate = model.flex.flex
        initialize = plate.initialize

        def initialize_load(*args, **kwargs):
            if vars(plate).get("q0", False) is None and plate.qs is not None:
                del plate.q0
            return initialize(*args, **kwargs)

        plate.initialize = initialize_load
    settings = Path("settings.json")
    config = json.loads(settings.read_text(encoding="utf-8")) if settings.exists() else {}
    builder = config.get("model_builder", {})
    if getattr(model,"straTIN",None) is not None:
        from badlands_class_transport import configure_classes
        configure_classes(model, builder.get("classes",[]))
    from badlands_layer_flow import normalize_inlets, record_layer_flow
    if model.input.riverNb and importlib.metadata.version("badlands") == "2.3.1":
        normalize_inlets(model)
    with record_layer_flow(model, builder.get("history_fields", []), builder.get("history_shallow_m", 10.)) as steps:
        run_through_final_interval(model)
    Path("runtime.json").write_text(json.dumps({
        "python": platform.python_version(), "badlands": importlib.metadata.version("badlands"),
        "go_forward_patch": getattr(badlands, "GO_FORWARD_PATCH", None),
        "transport_steps": steps,
        "end_time_years": model.input.tEnd, "output_folder": str(model.input.outDir),
    }, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
