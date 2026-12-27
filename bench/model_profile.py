"""Fixed Codex comparison profile. The CLI spelling of the ChatGPT Pro effort is Ultra."""
import json
import os
from pathlib import Path
import shutil
import subprocess

MODEL="gpt-6.3-astra"
EFFORT="ultra"

def cli_path():
    located=shutil.which("codex")
    if located:
        return located
    resources=os.environ.get("CODEX_ELECTRON_RESOURCES_PATH")
    if resources:
        cli=Path(resources)/"codex.exe"
        if cli.is_absolute() and cli.is_file():
            return str(cli)
    raise RuntimeError("Codex CLI was not found. Install Codex or add codex to PATH.")

def cli_info(path):
    def local(*args):
        return subprocess.run([path,*args],check=True,capture_output=True,
                              timeout=25,encoding="utf-8").stdout
    version=local("--version").strip()
    if "--effort" not in local("exec","--help"):
        raise RuntimeError("Codex CLI is missing --effort. Update Codex.")
    return version

def configure(agent,executable=None):
    # Discard the original runner's default effort without changing its module globals.
    cmd=list(agent.command)
    if cmd.count("-m")!=1 or cmd[cmd.index("-m")+1]!=MODEL:
        raise ValueError("Unexpected model in upstream runner")
    slots=[i for i,x in enumerate(cmd) if x.startswith("model_reasoning_effort=")]
    if len(slots)!=1 or cmd[slots[0]-1]!="-c" or "--effort" in cmd:
        raise ValueError("Unexpected effort setting in upstream runner")
    idx=slots[0]
    cmd[idx-1:idx+1]=["--effort",EFFORT]
    # Same single-policy restrictions for every condition.
    cmd.extend(["--no-subagents","--disable","multi_agent_v2"])
    if executable is not None:
        cmd[0]=executable
    agent.command=cmd
    return {"model":cmd[cmd.index("-m")+1],"effort":cmd[cmd.index("--effort")+1]}

def preflight():
    """Read only CLI help and its local model list. No model or authentication request."""
    path=cli_path()
    version=cli_info(path)
    cache=Path(os.environ.get("CODEX_HOME",Path.home()/".codex"))/"models_cache.json"
    if cache.is_file():
        catalog=json.loads(cache.read_text(encoding="utf-8-sig"))
        source="local cache"
    else:
        catalog=json.loads(subprocess.check_output(
            [path,"debug","models","--bundled"],encoding="utf-8",timeout=25))
        source="bundled catalog"
    if not any(m.get("slug")==MODEL and any(level.get("effort")==EFFORT
               for level in m.get("supported_reasoning_levels",[])) for m in catalog["models"]):
        raise RuntimeError("The local catalog does not list 6.3 Astra at Ultra. Check access.")
    print(version,MODEL,EFFORT,source,"(offline only, no server verification)")
