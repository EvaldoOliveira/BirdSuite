################################################################################
# scripts/utils/custom_analysis.py - CREATE MODEL: THE CUSTOM MODELS IN THE ANALYSIS (US-165)
#
# PURPOSE:
#   The Custom models at the analysis' model hooks (scripts/utils/modules.py, the points a module uses too): get_model gives a Custom model
#   (BirdNET+ V3.0 and the owner's classes as a third output, one ONNX), window_filter applies its classes to each
#   window: a noise class at or above its Min. confidence drops the window (when set to) and is logged (the main
#   analysis only), a species class gives the sound type, a species only the classes hear is added.
#
# DEPENDENCIES:
#   - scripts/utils/custom_model.py, scripts/utils/models.py (BirdNETPlusV30)
#
# USAGE:
#   Loaded by scripts/utils/modules.py before the modules' hooks
################################################################################

"""Create model: the Custom models in the analysis."""
import logging
import os

import numpy as np

from . import custom_model as custom
from . import models

log = logging.getLogger(__name__)


class CustomV3(models.BirdNETPlusV30):
    """A Custom model of the station: BirdNET+ V3.0 plus the owner's classes as a third output, one ONNX.

    The V3 part answers exactly as BirdNET+ V3.0 (same labels, geo model and settings); every window also gets the
    scores of the custom classes, kept in extra_scores for the analysis (window_filter applies them)."""

    def __init__(self, name, sens, sf_thresh):
        if models.ort is None:
            raise RuntimeError(f'{name} needs ONNX Runtime')
        models.BirdNETPlusV30.ensure_model(self)  # the base model's labels and geo model
        self.custom_name = name
        self.model_path = os.path.join(models.MODEL_PATH, name, f'{name}.onnx')
        if not os.path.isfile(self.model_path):
            raise ValueError(f'MODEL {name!r}: {self.model_path} is missing (Station > Create model)')
        self.session = self._session(self.model_path)
        self.labels = [models.avilist_name(label) for label in models.get_model_labels(models.BirdNETPlusV30.model_name)]
        self.custom_classes = [row['cls'] for row in custom.read_classes(name)['classes']]
        self.extra_scores = []
        self._sensitivity = max(0.5, min(1.0 - (sens - 1.0), 1.5))
        self._geo_model = models.GeoModelV3(models.BirdNETPlusV30.model_name, sf_thresh)
        self.common_names, self._min_score = self._load_names_and_minimums()

    def predict(self, chunk):
        scores, extra = self.session.run(['predictions', 'custom'], {'input': np.array(chunk, dtype='float32')[np.newaxis, :]})
        self.extra_scores.append(extra[0])
        scores = np.where(scores[0] >= self._min_score, scores[0], 0.0)
        return self.label(self.scale(scores))


def get_model(name, sens, sf_thresh):
    return CustomV3(name, sens, sf_thresh) if custom.is_custom(name) else None


def window_filter(model, conf, main=True):
    """(scores, slot, file) -> (drop the window, {species: (sound type or None, score)}), each class at or above its own
    Min. confidence (config/custom_model.json); main: the station's analysis (logs and alerts the noises), not the
    second model."""
    classes = getattr(model, 'custom_classes', None)
    if not classes:
        return None
    params = custom.load_params()
    meta = [(cls, *custom.class_of(cls), custom.class_params(cls, params, conf)) for cls in classes]

    def hits(scores, slot, file):
        drop, typed = False, {}
        for (cls, kind, species, stype, prm), score in zip(meta, scores, strict=False):
            if kind == 'other' or score < prm['min_conf']:
                continue
            if kind == 'noise':
                drop = drop or bool(prm.get('drops'))
                if main and (prm.get('drops') or prm.get('alert')):
                    if prm.get('drops'):
                        log.info('Dropped by the custom model: %s (%.2f)', stype, score)
                    try:
                        start, stop = slot.split(';')
                        custom.log_noise(file, start, stop, cls, float(score), conf)
                    except Exception as e:  # noqa: BLE001  the noise log never stops the analysis
                        log.warning('noise log failed: %s', e)
            elif kind == 'bird' and (species not in typed or score > typed[species][1]):
                typed[species] = (None if stype == custom.UNTYPED else stype, float(score))
        return drop, typed
    return hits
