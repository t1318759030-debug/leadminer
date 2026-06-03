"""
沙盒执行模块
安全运行外部命令和爬虫工具

安全策略：
- 命令白名单：只允许明确列出的安全命令
- 路径限制：文件操作仅限工作目录内
- 超时控制
- 输出大小限制
"""

import asyncio
import os
import re
import tempfile
from pathlib import Path
from typing import Optional
from loguru import logger

ALLOWED_COMMANDS = [
    "curl", "wget", "ping", "nslookup", "dig", "whois",
    "python", "python3", "node", "ruby", "perl",
    "echo", "head", "tail", "wc", "sort", "uniq",
    "grep", "find", "ls", "stat", "file",
    "date", "cal", "uptime", "hostname",
    "pip", "pip3", "npm", "yarn",
    "type",
]

BLOCKED_PATTERNS = [
    r";\s*rm\b", r"&&\s*rm\b", r"\|\s*rm\b",
    r";\s*mkfs\b", r";\s*dd\b", r";\s*chmod\b",
    r"\$\(", r"`", r"/dev/sd", r"/dev/null",
    r"fork\s*bomb", r":\(\)\{",
    r">\s*/etc/", r">\s*~/.ssh",
    r"nc\s+-", r"ncat\s+-", r"socat\s+",
    r"bash\s+-i", r"sh\s+-i", r"/bin/(ba)?sh\s+-i",
    r"crontab", r"at\s+",
]

DEFAULT_TIMEOUT = 60
MAX_TIMEOUT = 300
MAX_OUTPUT_SIZE = 10 * 1024 * 1024

SANDBOX_WORK_DIR = Path(tempfile.gettempdir()) / "leadminer_sandbox"


class SandboxError(Exception):
    """沙盒执行错误"""
    pass


def _validate_command(command: str) -> None:
    """验证命令是否安全（白名单 + 黑名单双重检查）"""
    cmd_stripped = command.strip()
    if not cmd_stripped:
        raise SandboxError("空命令")

    base_cmd = cmd_stripped.split()[0] if cmd_stripped else ""
    base_name = Path(base_cmd).name

    if base_name not in ALLOWED_COMMANDS:
        raise SandboxError(f"命令不在白名单中: {base_name}（允许的命令: {', '.join(sorted(ALLOWED_COMMANDS))}）")

    cmd_lower = command.lower()
    for pattern in BLOCKED_PATTERNS:
        if re.search(pattern, cmd_lower):
            raise SandboxError(f"命令包含危险模式: {pattern}")


def _validate_path(path: str, must_exist: bool = True) -> Path:
    """验证路径是否在允许的工作目录内"""
    p = Path(path).resolve()
    work_dir = SANDBOX_WORK_DIR.resolve()

    try:
        p.relative_to(work_dir)
    except ValueError:
        if must_exist or not str(p).startswith(str(work_dir)):
            raise SandboxError(f"路径超出沙盒工作目录: {p}（允许目录: {work_dir}）")

    if must_exist and not p.exists():
        raise FileNotFoundError(f"文件不存在: {path}")

    return p


async def run_command(
    command: str,
    cwd: Optional[str] = None,
    timeout: int = DEFAULT_TIMEOUT,
    env: Optional[dict] = None,
) -> dict:
    """
    在沙盒中执行命令

    Args:
        command: 要执行的命令
        cwd: 工作目录（默认使用沙盒临时目录）
        timeout: 超时时间（秒）
        env: 环境变量

    Returns:
        dict: {"stdout": str, "stderr": str, "returncode": int}
    """
    _validate_command(command)

    if timeout > MAX_TIMEOUT:
        timeout = MAX_TIMEOUT

    SANDBOX_WORK_DIR.mkdir(parents=True, exist_ok=True)
    work_dir = cwd or str(SANDBOX_WORK_DIR)
    os.makedirs(work_dir, exist_ok=True)

    logger.info(f"沙盒执行: {command[:100]}{'...' if len(command) > 100 else ''}, cwd={work_dir}, timeout={timeout}s")

    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)

    try:
        proc = await asyncio.create_subprocess_shell(
            command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=work_dir,
            env=merged_env,
        )

        try:
            stdout_bytes, stderr_bytes = await asyncio.wait_for(
                proc.communicate(), timeout=timeout
            )
        except asyncio.TimeoutError:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            raise SandboxError(f"命令执行超时: {timeout}s")

        if len(stdout_bytes) > MAX_OUTPUT_SIZE:
            stdout_bytes = stdout_bytes[:MAX_OUTPUT_SIZE]
            stderr_bytes = b"[Output truncated: exceeded 10MB limit]\n" + stderr_bytes

        return {
            "stdout": stdout_bytes.decode("utf-8", errors="replace"),
            "stderr": stderr_bytes.decode("utf-8", errors="replace"),
            "returncode": proc.returncode or 0,
        }

    except SandboxError:
        raise
    except Exception as e:
        raise SandboxError(f"沙盒执行异常: {e}")


async def read_file(path: str, max_size: int = MAX_OUTPUT_SIZE) -> str:
    """安全读取文件（仅限沙盒工作目录内）"""
    p = _validate_path(path, must_exist=True)
    if p.stat().st_size > max_size:
        raise SandboxError(f"文件过大: {p.stat().st_size} bytes > {max_size}")
    return p.read_text(encoding="utf-8", errors="replace")


async def write_file(path: str, content: str) -> str:
    """安全写入文件（仅限沙盒工作目录内）"""
    SANDBOX_WORK_DIR.mkdir(parents=True, exist_ok=True)
    p = _validate_path(path, must_exist=False)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return str(p)
