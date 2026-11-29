import argparse
import os
import subprocess
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(
        description="Create a synthetic CodeTrace demo without commits"
    )
    parser.add_argument("directory", type=Path)
    parser.add_argument(
        "--review",
        action="store_true",
        help="Include a newly introduced bare except/pass warning",
    )
    args = parser.parse_args()
    target = args.directory.resolve()
    if target.exists():
        parser.error("Choose a directory that does not exist.")
    target.mkdir(parents=True)
    environment = {
        key: value for key, value in os.environ.items() if not key.startswith("GIT_")
    }
    subprocess.run(["git", "init", "-q", str(target)], check=True, env=environment)
    source = target / "orders.py"
    source.write_text("def total(price, quantity):\n    return price * quantity\n")
    subprocess.run(
        ["git", "-C", str(target), "add", "orders.py"], check=True, env=environment
    )
    source.write_text(
        "def total(price, quantity, discount=0):\n    return price * quantity - discount\n"
    )
    (target / "new helper.py").write_text(
        "def display_total(value):\n    return f'Total: {value}'\n"
    )
    if args.review:
        review = target / "quantities.py"
        review.write_text("def quantity(value):\n    return int(value)\n")
        subprocess.run(
            ["git", "-C", str(target), "add", "quantities.py"],
            check=True,
            env=environment,
        )
        review.write_text(
            "def quantity(value):\n    try:\n        return int(value)\n    except:\n        pass\n"
        )
    print(f"Demo repository: {target}")
    print("Staged: orders.py has the original two-argument function.")
    print("Unstaged: orders.py adds a discount argument.")
    print(
        "Untracked: new helper.py is listed separately and inspected only when selected."
    )
    if args.review:
        print(
            "Review: unstaged quantities.py introduces PY001 at after-side lines 4-5."
        )


if __name__ == "__main__":
    main()
