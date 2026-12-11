"""车牌识别封装：hyperlpr3 懒加载，异常内聚，不向视图抛出。"""
import time

import cv2
import numpy as np

_catcher = None
_load_error = None


def _get_catcher():
    global _catcher, _load_error
    if _catcher is None:
        if _load_error is not None:
            raise RuntimeError(_load_error)
        try:
            from hyperlpr3 import LicensePlateCatcher

            _catcher = LicensePlateCatcher()
        except Exception as exc:  # noqa: BLE001
            _load_error = f"模型加载失败: {exc}"
            raise RuntimeError(_load_error) from exc
    return _catcher


def _normalize(item):
    if isinstance(item, dict):
        return (
            item.get("plate_code") or item.get("plate"),
            float(item.get("rec_confidence") or item.get("confidence") or 0),
            item.get("det_bound_box") or item.get("box"),
        )
    if isinstance(item, (list, tuple)):
        plate = item[0] if len(item) > 0 else None
        conf = float(item[1]) if len(item) > 1 and item[1] is not None else 0.0
        box = item[3] if len(item) > 3 else None
        return plate, conf, box
    return None, 0.0, None


def recognize(file_obj):
    """对上传文件对象进行识别，返回 dict。"""
    t0 = time.time()
    try:
        data = file_obj.read()
        arr = np.frombuffer(data, np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    except Exception as exc:  # noqa: BLE001
        return {"error": f"图片读取失败: {exc}", "elapsed_ms": int((time.time() - t0) * 1000)}

    if img is None:
        return {"error": "无法解析图片，请上传有效图像", "elapsed_ms": int((time.time() - t0) * 1000)}

    try:
        results = _get_catcher()(img)
    except Exception as exc:  # noqa: BLE001
        return {"error": f"识别失败: {exc}", "elapsed_ms": int((time.time() - t0) * 1000)}

    elapsed = int((time.time() - t0) * 1000)
    if not results:
        return {"plate": None, "confidence": 0.0, "box": None, "elapsed_ms": elapsed, "error": "未识别到车牌"}

    best_plate, best_conf, best_box = None, 0.0, None
    for item in results:
        plate, conf, box = _normalize(item)
        if plate and conf >= best_conf:
            best_plate, best_conf, best_box = plate, conf, box

    return {
        "plate": best_plate,
        "confidence": round(float(best_conf), 4),
        "box": best_box,
        "elapsed_ms": elapsed,
        "error": None if best_plate else "未识别到有效车牌",
    }
