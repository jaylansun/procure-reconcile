"""本机通过 macOS Vision，Linux 通过 Tesseract 获取中英文文本与位置。"""

import csv
import io
import subprocess
import sys

from PIL import Image


def _vision(data):
    import Vision
    from Foundation import NSAutoreleasePool, NSData

    pool = NSAutoreleasePool.alloc().init()
    try:
        request = Vision.VNRecognizeTextRequest.alloc().init()
        request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
        request.setRecognitionLanguages_(["zh-Hans", "en-US"])
        request.setUsesLanguageCorrection_(False)
        handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(
            NSData.dataWithBytes_length_(data, len(data)), {}
        )
        ok, _ = handler.performRequests_error_([request], None)
        if not ok:
            raise ValueError("本机 OCR 不可用，请检查系统支持")
        for observation in request.results():
            candidate = observation.topCandidates_(1)[0]
            (x, y), (width, height) = observation.boundingBox()
            yield (
                str(candidate.string()),
                [x, 1 - y - height, width, height],
                float(candidate.confidence()),
            )
    finally:
        del pool


def _tesseract(data, width, height):
    completed = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", "chi_sim+eng", "--psm", "6", "tsv"],
        input=data,
        capture_output=True,
        timeout=25,
        check=True,
    )
    rows = csv.DictReader(
        io.StringIO(completed.stdout.decode()), delimiter="\t", quoting=csv.QUOTE_NONE
    )
    for row in rows:
        if row.get("text", "").strip():
            box = [
                int(row["left"]) / width,
                int(row["top"]) / height,
                int(row["width"]) / width,
                int(row["height"]) / height,
            ]
            yield row["text"], box, float(row["conf"]) / 100


def recognize(image: Image.Image):
    """坐标以已校正预览的左上角为原点，宽高按页面归一化。"""
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    data = buf.getvalue()
    if sys.platform == "darwin":
        return list(_vision(data))
    return list(_tesseract(data, *image.size))
