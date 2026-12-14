"""Synthetic support tickets with distinct median and total bottlenecks."""
import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path


def generate_rows():
    base = datetime(2026, 1, 5, 8, tzinfo=timezone.utc)
    for index in range(80):
        events = [("Apertura", 0), ("Asignación", 0.25)]
        events += (
            [("Resolución", 4.25)] if index < 60
            else [("Escalamiento", 0.75), ("Resolución", 9.75)]
        )
        events.append(("Cierre", events[-1][1] + 0.25))
        for activity, hours in events:
            instant = base + timedelta(days=index // 4, hours=index % 4 + hours)
            yield {
                "case_id": f"SUP-{index + 1:04d}", "activity": activity,
                "timestamp": instant.isoformat().replace("+00:00", "Z"),
            }


def write_csv(path):
    with Path(path).open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=["case_id", "activity", "timestamp"])
        writer.writeheader()
        writer.writerows(generate_rows())


if __name__ == "__main__":
    write_csv(Path(__file__).with_name("demo_support.csv"))
