"""Number-plate reading at the gate.

Uses a YOLOv8 model to find the plate and EasyOCR to read it. Both libraries
are heavy, so they are optional: if they are not installed (or no weights are
configured) the API still works and the plate number is entered manually.
"""
import os
import re

PLATE_RE = re.compile(r"[A-Z]{2}\s?\d{1,2}\s?[A-Z]{1,3}\s?\d{3,4}")


def normalise_plate(text: str) -> str:
    """Upper-case, strip spaces/punctuation: 'ts 09 ea 1234' -> 'TS09EA1234'."""
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def looks_like_indian_plate(text: str) -> bool:
    return bool(PLATE_RE.fullmatch(text.upper().replace(" ", "")) or
                PLATE_RE.fullmatch(text.upper()))


class PlateDetector:
    def __init__(self, weights=None):
        self.weights = weights or os.getenv("PLATE_MODEL")
        self._model = None
        self._reader = None

    @property
    def available(self) -> bool:
        try:
            import ultralytics  # noqa: F401
            import easyocr  # noqa: F401
        except ImportError:
            return False
        return bool(self.weights and os.path.exists(self.weights))

    def _load(self):
        if self._model is None:
            from ultralytics import YOLO
            import easyocr
            self._model = YOLO(self.weights)
            self._reader = easyocr.Reader(["en"], gpu=False)

    def read_plate(self, image_bgr):
        """Return the best plate string found in the image, or None."""
        self._load()
        result = self._model(image_bgr, verbose=False)[0]
        best = None
        for box, conf in zip(result.boxes.xyxy.tolist(), result.boxes.conf.tolist()):
            x1, y1, x2, y2 = map(int, box)
            crop = image_bgr[y1:y2, x1:x2]
            for _, text, ocr_conf in self._reader.readtext(crop):
                plate = normalise_plate(text)
                score = conf * ocr_conf
                if len(plate) >= 6 and (best is None or score > best[1]):
                    best = (plate, score)
        return best[0] if best else None
