"""Reproduce Step 2 using the same classifier as POST /predict."""
import csv
from inbox import classify, MODEL
from train import train, dataset, ROOT, terms, LABELS

def compare():
    original = dataset("training.txt")
    expanded = original + dataset("additional.txt")
    baseline = train(original)
    if MODEL != train(expanded):
        raise SystemExit("Run train.py first to rebuild model.json.")
    with (ROOT / "general_test.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    seen = {tuple(terms(text)) for text, _ in expanded}
    results = []
    for row in rows:
        email = {k: row[k] for k in ("subject", "body")}
        key = tuple(terms(email["subject"] + " " + email["body"]))
        assert key not in seen, "Duplicate training or test example"
        seen.add(key)
        before, after = (classify(email, m) for m in (baseline, MODEL))
        results.append(dict(row, baseline=before["predicted"] or "Unclassified",
                            updated=after["predicted"] or "Unclassified",
                            review=after["needs_review"]))
    with (ROOT / "comparison.csv").open("w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)
    for group in ("en","id","mixed","all"):
        subset = [r for r in results if group in ("all",r["language"])]
        print(group, len(subset), "examples")
        for version in ("baseline","updated"):
            correct = sum(r[version] == r["urgency"] for r in subset)
            unknown = sum(r[version] == "Unclassified" for r in subset)
            print(f"  {version}: {correct} correct, {unknown} unclassified")
    print("Updated model by expected label")
    for label in LABELS:
        subset = [r for r in results if r["urgency"] == label]
        print(label, sum(r["updated"] == label for r in subset), "/", len(subset))
    print("Flagged for review:", sum(r["review"] for r in results))

if __name__ == "__main__":
    compare()
