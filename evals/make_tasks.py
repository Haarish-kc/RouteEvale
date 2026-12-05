from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.tools import KB


def build_tasks() -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []

    # 10 calc tasks (required tool: calculator)
    calc_specs = [
        ("What is 17 * 23?", 17 * 23),
        ("What is (125 + 75) / 4?", (125 + 75) / 4),
        ("What is 15% of 840?", 0.15 * 840),
        ("What is 90 / 4?", 90 / 4),
        ("What is 2 to the power of 10?", 2**10),
        ("What is 456 - 189?", 456 - 189),
        ("What is 38 * 14 + 22?", 38 * 14 + 22),
        ("What is 1024 // 15?", 1024 // 15),
        ("What is 97 % 12?", 97 % 12),
        ("What is (64 * 12) - 108?", (64 * 12) - 108),
    ]
    for idx, (prompt, expected) in enumerate(calc_specs, start=1):
        tasks.append(
            {
                "id": f"calc_{idx:02d}",
                "kind": "calc",
                "task": prompt,
                "expected": expected,
                "required_tools": ["calculator"],
                "min_steps": 2,
            }
        )

    # 8 lookup tasks (required tool: lookup)
    lookup_specs = [
        ("What is the price of a widget?", KB["price_widget"]),
        ("What is the price of a gadget?", KB["price_gadget"]),
        ("How many widgets do we have in stock?", KB["stock_widget"]),
        ("How many gadgets do we have in stock?", KB["stock_gadget"]),
        ("How many engineers do we have?", KB["employees_eng"]),
        ("How many sales employees do we have?", KB["employees_sales"]),
        ("What is the salary of an engineer?", KB["salary_eng"]),
        ("What is our shipping fee?", KB["shipping_fee"]),
    ]
    for idx, (prompt, expected) in enumerate(lookup_specs, start=1):
        tasks.append(
            {
                "id": f"lookup_{idx:02d}",
                "kind": "lookup",
                "task": prompt,
                "expected": expected,
                "required_tools": ["lookup"],
                "min_steps": 2,
            }
        )

    # 12 multi-step tasks (required tools: lookup and calculator)
    multi_specs = [
        ("What do 12 widgets cost in total?", 12 * KB["price_widget"], 1),
        ("What do 5 gadgets and 3 widgets cost together?", 5 * KB["price_gadget"] + 3 * KB["price_widget"], 2),
        ("What is the monthly payroll of the engineering team?", KB["employees_eng"] * KB["salary_eng"], 1),
        ("What do 10 gadgets cost after adding the tax rate?", 10 * KB["price_gadget"] * (1 + KB["tax_rate_percent"] / 100), 2),
        ("What do 4 widgets cost including the shipping fee?", 4 * KB["price_widget"] + KB["shipping_fee"], 2),
        (
            "What is the combined monthly payroll of engineering and sales?",
            KB["employees_eng"] * KB["salary_eng"] + KB["employees_sales"] * KB["salary_sales"],
            4,
        ),
        (
            "What is the total value of all widgets and gadgets in stock?",
            KB["stock_widget"] * KB["price_widget"] + KB["stock_gadget"] * KB["price_gadget"],
            4,
        ),
        ("What is the monthly payroll of the sales team?", KB["employees_sales"] * KB["salary_sales"], 1),
        ("What do 8 gadgets cost including the shipping fee?", 8 * KB["price_gadget"] + KB["shipping_fee"], 2),
        (
            "If we sell half of our widgets in stock, how much revenue is that?",
            (KB["stock_widget"] / 2) * KB["price_widget"],
            2,
        ),
        (
            "What do 6 widgets cost after adding the tax rate?",
            6 * KB["price_widget"] * (1 + KB["tax_rate_percent"] / 100),
            2,
        ),
        (
            "How many total employees work in engineering and sales?",
            KB["employees_eng"] + KB["employees_sales"],
            2,
        ),
    ]
    for idx, (prompt, expected, num_lookups) in enumerate(multi_specs, start=1):
        tasks.append(
            {
                "id": f"multi_{idx:02d}",
                "kind": "multi_step",
                "task": prompt,
                "expected": expected,
                "required_tools": ["lookup", "calculator"],
                "min_steps": num_lookups + 1 + 1,
            }
        )

    return tasks


def main() -> None:
    out_path = Path(__file__).parent / "tasks.jsonl"
    tasks = build_tasks()
    with out_path.open("w", encoding="utf-8") as f:
        for task in tasks:
            f.write(json.dumps(task) + "\n")
    print(f"Wrote {len(tasks)} tasks to {out_path}")


if __name__ == "__main__":
    main()
