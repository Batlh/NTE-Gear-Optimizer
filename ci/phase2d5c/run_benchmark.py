"""One hosted Windows job; alternating fresh processes, no result discarded."""

from pathlib import Path
import hashlib, json, os, statistics, subprocess, sys, zipfile

assert os.environ.get("GITHUB_ACTIONS") == "true" and sys.platform == "win32"
ROOT = Path.cwd()
OUT = ROOT / "build/d5c_benchmark"
OUT.mkdir(parents=True, exist_ok=False)
DRIVER = ROOT / "ci/phase2d5c/benchmark_windows.py"
refs = [
    (
        "2D4",
        "cf8fd552f448065930a90f0d54d99ca1c31d2cb9",
        "32CAFF8316B2C0E89975DEFB5F3654B805A921A07C3CF6ACC49EE54C526A41FE",
    ),
    (
        "2D5B",
        "93e1dde4537e00d4820287dde07ac813a3c4f234",
        "B84A1E4BBC3CFAB6CD702C74CFCA8BB990475A4888D411B4A1CA12E8837D0130",
    ),
]
roots = {}
baseline_files = json.loads((ROOT / "ci/phase2d5c/BASELINE_FILES.json").read_bytes())
for label, ref, expected in refs:
    raw = subprocess.check_output(["git", "archive", "--format=zip", ref])
    p = OUT / label
    p.mkdir()
    z = OUT / (label + ".zip")
    z.write_bytes(raw)
    with zipfile.ZipFile(z) as archive:
        actual = {
            name: hashlib.sha256(archive.read(name)).hexdigest().upper()
            for name in archive.namelist()
            if not name.endswith("/")
        }
        bound = baseline_files[label]
        assert bound["frozen_archive_sha256"] == expected
        differences = [
            name
            for name in sorted(set(actual) | set(bound["files"]))
            if actual.get(name) != bound["files"].get(name)
        ]
        proof = {
            "commit": ref,
            "actual_archive_sha256": hashlib.sha256(raw).hexdigest().upper(),
            "frozen_archive_sha256": expected,
            "container_equal": hashlib.sha256(raw).hexdigest().upper() == expected,
            "source_files_equal": not differences,
            "files": len(actual),
            "differences": differences,
            "git_version": subprocess.check_output(["git", "--version"])
            .decode()
            .strip(),
        }
        (OUT / (label + "_SOURCE_BINDING.json")).write_text(
            json.dumps(proof, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
        assert not differences, proof
        archive.extractall(p)
    roots[label] = p
roots["CURRENT"] = ROOT
fixtures = OUT / "fixtures"
subprocess.run(
    [
        sys.executable,
        str(ROOT / "ci/phase2d5c/fixtures.py"),
        str(roots["2D4"]),
        str(fixtures),
    ],
    check=True,
)
results = []


def run(label, round_index, mode):
    dest = OUT / f"{label}_{round_index}_{mode}"
    env = dict(os.environ, KIVY_GL_BACKEND="angle_sdl2", KIVY_NO_ARGS="1")
    p = subprocess.run(
        [
            sys.executable,
            str(DRIVER),
            str(roots[label]),
            str(dest),
            str(fixtures),
            mode,
        ],
        cwd=roots[label],
        env=env,
        timeout=900,
    )
    result = {
        "label": label,
        "process": round_index,
        "mode": mode,
        "returncode": p.returncode,
        "file": str(dest.relative_to(OUT) / "result.json"),
    }
    if (dest / "result.json").exists():
        result["result"] = json.loads((dest / "result.json").read_bytes())
    results.append(result)
    (OUT / "RUNS.json").write_text(
        json.dumps(results, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    assert p.returncode == 0, {k: v for k, v in result.items() if k != "result"}


pixels_only = "--pixels-only" in sys.argv
for i in range(0 if pixels_only else 3):
    order = ["2D4", "2D5B", "CURRENT"]
    order = order[i:] + order[:i]
    for label in order:
        run(label, i, "timed")
for label in roots:
    run(label, 0, "pixels")

if pixels_only:
    sys.exit(0)  # Diagnostic subset; never a complete benchmark PASS.


def medians(label):
    grouped = {}
    for proc in results:
        if proc["label"] != label or proc["mode"] != "timed":
            continue
        per = {}
        for row in proc["result"]["samples"]:
            if row["warmup"]:
                continue
            key = (row["group"], row["position"], row["action"])
            per.setdefault(key, []).append(row["total_ms"])
        for key, values in per.items():
            grouped.setdefault(key, []).append(statistics.median(values))
    return grouped


baseline = medians("2D4")
for i in range(3, 9):
    if max((max(v) - min(v)) / statistics.median(v) for v in baseline.values()) <= 0.1:
        break
    order = ["2D4", "2D5B", "CURRENT"]
    order = order[i % 3 :] + order[: i % 3]
    for label in order:
        run(label, i, "timed")
    baseline = medians("2D4")
baseline_stable = all(
    (max(v) - min(v)) / statistics.median(v) <= 0.1 for v in baseline.values()
)
summary = []
for label in roots:
    for key, values in medians(label).items():
        ref = statistics.median(baseline[key])
        ratio = statistics.median(values) / ref
        summary.append(
            {
                "label": label,
                "group": key[0],
                "position": key[1],
                "action": key[2],
                "process_medians_ms": values,
                "median_ms": statistics.median(values),
                "max_process_median_ms": max(values),
                "spread_fraction": (max(values) - min(values))
                / statistics.median(values),
                "ratio_to_2D4": ratio,
                "target": 1.1,
                "status": "OPEN_BASELINE_UNSTABLE"
                if not baseline_stable
                else "PASS"
                if ratio <= 1.1
                else "OPEN",
                "sample_max_ms": max(
                    row["total_ms"]
                    for proc in results
                    if proc["label"] == label and proc["mode"] == "timed"
                    for row in proc["result"]["samples"]
                    if not row["warmup"]
                    and (row["group"], row["position"], row["action"]) == key
                ),
            }
        )
(OUT / "SUMMARY.json").write_text(
    json.dumps(
        {
            "scope": "Presented-window frame proxy, never physical display latency",
            "summary": summary,
            "baseline_stable": all(
                (max(v) - min(v)) / statistics.median(v) <= 0.1
                for v in baseline.values()
            ),
            "no_runs_discarded": True,
        },
        indent=2,
    )
    + "\n",
    encoding="utf-8",
    newline="\n",
)
