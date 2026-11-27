import numpy as np
import pytesseract


def run_ocr(preprocessed_image: np.ndarray) -> list[dict]:
    """Run pytesseract on a preprocessed image page.

    Returns a list of word dictionaries, each containing:
    - 'text': str
    - 'confidence': float (0.0 to 1.0)
    - 'bbox': [x0, y0, x1, y1] normalised to 0..1
    - 'top_px': float (pixel y-coordinate for grouping)
    - 'left_px': float (pixel x-coordinate for ordering)
    """
    h, w = preprocessed_image.shape[:2]
    data = pytesseract.image_to_data(preprocessed_image, output_type=pytesseract.Output.DICT)

    words: list[dict] = []
    num_entries = len(data.get("text", []))

    for i in range(num_entries):
        text = str(data["text"][i]).strip()
        try:
            conf_val = float(data["conf"][i])
        except (ValueError, TypeError):
            continue

        if not text or conf_val < 0:
            continue

        left_px = float(data["left"][i])
        top_px = float(data["top"][i])
        width_px = float(data["width"][i])
        height_px = float(data["height"][i])

        x0 = max(0.0, min(1.0, round(left_px / w, 4)))
        y0 = max(0.0, min(1.0, round(top_px / h, 4)))
        x1 = max(0.0, min(1.0, round((left_px + width_px) / w, 4)))
        y1 = max(0.0, min(1.0, round((top_px + height_px) / h, 4)))

        # Normalize confidence to 0..1
        conf = max(0.0, min(1.0, round(conf_val / 100.0, 4)))

        words.append({
            "text": text,
            "confidence": conf,
            "bbox": [x0, y0, x1, y1],
            "top_px": top_px,
            "left_px": left_px,
        })

    return words
