################################################################################
# scripts/utils/modules.py - MODULES: THE PYTHON HOOKS OF THE PARTS INSTALLED APART
#
# PURPOSE:
#   The Python side of scripts/lib/modules.php: Create model (scripts/utils/custom_analysis.py, part of the program)
#   and every scripts/modules/<id>/hooks.py, loaded once, can answer what the analysis asks.
#   Hooks: get_model(name, sensitivity, sf_thresh) -> a model or None;
#   window_filter(model, conf, main) -> None or a function (scores, slot, file) -> (drop the window,
#   {species: (sound type or None, score)}) applied to each window of that model (scores = model.extra_scores[i]).
#   Without a Custom model or a module nothing changes.
#
# DEPENDENCIES:
#   - scripts/utils/core.py (BS_SCRIPTS), scripts/utils/custom_analysis.py
#
# USAGE:
#   Referenced by scripts/utils/models.py, scripts/utils/analysis.py, scripts/utils/shadow.py
################################################################################

"""The model hooks of the analysis: Create model (utils/custom_analysis.py), then the modules installed in
scripts/modules/<id>/ (hooks.py); none answering: every call answers None."""
import glob
import importlib.util
import logging
import os
import sys

from . import core

log = logging.getLogger(__name__)
_HOOKS = None


def hooks():
    global _HOOKS
    if _HOOKS is None:
        # Create model is part of the program (owner 2026-12-21): its hooks come first, then the modules installed
        _HOOKS = []
        try:
            from . import custom_analysis
            _HOOKS.append(custom_analysis)
        except Exception as e:  # noqa: BLE001  the Custom models never stop the station
            log.error('Create model not loaded: %s', e)
        for path in sorted(glob.glob(os.path.join(core.BS_SCRIPTS, 'modules', '*', 'hooks.py'))):
            mid = os.path.basename(os.path.dirname(path))
            if mid == 'create_model':  # part of the program since 2026-12-21: a copy left by the old module is skipped
                continue
            try:
                if os.path.dirname(path) not in sys.path:
                    sys.path.append(os.path.dirname(path))
                spec = importlib.util.spec_from_file_location(f'bs_module_{mid}', path)
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                _HOOKS.append(mod)
            except Exception as e:  # noqa: BLE001  a broken module never stops the station
                log.error('module %s not loaded: %s', mid, e)
    return _HOOKS


def first(name, *args, **kwargs):
    """The first answer that is not None of the hook of that name."""
    for mod in hooks():
        fn = getattr(mod, name, None)
        if fn is None:
            continue
        value = fn(*args, **kwargs)
        if value is not None:
            return value
    return None
