import argparse
import json
import multiprocessing
import random


def simulate(size):
    counts = [0] * 6
    first = [0] * 6
    last = [-1] * 6
    max_runs = [0] * 6
    max_gaps = [0] * 6
    getrandbits = random.Random().getrandbits
    first_face, previous = -1, -1
    run, leading_run, adjacent_matches = 0, 0, 0
    for i in range(size):
        face = getrandbits(3)
        while face >= 6:
            face = getrandbits(3)
        last_seen = last[face]
        if last_seen == -1:
            first[face] = i
        gap = i - last_seen - 1
        if gap > max_gaps[face]:
            max_gaps[face] = gap
        last[face] = i
        counts[face] += 1
        if face == previous:
            run += 1
            adjacent_matches += 1
        else:
            previous, run = face, 1
        if run > max_runs[face]:
            max_runs[face] = run
        if run == i + 1:
            leading_run = run
            first_face = face
    faces = list(zip(counts, first, last, max_runs, max_gaps))
    return size, leading_run, run, faces, (first_face, previous, adjacent_matches)


def count_adjacent_matches(parts):
    count, previous = 0, -1
    for _, _, _, _, (first_face, last_face, matches) in parts:
        count += matches + (first_face == previous)
        previous = last_face
    return count


def merge(parts, rolls):
    faces = {}
    for face in range(6):
        count, max_run, max_gap = 0, 0, 0
        offset, last_seen, suffix = 0, -1, 0
        for size, leading_run, trailing_run, stats_by_face, _ in parts:
            hits, first, last, longest_run, longest_gap = stats_by_face[face]
            if hits:
                count += hits
                max_run = max(max_run, longest_run)
                max_gap = max(max_gap, longest_gap, offset + first - last_seen - 1)
                last_seen = offset + last
                if first == 0:
                    max_run = max(max_run, suffix + leading_run)
            if hits != size:
                suffix = 0
            if last == size - 1:
                suffix += trailing_run
            offset += size
        faces[str(face + 1)] = {
            "count": count,
            "percentage": 100 * count / rolls,
            "max_run": max_run,
            "max_gap": max(max_gap, rolls - last_seen - 1),
        }
    return faces


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("rolls", type=int)
    parser.add_argument("workers", type=int)
    args = parser.parse_args()
    if min(args.rolls, args.workers) < 1:
        parser.error("rolls and workers must be positive integers")

    workers = min(args.workers, args.rolls)
    size, remainder = divmod(args.rolls, workers)
    sizes = [size + (i < remainder) for i in range(workers)]
    if workers == 1:
        parts = [simulate(args.rolls)]
    else:
        with multiprocessing.Pool(workers) as pool:
            parts = pool.map(simulate, sizes)
    print(
        json.dumps(
            {
                "workers": workers,
                "faces": merge(parts, args.rolls),
                "adjacent_matches": count_adjacent_matches(parts),
            }
        )
    )


if __name__ == "__main__":
    main()
