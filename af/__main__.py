"""CLI: python -m af [sync|renew|todo|status] [--dry-run] [--max N] [--renew-max N]

sync  = publicar en Fireload los archivos nuevos de Telegram (tope --max)
renew = revisar enlaces de Fireload y sustituir los muertos o caducados (tope --renew-max)
todo  = renew primero y luego sync
"""
import argparse
import asyncio
import sys

from .config import Config, load_env_file
from .pipeline import Runner
from .registry import Registry


def cmd_status(cfg):
    reg = Registry(cfg.registry_path)
    items = reg.items
    on_fl = sum(1 for it in items.values() if it.get("fireload"))
    print(f"Registro: {cfg.registry_path}")
    print(f"  archivos registrados: {len(items)} (en Fireload: {on_fl})")
    print(f"  carpetas de Fireload: {len(reg.folders)}")
    print(f"  saltados (demasiado grandes): {len(reg.skipped)}")


async def run(cmd, args):
    cfg = Config()
    if cmd == "status":
        cmd_status(cfg)
        return 0
    async with Runner(cfg=cfg, dry_run=args.dry_run) as r:
        rc = 0
        if cmd in ("renew", "todo"):
            res = await r.renew(limit=args.renew_max)
            print(f"renew: {res}")
            rc |= 1 if res["failed"] else 0
        if cmd in ("sync", "todo"):
            res = await r.publish(limit=args.max)
            print(f"sync: {res}")
            rc |= 1 if res["failed"] else 0
        return rc


def main(argv=None):
    load_env_file()
    p = argparse.ArgumentParser(prog="af")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("sync", "renew", "todo", "status"):
        sp = sub.add_parser(name)
        sp.add_argument("--dry-run", action="store_true")
        sp.add_argument("--max", type=int, default=None)
        sp.add_argument("--renew-max", type=int, default=None)
    args = p.parse_args(argv)
    return asyncio.run(run(args.cmd, args))


if __name__ == "__main__":
    sys.exit(main())
