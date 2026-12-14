from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .agent import assess_with_agent as assess
from .schemas import WaterQualityAssessment
from .validation import parse_sensor_json, validate_images


def main() -> int:
    parser = argparse.ArgumentParser(description="Screen a water sample using sensor JSON and JPG images.")
    parser.add_argument("--sensors", required=True, type=Path, help="Path to sensor JSON")
    parser.add_argument("--image", required=True, action="append", type=Path, help="JPG image (repeatable)")
    args = parser.parse_args()
    try:
        sensor_data = parse_sensor_json(args.sensors.read_text(encoding="utf-8"))
        images = [(path.name, path.read_bytes()) for path in args.image]
        validate_images(images)
        result: WaterQualityAssessment = assess(sensor_data, images)
        print(result.model_dump_json(indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({"error": {"type": type(exc).__name__, "message": str(exc)}}))
        print(str(exc), file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
