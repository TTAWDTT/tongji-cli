import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

from tongji_cli.browser_session import PROFILE, open_session


def export(path):
    target = Path(path)
    if target.exists():
        raise ValueError("输出文件已存在，请换一个新文件名")
    os.umask(0o077)
    PROFILE.mkdir(parents=True, exist_ok=True, mode=0o700)
    with sync_playwright() as engine:
        context = open_session(engine, PROFILE)
        try:
            state = context.storage_state()
        finally:
            context.close()
    state.pop("origins", None)
    target.write_text(json.dumps(state, ensure_ascii=False))
    return {"status": "ok", "cookies": len(state["cookies"]), "path": str(target)}


def restore(path):
    state = json.loads(Path(path).read_text())
    cookies = state["cookies"]
    os.umask(0o077)
    PROFILE.mkdir(parents=True, exist_ok=True, mode=0o700)
    with sync_playwright() as engine:
        context = open_session(engine, PROFILE)
        try:
            context.add_cookies(cookies)
        finally:
            context.close()
    return {"status": "ok", "imported": len(cookies)}


def run(args):
    if args.operation == "export":
        return export(args.path)
    return restore(args.path)
