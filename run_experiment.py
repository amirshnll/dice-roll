import argparse
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

HERE = Path(__file__).resolve().parent
DEFAULT_ROLLS = 100_000_000_000
FAIR_PROBABILITY = 1 / 6
LANGUAGE_COLORS = ("#2274A5", "#1B8060", "#8350A4", "#BA5B1C")
COMPARISON_CHART = "04-comparison.png"
CHARTS = (
    ("count", "Roll count and percentage", "01-counts.png"),
    ("max_run", "Longest streak of each face", "02-longest-streaks.png"),
    ("max_gap", "Longest streak without each face", "03-longest-absences.png"),
)


def chi_square_p_value(statistic, degrees_of_freedom):
    half = statistic / 2
    p_value = math.erfc(math.sqrt(half))
    term = 2 * math.sqrt(half / math.pi) * math.exp(-half)
    for df in range(3, degrees_of_freedom + 1, 2):
        p_value += term
        term *= 2 * half / df
    return min(1.0, p_value)


def add_statistics(data, rolls, elapsed):
    expected_count = rolls * FAIR_PROBABILITY
    fair_variance = FAIR_PROBABILITY * (1 - FAIR_PROBABILITY)
    face_sd = math.sqrt(rolls * fair_variance)
    chi_square = 0.0
    deviations = []
    for face in data["faces"].values():
        difference = (6 * face["count"] - rolls) / 6
        deviation = 100 * difference / rolls
        face["deviation_percentage_points"] = deviation
        face["frequency_z_score"] = difference / face_sd
        deviations.append(deviation)
        chi_square += difference**2 / expected_count

    pairs = rolls - 1
    matches = data.pop("adjacent_matches")
    adjacent = {
        "pairs": pairs,
        "matches": matches,
        "percentage": None,
        "deviation_percentage_points": None,
        "z_score": None,
        "p_value_approx": None,
    }
    if pairs:
        difference = (6 * matches - pairs) / 6
        z_score = difference / math.sqrt(pairs * fair_variance)
        adjacent.update(
            percentage=100 * matches / pairs,
            deviation_percentage_points=100 * difference / pairs,
            z_score=z_score,
        )
        if pairs >= 30:
            adjacent["p_value_approx"] = math.erfc(abs(z_score) / math.sqrt(2))

    data["statistics"] = {
        "uniformity_test": {
            "chi_square": chi_square,
            "degrees_of_freedom": 5,
            "p_value_approx": (
                chi_square_p_value(chi_square, 5) if rolls >= 30 else None
            ),
        },
        "rms_deviation_percentage_points": math.sqrt(sum(d**2 for d in deviations) / 6),
        "max_abs_deviation_percentage_points": max(map(abs, deviations)),
        "adjacent_repeat_test": adjacent,
        "simulation_seconds": elapsed,
        "rolls_per_second": rolls / elapsed,
    }


def compare_frequencies(languages):
    counts = [
        [data["faces"][str(face)]["count"] for face in range(1, 7)]
        for data in languages.values()
    ]
    expected = [sum(column) / len(counts) for column in zip(*counts)]
    degrees_of_freedom = 3 * 5  # Four languages and six faces.
    chi_square = None
    p_value = None
    if min(expected) > 0:
        chi_square = sum(
            (count - target) ** 2 / target
            for row in counts
            for count, target in zip(row, expected)
        )
        if min(expected) >= 5:
            p_value = chi_square_p_value(chi_square, degrees_of_freedom)
    return {
        "chi_square": chi_square,
        "degrees_of_freedom": degrees_of_freedom,
        "p_value_approx": p_value,
    }


def draw_charts(results, directory, plt):
    from matplotlib.ticker import MaxNLocator, StrMethodFormatter

    faces = range(1, 7)
    languages = results["languages"]
    for metric, title, filename in CHARTS:
        is_count = metric == "count"
        width = 15 if is_count else 10.5
        figure, axes = plt.subplots(
            2, 2, sharey=True, figsize=(width, 7), layout="constrained"
        )
        figure.suptitle(
            f"{title} · {results['rolls_per_language']:,} rolls per language"
        )
        figure.supxlabel(
            "Die face" if is_count else "Die face and overall roll percentage"
        )
        figure.supylabel("Rolls")
        largest = max(
            stats[metric]
            for data in languages.values()
            for stats in data["faces"].values()
        )
        for ax, (language, data), color in zip(
            axes.flat, languages.items(), LANGUAGE_COLORS
        ):
            rows = [data["faces"][str(face)] for face in faces]
            values = [row[metric] for row in rows]
            labels = [f"{value:,}" for value in values]
            if is_count:
                labels = [
                    f"{label}\n{row['percentage']:.4f}%"
                    for label, row in zip(labels, rows)
                ]
                face_labels = [str(face) for face in faces]
            else:
                face_labels = [
                    f"{face}\n{row['percentage']:.4f}%"
                    for face, row in zip(faces, rows)
                ]
            bars = ax.bar(faces, values, width=0.68, color=color)
            ax.bar_label(
                bars, labels=labels, padding=3, fontsize=8.5 if is_count else 9
            )
            ax.set(title=language, ylim=(0, max(1, largest * 1.23)))
            ax.set_xticks(faces, labels=face_labels, fontsize=9)
            ax.yaxis.set_major_locator(MaxNLocator(nbins=6, integer=True))
            ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
            ax.set_axisbelow(True)
            ax.grid(axis="y", alpha=0.25)
            ax.spines[["top", "right"]].set_visible(False)
        figure.savefig(directory / filename, dpi=150)
        plt.close(figure)


def draw_comparison(results, directory, plt):
    figure, axes = plt.subplots(2, 2, figsize=(11, 7.5), layout="constrained")
    figure.suptitle(
        f"Language comparison · {results['rolls_per_language']:,} rolls per language"
    )
    frequency, adjacent, p_values, speed = axes.flat
    languages = results["languages"]
    names = list(languages)
    positions = range(len(names))
    faces = range(1, 7)
    analyses = [data["statistics"] for data in languages.values()]

    for index, (name, data) in enumerate(languages.items()):
        offsets = [face + 0.14 * (index - 1.5) for face in faces]
        deviations = [
            data["faces"][str(face)]["deviation_percentage_points"] for face in faces
        ]
        frequency.scatter(
            offsets, deviations, color=LANGUAGE_COLORS[index], label=name, zorder=3
        )
    frequency.axhline(0, color="0.4", linewidth=1)
    frequency.set(
        title="Face frequency vs. a fair die",
        xlabel="Die face",
        ylabel="Deviation (percentage points)",
        xticks=list(faces),
    )
    frequency.legend(
        ncols=2, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.18)
    )
    frequency.grid(axis="y", alpha=0.25)

    repeats = [
        data["adjacent_repeat_test"]["deviation_percentage_points"] for data in analyses
    ]
    for position, deviation, color in zip(positions, repeats, LANGUAGE_COLORS):
        if deviation is not None:
            adjacent.scatter(deviation, position, color=color, zorder=3)
    adjacent.axvline(0, color="0.4", linewidth=1)
    adjacent.set(
        title="Equal consecutive rolls vs. a fair die",
        xlabel="Deviation (percentage points)",
    )

    tests = (
        ("uniformity_test", "Face counts (χ²)", "o", -0.11),
        ("adjacent_repeat_test", "Adjacent matches", "D", 0.11),
    )
    for key, label, marker, offset in tests:
        points = [
            (data[key]["p_value_approx"], index + offset)
            for index, data in enumerate(analyses)
            if data[key]["p_value_approx"] is not None
        ]
        if points:
            values, rows = zip(*points)
            p_values.scatter(
                values, rows, marker=marker, color="0.25", label=label, zorder=3
            )
    pooled_p = results["frequency_homogeneity_test"]["p_value_approx"]
    title = (
        "Statistical tests"
        if pooled_p is None
        else f"Statistical tests · between-language p = {pooled_p:.3g}"
    )
    p_values.set(
        title=title,
        xlabel="Approximate p-value",
        xlim=(-0.025, 1.025),
        xticks=[0, 0.25, 0.5, 0.75, 1],
    )
    if p_values.collections:
        p_values.legend(
            ncols=2, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.18)
        )

    rates = [data["rolls_per_second"] / 1_000_000 for data in analyses]
    bars = speed.barh(positions, rates, color=LANGUAGE_COLORS, height=0.55)
    speed.bar_label(
        bars, labels=[f"{rate:.3g}" for rate in rates], padding=4, fontsize=8
    )
    speed.set(
        title="Simulation throughput",
        xlabel="Million rolls per second",
        xlim=(0, max(rates) * 1.23),
    )

    for ax in (adjacent, p_values, speed):
        ax.set(yticks=list(positions), yticklabels=names, ylim=(len(names) - 0.5, -0.5))
        ax.grid(axis="x", alpha=0.25)
        ax.set_axisbelow(True)
    for ax in axes.flat:
        ax.spines[["top", "right"]].set_visible(False)
    figure.savefig(directory / COMPARISON_CHART, dpi=150)
    plt.close(figure)


def run_experiment(rolls, workers, output, plt):
    output.mkdir(parents=True, exist_ok=True)
    results = {
        "rolls_per_language": rolls,
        "fair_die": {
            "expected_count_per_face": rolls * FAIR_PROBABILITY,
            "face_percentage": 100 * FAIR_PROBABILITY,
            "adjacent_match_percentage": 100 * FAIR_PROBABILITY,
        },
        "languages": {},
    }
    with TemporaryDirectory(prefix=".dice-", dir=output) as temp:
        stage = Path(temp)
        go_binary = stage / "dice-go"
        commands = {
            "Go": [str(go_binary)],
            "Python": [sys.executable, str(HERE / "dice.py")],
            "PHP": ["php", str(HERE / "dice.php")],
            "JavaScript": ["node", str(HERE / "dice.cjs")],
        }
        for language, command in commands.items():
            print(
                f"Running {language} ({rolls:,} rolls, {workers} workers)", flush=True
            )
            if language == "Go":
                subprocess.run(
                    ["go", "build", "-o", str(go_binary), str(HERE / "dice.go")],
                    check=True,
                )
            started = perf_counter()
            process = subprocess.run(
                [*command, str(rolls), str(workers)],
                check=True,
                stdout=subprocess.PIPE,
                text=True,
            )
            elapsed = perf_counter() - started
            data = json.loads(process.stdout)
            add_statistics(data, rolls, elapsed)
            results["languages"][language] = data
            print(f"Finished {language} in {elapsed:.3f} s", flush=True)

        results["frequency_homogeneity_test"] = compare_frequencies(
            results["languages"]
        )
        (stage / "results.json").write_text(
            json.dumps(results, indent=2) + "\n", encoding="utf-8"
        )
        draw_charts(results, stage, plt)
        draw_comparison(results, stage, plt)
        for name in [
            "results.json",
            *(filename for _, _, filename in CHARTS),
            COMPARISON_CHART,
        ]:
            (stage / name).replace(output / name)


def positive_int(text):
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return value


def main():
    cpu_count = getattr(os, "process_cpu_count", os.cpu_count)
    parser = argparse.ArgumentParser(
        description="Run four dice simulations and save JSON and charts."
    )
    parser.add_argument(
        "rolls",
        nargs="?",
        type=positive_int,
        default=DEFAULT_ROLLS,
        help=f"rolls per language (default: {DEFAULT_ROLLS:,})",
    )
    parser.add_argument(
        "workers",
        nargs="?",
        type=positive_int,
        default=min(4, cpu_count() or 1),
        help="parallel workers per language (default: up to 4)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=HERE / "results",
        help="output folder (default: results beside the scripts)",
    )
    args = parser.parse_args()

    missing = [name for name in ("go", "php", "node") if shutil.which(name) is None]
    if missing:
        parser.exit(1, f"Missing commands: {', '.join(missing)}\n")
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError as error:
        parser.exit(
            1,
            f"Matplotlib could not be imported ({error}). Install it with:\n  {sys.executable} -m pip install matplotlib\n",
        )

    output = args.output.resolve()
    try:
        run_experiment(args.rolls, min(args.workers, args.rolls), output, plt)
    except (OSError, subprocess.CalledProcessError, json.JSONDecodeError) as error:
        parser.exit(1, f"Experiment failed: {error}\n")
    print(f"Saved results.json and four charts in {output}")


if __name__ == "__main__":
    main()
