import subprocess
import sys
import datetime

TITLE = "LDS Module"
OWNER = "P.S."
YEAR = datetime.datetime.now().year

DEPENDENCIES = [
    "pyserial>=3.5",
    "requests>=2.31.0",
    "python-dotenv>=1.0.1",
    "pysqlite3-binary>=0.5.2"
]

def run(cmd):
    try:
        subprocess.check_call(cmd)
    except:
        pass

def install(pkg):
    print(f"[~] {pkg}")
    run([sys.executable, "-m", "pip", "install", pkg])

def header():
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print("=" * 54)
    print(f"{TITLE}  |  ©{YEAR} {OWNER}")
    print(f"Init: {now}")
    print("=" * 54)
    print("Setting up environment...\n")

def main():
    header()
    for x in DEPENDENCIES:
        install(x)
    print("\nSetup complete.")

if __name__ == "__main__":
    main()
