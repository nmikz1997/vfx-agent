"""Check the roadmap links, unique IDs, prerequisites and cycles."""

import re
from collections import Counter
from graphlib import TopologicalSorter
from pathlib import Path


def check(folder):
    index = (folder / "README.md").read_text()
    for target in re.findall(r"\]\(([^)]+\.md)\)", index):
        if not (folder / target).is_file():
            raise ValueError("Broken link " + target)
    counts = Counter(
        key
        for path in folder.glob("*.md")
        for key in re.findall(r"^- \[[ xX]\] \*\*([A-Z]+\d+) ", path.read_text(), re.M)
    )
    if len(counts) != 40 or any(n != 1 for n in counts.values()):
        raise ValueError("Expected 40 unique tasks")
    dependencies = {}
    for row in index.split("```text\n", 1)[1].split("```", 1)[0].strip().splitlines():
        items = row.split(" -> ")
        for origin, task in zip(items[:-1], items[1:], strict=True):
            if task in dependencies:
                raise ValueError("Duplicate prerequisite declaration " + task)
            dependencies[task] = origin.split("+")
    if set(dependencies) != set(counts) or set(
        TopologicalSorter(dependencies).static_order()
    ) != set(counts) | {"BASE"}:
        raise ValueError("Unknown roadmap task")


if __name__ == "__main__":
    check(Path(__file__).resolve().parents[1] / "plan")
