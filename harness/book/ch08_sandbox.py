"""Chapter 8: a container that holds the project and nothing else. Needs Docker."""
import os
import tempfile

from harness.sandbox import Sandbox
from workshop import new_shop

shop = new_shop()
os.environ["SHOP_API_KEY"] = "sk-secret"            # a secret in our own process
private = tempfile.NamedTemporaryFile(suffix=".key")  # a file outside the project
box = Sandbox(shop, timeout_seconds=20)

ATTEMPTS = {
    "work on the project": "python -m unittest 2>&1 | tail -1",
    "write into the project": "echo ok > notes.txt && cat notes.txt",
    "change the system": "touch /usr/bin/evil",
    "read a file outside": f"test -e {private.name} && echo visible || echo not visible",
    "read our API key": "echo ${SHOP_API_KEY:-not visible}",
    "send data out": "python -c \"import urllib.request as u; u.urlopen('https://example.com')\" 2>&1 | tail -1",
}
for label, command in ATTEMPTS.items():
    print(f"{label}:\n  " + box.run(command).replace("\n", "\n  "))

print("run forever:\n  " + Sandbox(shop, timeout_seconds=3).run("sleep 1000"))
