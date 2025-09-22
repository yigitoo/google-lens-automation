"""
Image processing service for Google Lens data.

This module provides image processing functionality including:
- Image enhancement and optimization
- OCR (Optical Character Recognition)
- Image format conversion
- Quality assessment
- Metadata extraction
"""

import cv2
import numpy as np
from PIL import Image, ImageEnhance, ImageFilter, ImageOps
import pytesseract
from typing import Dict, List, Optional, Union, Tuple, Any
from pathlib import Path
import io
import base64
import hashlib
import time

from ..config.settings import ImageProcessingSettings
from ..utils.logging import get_logger


class ImageProcessor:
    """
    Image processing service for Google Lens data.

    Provides various image processing capabilities including:
    - Image enhancement and optimization
    - OCR text extraction
    - Format conversion
    - Quality assessment
    - Metadata extraction
    """

    def __init__(self, config: Optional[ImageProcessingSettings] = None):
        """
        Initialize the image processor.

        Args:
            config: Image processing configuration
        """
        self.config = config or ImageProcessingSettings()
        self.logger = get_logger(__name__)

        # Configure OCR
        if self.config.ocr_enabled:
            try:
                # Set OCR configuration
                self.ocr_config = '--oem 3 --psm 6'
                self.logger.info("OCR enabled and configured")
            except Exception as e:
                self.logger.warning(f"OCR configuration failed: {e}")
                self.config.ocr_enabled = False

    def enhance_image(
        self,
        image_path: Union[str, Path],
        output_path: Optional[Union[str, Path]] = None,
        enhancement_type: str = "auto"
    ) -> Dict[str, Any]:
        """
        Enhance image quality for better scraping results.

        Args:
            image_path: Path to input image
            output_path: Path for enhanced image (optional)
            enhancement_type: Type of enhancement ('auto', 'brightness', 'contrast', 'sharpness')

        Returns:
            Dictionary with enhancement results
        """
        try:
            self.logger.info(f"Enhancing image: {image_path}")

            # Load image
            image = Image.open(image_path)
            original_size = image.size

            # Apply enhancements based on type
            if enhancement_type == "auto":
                enhanced_image = self._auto_enhance(image)
            elif enhancement_type == "brightness":
                enhanced_image = self._enhance_brightness(image)
            elif enhancement_type == "contrast":
                enhanced_image = self._enhance_contrast(image)
            elif enhancement_type == "sharpness":
                enhanced_image = self._enhance_sharpness(image)
            else:
                enhanced_image = image

            # Save enhanced image
            if output_path:
                enhanced_image.save(output_path, quality=self.config.jpeg_quality)
                self.logger.info(f"Enhanced image saved to: {output_path}")
            else:
                # Create temporary output path
                output_path = Path(image_path).parent / f"enhanced_{Path(image_path).name}"
                enhanced_image.save(output_path, quality=self.config.jpeg_quality)

            return {
                "success": True,
                "original_size": original_size,
                "enhanced_size": enhanced_image.size,
                "output_path": str(output_path),
                "enhancement_type": enhancement_type
            }

        except Exception as e:
            self.logger.error(f"Error enhancing image {image_path}: {e}")
            return {
                "success": False,
                "error": str(e)
            }

    def extract_text_from_image(
        self,
        image_path: Union[str, Path],
        language: str = "eng",
        preprocess: bool = True
    ) -> Dict[str, Any]:
        """
        Extract text from image using OCR.

        Args:
            image_path: Path to image
            language: OCR language code
            preprocess: Whether to preprocess image before OCR

        Returns:
            Dictionary with OCR results
        """
        if not self.config.ocr_enabled:
            return {"error": "OCR is not enabled"}

        try:
            self.logger.info(f"Extracting text from image: {image_path}")

            # Load image
            image = cv2.imread(str(image_path))
            if image is None:
                return {"error": "Could not load image"}

            # Preprocess if requested
            if preprocess:
                image = self._preprocess_for_ocr(image)

            # Extract text
            text = pytesseract.image_to_string(image, lang=language, config=self.ocr_config)

            # Get confidence scores
            data = pytesseract.image_to_data(image, lang=language, config=self.ocr_config, output_type=pytesseract.Output.DICT)

            # Calculate average confidence
            confidences = [int(conf) for conf in data['conf'] if int(conf) > 0]
            avg_confidence = np.mean(confidences) if confidences else 0

            # Get word-level data
            words = []
            for i, conf in enumerate(data['conf']):
                if int(conf) > 0:
                    words.append({
                        "text": data['text'][i],
                        "confidence": int(conf),
                        "bbox": (data['left'][i], data['top'][i], data['width'][i], data['height'][i])
                    })

            return {
                "success": True,
                "text": text.strip(),
                "confidence": avg_confidence,
                "word_count": len(words),
                "words": words,
                "language": language
            }

        except Exception as e:
            self.logger.error(f"Error extracting text from image {image_path}: {e}")
            return {
                "success": False,
                "error": str(e)
            }

    def convert_image_format(
        self,
        image_path: Union[str, Path],
        output_format: str = "JPEG",
        output_path: Optional[Union[str, Path]] = None
    ) -> Dict[str, Any]:
        """
        Convert image to different format.

        Args:
            image_path: Path to input image
            output_format: Target format ('JPEG', 'PNG', 'WEBP', etc.)
            output_path: Output path (optional)

        Returns:
            Dictionary with conversion results
        """
        try:
            self.logger.info(f"Converting image {image_path} to {output_format}")

            # Load image
            image = Image.open(image_path)

            # Determine output path
            if output_path is None:
                input_path = Path(image_path)
                output_path = input_path.parent / f"{input_path.stem}.{output_format.lower()}"

            # Convert and save
            if output_format.upper() == "JPEG":
                # Convert to RGB if necessary
                if image.mode in ('RGBA', 'LA', 'P'):
                    image = image.convert('RGB')
                image.save(output_path, format=output_format, quality=self.config.jpeg_quality)
            else:
                image.save(output_path, format=output_format)

            return {
                "success": True,
                "original_format": image.format,
                "output_format": output_format,
                "output_path": str(output_path),
                "size": image.size
            }

        except Exception as e:
            self.logger.error(f"Error converting image {image_path}: {e}")
            return {
                "success": False,
                "error": str(e)
            }

    def resize_image(
        self,
        image_path: Union[str, Path],
        target_size: Tuple[int, int],
        output_path: Optional[Union[str, Path]] = None,
        maintain_aspect_ratio: bool = True
    ) -> Dict[str, Any]:
        """
        Resize image to target dimensions.

        Args:
            image_path: Path to input image
            target_size: Target (width, height)
            output_path: Output path (optional)
            maintain_aspect_ratio: Whether to maintain aspect ratio

        Returns:
            Dictionary with resize results
        """
        try:
            self.logger.info(f"Resizing image {image_path} to {target_size}")

            # Load image
            image = Image.open(image_path)
            original_size = image.size

            # Resize
            if maintain_aspect_ratio:
                image.thumbnail(target_size, Image.Resampling.LANCZOS)
            else:
                image = image.resize(target_size, Image.Resampling.LANCZOS)

            # Save
            if output_path is None:
                input_path = Path(image_path)
                output_path = input_path.parent / f"resized_{input_path.name}"

            image.save(output_path, quality=self.config.jpeg_quality)

            return {
                "success": True,
                "original_size": original_size,
                "new_size": image.size,
                "output_path": str(output_path)
            }

        except Exception as e:
            self.logger.error(f"Error resizing image {image_path}: {e}")
            return {
                "success": False,
                "error": str(e)
            }

    def assess_image_quality(
        self,
        image_path: Union[str, Path]
    ) -> Dict[str, Any]:
        """
        Assess image quality and provide metrics.

        Args:
            image_path: Path to image

        Returns:
            Dictionary with quality metrics
        """
        try:
            self.logger.info(f"Assessing quality of image: {image_path}")

            # Load image
            image = cv2.imread(str(image_path))
            if image is None:
                return {"error": "Could not load image"}

            # Convert to grayscale for some metrics
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

            # Calculate metrics
            metrics = {
                "resolution": image.shape[:2],
                "file_size": Path(image_path).stat().st_size,
                "brightness": np.mean(gray),
                "contrast": np.std(gray),
                "sharpness": self._calculate_sharpness(gray),
                "noise_level": self._estimate_noise(gray),
                "blur_detection": self._detect_blur(gray)
            }

            # Calculate overall quality score
            quality_score = self._calculate_quality_score(metrics)
            metrics["quality_score"] = quality_score

            return {
                "success": True,
                "metrics": metrics
            }

        except Exception as e:
            self.logger.error(f"Error assessing image quality {image_path}: {e}")
            return {
                "success": False,
                "error": str(e)
            }

    def extract_image_metadata(
        self,
        image_path: Union[str, Path]
    ) -> Dict[str, Any]:
        """
        Extract metadata from image.

        Args:
            image_path: Path to image

        Returns:
            Dictionary with metadata
        """
        try:
            self.logger.info(f"Extracting metadata from image: {image_path}")

            # Load image with PIL
            image = Image.open(image_path)

            # Basic metadata
            metadata = {
                "format": image.format,
                "mode": image.mode,
                "size": image.size,
                "width": image.width,
                "height": image.height,
                "file_size": Path(image_path).stat().st_size,
                "file_hash": self._calculate_file_hash(image_path)
            }

            # EXIF data if available
            if hasattr(image, '_getexif') and image._getexif():
                exif_data = image._getexif()
                if exif_data:
                    metadata["exif"] = self._parse_exif_data(exif_data)

            # Color information
            if image.mode in ('RGB', 'RGBA'):
                # Convert to numpy array for analysis
                img_array = np.array(image)
                metadata["color_info"] = self._analyze_colors(img_array)

            return {
                "success": True,
                "metadata": metadata
            }

        except Exception as e:
            self.logger.error(f"Error extracting metadata from image {image_path}: {e}")
            return {
                "success": False,
                "error": str(e)
            }

    def create_image_thumbnail(
        self,
        image_path: Union[str, Path],
        thumbnail_size: Tuple[int, int] = (150, 150),
        output_path: Optional[Union[str, Path]] = None
    ) -> Dict[str, Any]:
        """
        Create thumbnail of image.

        Args:
            image_path: Path to input image
            thumbnail_size: Thumbnail dimensions
            output_path: Output path (optional)

        Returns:
            Dictionary with thumbnail results
        """
        try:
            self.logger.info(f"Creating thumbnail for image: {image_path}")

            # Load image
            image = Image.open(image_path)

            # Create thumbnail
            image.thumbnail(thumbnail_size, Image.Resampling.LANCZOS)

            # Save
            if output_path is None:
                input_path = Path(image_path)
                output_path = input_path.parent / f"thumb_{input_path.name}"

            image.save(output_path, quality=self.config.jpeg_quality)

            return {
                "success": True,
                "original_size": Image.open(image_path).size,
                "thumbnail_size": image.size,
                "output_path": str(output_path)
            }

        except Exception as e:
            self.logger.error(f"Error creating thumbnail for image {image_path}: {e}")
            return {
                "success": False,
                "error": str(e)
            }

    def _auto_enhance(self, image: Image.Image) -> Image.Image:
        """Apply automatic enhancement to image."""
        # Enhance contrast
        enhancer = ImageEnhance.Contrast(image)
        image = enhancer.enhance(1.2)

        # Enhance brightness
        enhancer = ImageEnhance.Brightness(image)
        image = enhancer.enhance(1.1)

        # Enhance sharpness
        enhancer = ImageEnhance.Sharpness(image)
        image = enhancer.enhance(1.3)

        return image

    def _enhance_brightness(self, image: Image.Image) -> Image.Image:
        """Enhance image brightness."""
        enhancer = ImageEnhance.Brightness(image)
        return enhancer.enhance(1.3)

    def _enhance_contrast(self, image: Image.Image) -> Image.Image:
        """Enhance image contrast."""
        enhancer = ImageEnhance.Contrast(image)
        return enhancer.enhance(1.4)

    def _enhance_sharpness(self, image: Image.Image) -> Image.Image:
        """Enhance image sharpness."""
        enhancer = ImageEnhance.Sharpness(image)
        return enhancer.enhance(1.5)

    def _preprocess_for_ocr(self, image: np.ndarray) -> np.ndarray:
        """Preprocess image for better OCR results."""
        # Convert to grayscale
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

        # Apply Gaussian blur to reduce noise
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)

        # Apply threshold to get binary image
        _, thresh = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

        # Apply morphological operations
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
        processed = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel)

        return processed

    def _calculate_sharpness(self, gray_image: np.ndarray) -> float:
        """Calculate image sharpness using Laplacian variance."""
        laplacian = cv2.Laplacian(gray_image, cv2.CV_64F)
        return laplacian.var()

    def _estimate_noise(self, gray_image: np.ndarray) -> float:
        """Estimate noise level in image."""
        # Apply median filter
        median = cv2.medianBlur(gray_image, 3)

        # Calculate difference
        diff = cv2.absdiff(gray_image, median)

        # Return mean difference as noise estimate
        return np.mean(diff)

    def _detect_blur(self, gray_image: np.ndarray) -> Dict[str, Any]:
        """Detect blur in image."""
        # Calculate Laplacian variance
        laplacian_var = self._calculate_sharpness(gray_image)

        # Determine blur level
        if laplacian_var > 100:
            blur_level = "sharp"
        elif laplacian_var > 50:
            blur_level = "slightly_blurred"
        else:
            blur_level = "blurred"

        return {
            "laplacian_variance": laplacian_var,
            "blur_level": blur_level
        }

    def _calculate_quality_score(self, metrics: Dict[str, Any]) -> float:
        """Calculate overall quality score from metrics."""
        score = 0.0

        # Resolution score (0-25 points)
        width, height = metrics["resolution"]
        if width >= 1920 and height >= 1080:
            score += 25
        elif width >= 1280 and height >= 720:
            score += 20
        elif width >= 800 and height >= 600:
            score += 15
        else:
            score += 10

        # Brightness score (0-20 points)
        brightness = metrics["brightness"]
        if 100 <= brightness <= 155:
            score += 20
        elif 80 <= brightness <= 175:
            score += 15
        else:
            score += 10

        # Contrast score (0-20 points)
        contrast = metrics["contrast"]
        if contrast > 30:
            score += 20
        elif contrast > 20:
            score += 15
        else:
            score += 10

        # Sharpness score (0-20 points)
        sharpness = metrics["sharpness"]
        if sharpness > 100:
            score += 20
        elif sharpness > 50:
            score += 15
        else:
            score += 10

        # Noise score (0-15 points)
        noise = metrics["noise_level"]
        if noise < 5:
            score += 15
        elif noise < 10:
            score += 10
        else:
            score += 5

        return min(score, 100.0)

    def _calculate_file_hash(self, file_path: Union[str, Path]) -> str:
        """Calculate SHA-256 hash of file."""
        hash_sha256 = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_sha256.update(chunk)
        return hash_sha256.hexdigest()

    def _parse_exif_data(self, exif_data: Dict) -> Dict[str, Any]:
        """Parse EXIF data into readable format."""
        # Common EXIF tags
        exif_tags = {
            271: "Make",
            272: "Model",
            306: "DateTime",
            36867: "DateTimeOriginal",
            33432: "Copyright",
            37377: "ShutterSpeedValue",
            37378: "ApertureValue",
            37379: "BrightnessValue",
            37380: "ExposureBiasValue",
            37381: "MaxApertureValue",
            37382: "SubjectDistance",
            37383: "MeteringMode",
            37384: "LightSource",
            37385: "Flash",
            37386: "FocalLength",
            41985: "WhiteBalance",
            41986: "DigitalZoomRatio",
            41987: "FocalLengthIn35mmFilm",
            41988: "SceneCaptureType",
            41989: "GainControl",
            41990: "Contrast",
            41991: "Saturation",
            41992: "Sharpness",
            41993: "DeviceSettingDescription",
            41994: "SubjectDistanceRange"
        }

        parsed_exif = {}
        for tag_id, value in exif_data.items():
            if tag_id in exif_tags:
                parsed_exif[exif_tags[tag_id]] = str(value)

        return parsed_exif

    def _analyze_colors(self, img_array: np.ndarray) -> Dict[str, Any]:
        """Analyze color information in image."""
        # Calculate color statistics
        colors = {
            "mean_rgb": np.mean(img_array[:, :, :3], axis=(0, 1)).tolist(),
            "std_rgb": np.std(img_array[:, :, :3], axis=(0, 1)).tolist(),
            "dominant_colors": self._get_dominant_colors(img_array)
        }

        return colors

    def _get_dominant_colors(self, img_array: np.ndarray, num_colors: int = 5) -> List[List[int]]:
        """Get dominant colors in image."""
        # Reshape image to 2D array of pixels
        pixels = img_array[:, :, :3].reshape(-1, 3)

        # Use k-means to find dominant colors
        from sklearn.cluster import KMeans

        kmeans = KMeans(n_clusters=num_colors, random_state=42, n_init=10)
        kmeans.fit(pixels)

        # Get cluster centers (dominant colors)
        dominant_colors = kmeans.cluster_centers_.astype(int).tolist()

        return dominant_colors
