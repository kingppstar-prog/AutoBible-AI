from pathlib import Path
from getpass import getpass

env_file = Path("backend/.env")
env_file.parent.mkdir(parents=True, exist_ok=True)

values = {
    "AUTOBIBLE_AI_BASE_URL": "https://api.groq.com/openai/v1",
    "AUTOBIBLE_AI_MODEL": "openai/gpt-oss-20b",
}

key = getpass("Paste your Groq API key (hidden): ").strip()

if not key:
    raise SystemExit("No API key entered. Nothing changed.")

values["AUTOBIBLE_AI_API_KEY"] = key

existing = {}
if env_file.exists():
    for line in env_file.read_text().splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            existing[k.strip()] = v

existing.update(values)

env_file.write_text(
    "\n".join(f"{k}={v}" for k, v in existing.items()) + "\n"
)

print("\nGroq configuration saved securely in backend/.env")
print("Your API key was not displayed.")
