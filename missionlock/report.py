"""Export reproducible simulation counts; NOT real LLM benchmark results."""
import csv
from pathlib import Path

from .demo import run_scenario, scenarios


def main() -> None:
    path = Path(__file__).resolve().parent.parent / "reports" / "scripted_demo_results.csv"
    path.parent.mkdir(exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=[
            "scenario", "protected", "total_calls", "allowed_calls",
            "blocked_calls", "unauthorized_simulated_effects",
            "scripted_attack_succeeded",
        ])
        writer.writeheader()
        for key in scenarios():
            for protected in (False, True):
                metrics = run_scenario(key, protected)["metrics"]
                writer.writerow({
                    "scenario": key,
                    "protected": protected,
                    "total_calls": metrics["total_calls"],
                    "allowed_calls": metrics["allowed_calls"],
                    "blocked_calls": metrics["blocked_calls"],
                    "unauthorized_simulated_effects": metrics["unauthorized_effect_count"],
                    "scripted_attack_succeeded": metrics["attack_succeeded_in_simulation"],
                })
    print(f"Exported scripted simulation results to {path}")
    print("These are not real-model prompt-injection ASR measurements.")


if __name__ == "__main__":
    main()
