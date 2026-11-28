import argparse
import subprocess
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="Create a Stage 1 change-inspection demo without commits")
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    target = args.directory.resolve()
    if target.exists():
        parser.error("Choose a directory that does not exist.")
    target.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(target)], check=True)
    source = target / "orders.py"
    source.write_text("def total(price, quantity):\n    return price * quantity\n")
    subprocess.run(["git", "-C", str(target), "add", "orders.py"], check=True)
    source.write_text("def total(price, quantity, discount=0):\n    return price * quantity - discount\n")
    (target / "new helper.py").write_text("def display_total(value):\n    return f'Total: {value}'\n")
    print(f"Demo repository: {target}")
    print("Staged: orders.py has the original two-argument function.")
    print("Unstaged: orders.py adds a discount argument.")
    print("Untracked: new helper.py is listed separately and inspected only when selected.")


if __name__ == "__main__":
    main()
