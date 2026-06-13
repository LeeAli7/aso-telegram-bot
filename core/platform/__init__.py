from core.platform.factory import get_platform

platform = get_platform()

run_command = platform.run_command
open_file = platform.open_file
kill_process = platform.kill_process
make_archive = platform.make_archive
extract_archive = platform.extract_archive
get_shell = platform.get_shell
get_terminal_cmd = platform.get_terminal_cmd
get_python_cmd = platform.get_python_cmd

__all__ = [
    "platform",
    "run_command",
    "open_file",
    "kill_process",
    "make_archive",
    "extract_archive",
    "get_shell",
    "get_terminal_cmd",
    "get_python_cmd",
]
