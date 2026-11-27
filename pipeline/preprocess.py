import cv2
import numpy as np


def to_grayscale(image: np.ndarray) -> np.ndarray:
    """Convert an image to grayscale if it is not already."""
    if len(image.shape) == 2:
        return image
    if image.shape[2] == 4:
        return cv2.cvtColor(image, cv2.COLOR_BGRA2GRAY)
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def estimate_skew_angle(gray_image: np.ndarray) -> float:
    """Estimate the skew angle in degrees using minimum area bounding box."""
    thresh = cv2.threshold(gray_image, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    coords = np.column_stack(np.where(thresh > 0))
    if coords.size == 0:
        return 0.0

    rect = cv2.minAreaRect(coords)
    angle = rect[-1]
    if angle < -45.0:
        return -(90.0 + angle)
    elif angle > 45.0:
        return 90.0 - angle
    else:
        return -angle


def rotate_image(image: np.ndarray, angle: float) -> np.ndarray:
    """Rotate image by given angle around its center, padding with white."""
    if abs(angle) < 0.01:
        return image.copy()

    h, w = image.shape[:2]
    center = (w // 2, h // 2)
    rot_mat = cv2.getRotationMatrix2D(center, angle, 1.0)
    border_val = 255 if len(image.shape) == 2 else (255, 255, 255)
    return cv2.warpAffine(image, rot_mat, (w, h), borderMode=cv2.BORDER_CONSTANT, borderValue=border_val)


def deskew(gray_image: np.ndarray) -> np.ndarray:
    """Estimate skew angle and rotate image to deskew."""
    angle = estimate_skew_angle(gray_image)
    if abs(angle) > 0.1:
        return rotate_image(gray_image, angle)
    return gray_image


def denoise(gray_image: np.ndarray) -> np.ndarray:
    """Apply median filter denoising."""
    return cv2.medianBlur(gray_image, 3)


def adaptive_threshold(gray_image: np.ndarray) -> np.ndarray:
    """Apply adaptive Gaussian thresholding."""
    return cv2.adaptiveThreshold(
        gray_image, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 15, 8
    )


def preprocess_image(image: np.ndarray) -> np.ndarray:
    """Apply the full preprocessing pipeline: grayscale, deskew, and denoise."""
    gray = to_grayscale(image)
    deskewed = deskew(gray)
    denoised = denoise(deskewed)
    return denoised
