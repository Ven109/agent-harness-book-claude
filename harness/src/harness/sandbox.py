"""Run commands in a container that can reach only the workspace (Chapter 8)."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from .tools.base import Tool
from .tools.decorator import tool

OUTPUT_LIMIT = 4_000


# snippet: sandbox
@dataclass(frozen=True)
class Sandbox:
    """One throwaway Docker container per command."""

    workspace: Path
    image: str = "python:3.13-slim"
    timeout_seconds: int = 60

    def run(self, command: str) -> str:
        name = f"harness-{uuid4().hex[:12]}"
        workspace = self.workspace.resolve()
        owner = workspace.stat()
        docker = [
            "docker", "run", "--rm", "--name", name,
            "--network", "none",              # nothing can be sent anywhere
            "--read-only",                    # the system cannot be changed
            "--tmpfs", "/tmp:size=64m",
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            "--memory", "512m", "--pids-limit", "128",
            "--user", f"{owner.st_uid}:{owner.st_gid}",
            "--env", "PYTHONDONTWRITEBYTECODE=1",
            "--mount", f"type=bind,source={workspace},target=/work",
            "--workdir", "/work",
            self.image, "sh", "-c", command,
        ]
        try:
            done = subprocess.run(
                docker, capture_output=True, text=True, errors="replace",
                timeout=self.timeout_seconds,
            )
        except subprocess.TimeoutExpired:
            # Killing the client does not stop the container.
            subprocess.run(["docker", "kill", name], capture_output=True)
            return f"[stopped after {self.timeout_seconds} seconds]"
        output = (done.stdout + done.stderr).strip()
        if len(output) > OUTPUT_LIMIT:
            # The end of a log usually holds the error.
            output = f"[first {len(output) - OUTPUT_LIMIT} characters cut]\n" + output[-OUTPUT_LIMIT:]
        return f"{output}\n[exit code {done.returncode}]".strip()
# endsnippet


def shell_tool(sandbox: Sandbox) -> Tool:
    @tool(side_effects={"write"})
    def shell(command: str) -> str:
        """Run a shell command in the project folder.

        command: a shell command. There is no network, and only the project
                 folder can be changed.
        """
        return sandbox.run(command)

    return shell
