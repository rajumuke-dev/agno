import asyncio
import os
import signal
import subprocess
from contextlib import suppress
from typing import Any, List, Optional

from agno.utils.log import log_debug, log_info, log_warning


def run_shell_command(args: List[str], tail: int = 100) -> str:
    log_info(f"Running shell command: {args}")

    import subprocess

    try:
        result = subprocess.run(args, capture_output=True, text=True)
        log_debug(f"Result: {result}")
        log_debug(f"Return code: {result.returncode}")
        if result.returncode != 0:
            return f"Error: {result.stderr}"

        # return only the last n lines of the output; tail=0 returns nothing
        # ([-0:] would return the whole output).
        return "\n".join(result.stdout.split("\n")[-tail:]) if tail > 0 else ""
    except Exception as e:
        log_warning(f"Failed to run shell command: {str(e)}")
        return f"Error: {e}"


def kill_process_group(process: Any) -> None:
    """Kill a process started with ``start_new_session=True`` and everything it started."""
    if hasattr(os, "killpg"):
        # EPERM: on macOS the group leader is already a zombie; the group is gone either way.
        with suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, signal.SIGKILL)
    else:
        with suppress(ProcessLookupError):
            process.kill()


async def akill_process_group(process: Any) -> None:
    """Async ``kill_process_group`` that also reaps the process."""
    kill_process_group(process)
    # A process that left the group can still hold the pipes, and Process.wait() waits for them.
    with suppress(asyncio.TimeoutError):
        await asyncio.wait_for(process.wait(), timeout=1)


def run_in_process_group(args: Any, timeout: Optional[float] = None, **kwargs: Any) -> "subprocess.CompletedProcess":
    """Like ``subprocess.run(args, capture_output=True, timeout=timeout)``, but on timeout or
    interrupt also kill the processes the command started, not only the command itself."""
    with subprocess.Popen(
        args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True, **kwargs
    ) as process:
        try:
            stdout, stderr = process.communicate(timeout=timeout)
        except BaseException:
            kill_process_group(process)
            process.wait()
            raise
        return subprocess.CompletedProcess(process.args, process.returncode, stdout, stderr)
