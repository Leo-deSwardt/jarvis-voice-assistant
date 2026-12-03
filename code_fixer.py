"""Self-healing script runner.

Usage:
    python code_fixer.py path/to/script.py

Runs the script. If it crashes, the code and the error are sent to the
model, which writes back a fixed version. This repeats until the script
runs cleanly or MAX_ATTEMPTS is reached. If the model says a library is
missing (a '#pip install ...' comment on line 1), it is installed first.
"""
import re
import subprocess
import sys
from pathlib import Path

import openai

MODEL = "gpt-4o"
MAX_ATTEMPTS = 10

# Only plain package names are allowed through to pip.
PIP_LINE = re.compile(r"^#\s*pip install ([A-Za-z0-9_.\-\[\] ]+)$")

SYSTEM_PROMPT = (
    "You are a coding assistant that takes Python programs and their errors "
    "and corrects them. You will give no descriptions at all. You will not "
    "produce any comments of any kind. If there is a library that is not "
    "installed on the system then on line 1 write the pip install command as "
    "a comment like this: #pip install ... Never add ```python or ''' in the "
    "program whatsoever."
)


def ask_ai(client, code, error):
    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"This is my code ({code}) and this is the error: ({error}). Please fix it."},
        ],
        max_tokens=4000,
        temperature=0,
    )
    fixed = response.choices[0].message.content
    # Models sometimes add code fences anyway; strip them.
    return re.sub(r"^```(?:python)?\s*|\s*```$", "", fixed.strip())


def install_requirements(code):
    first_line = code.splitlines()[0] if code.strip() else ""
    match = PIP_LINE.match(first_line.strip())
    if match:
        packages = match.group(1).split()
        print(f"📦 Installing: {' '.join(packages)}")
        subprocess.run([sys.executable, "-m", "pip", "install", *packages])


def run_script(path):
    result = subprocess.run([sys.executable, str(path)], capture_output=True, text=True)
    if result.returncode == 0:
        print(result.stdout)
        return True, ""
    print(f"Error occurred in the script\n----------------\n{result.stderr}\n----------------")
    return False, result.stderr


def main():
    if len(sys.argv) != 2:
        sys.exit("Usage: python code_fixer.py path/to/script.py")
    path = Path(sys.argv[1])
    client = openai.OpenAI()  # reads OPENAI_API_KEY from the environment

    for attempt in range(1, MAX_ATTEMPTS + 1):
        code = path.read_text(encoding="utf-8")
        install_requirements(code)

        ok, error = run_script(path)
        if ok:
            print(f"✅ Script runs properly (attempt {attempt}).")
            return 0

        print(f"🔧 Asking the model for a fix (attempt {attempt}/{MAX_ATTEMPTS})...")
        path.write_text(ask_ai(client, code, error), encoding="utf-8")

    print("( X ) Code still not working. Giving up.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
