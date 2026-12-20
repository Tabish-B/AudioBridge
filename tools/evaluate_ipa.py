"""Compute phoneme error rate from expert and predicted token arrays in JSONL."""

import argparse
import json
from collections import defaultdict
from pathlib import Path


def edit_distance(reference, prediction):
    previous = list(range(len(prediction) + 1))
    for i, expected in enumerate(reference, 1):
        current = [i]
        for j, actual in enumerate(prediction, 1):
            current.append(
                min(current[-1] + 1, previous[j] + 1, previous[j - 1] + (expected != actual))
            )
        previous = current
    return previous[-1]


def evaluate(records):
    totals = defaultdict(lambda: [0, 0, 0])
    for record in records:
        reference, prediction = record["reference"], record["prediction"]
        if not all(
            isinstance(seq, list) and all(isinstance(t, str) and t for t in seq)
            for seq in (reference, prediction)
        ):
            raise ValueError("reference and prediction must be arrays of phoneme tokens.")
        if not reference:
            raise ValueError("Reference phoneme arrays must be nonempty.")
        group = totals[record.get("profile", "Unspecified")]
        group[0] += edit_distance(reference, prediction)
        group[1] += len(reference)
        group[2] += 1
    return {
        profile: {
            "errors": errors,
            "reference_phonemes": count,
            "samples": samples,
            "per": errors / count,
        }
        for profile, (errors, count, samples) in totals.items()
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSONL with reference and prediction token arrays")
    args = parser.parse_args()
    with args.input.open(encoding="utf-8") as stream:
        records = (json.loads(line) for line in stream if line.strip())
        print(json.dumps(evaluate(records), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
