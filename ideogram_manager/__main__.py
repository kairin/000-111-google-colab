"""Start the local control plane or the separate offline-capable worker."""

import argparse
import json
import secrets
from pathlib import Path
from threading import Event

from .storage import atomic_write, private_root, safe_child


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("serve", "worker", "once", "rehearse"))
    parser.add_argument(
        "--root", type=Path, default=Path.home() / ".local/share/ideogram-manager"
    )
    args = parser.parse_args()
    root = private_root(args.root)
    if args.command == "rehearse":
        from .terminal import rehearse

        print(json.dumps(rehearse(root, full=True), sort_keys=True))
        return
    registry = safe_child(root, "inputs.json")
    registrations = json.loads(registry.read_text()) if registry.exists() else {}
    if args.command == "serve":
        import uvicorn

        from .api import create_app

        token = secrets.token_urlsafe(32)
        atomic_write(root / "manager.token", token.encode())
        print(f"Local login token saved in {root / 'manager.token'}", flush=True)
        app = create_app(
            root,
            token,
            input_sets=sorted({"fixture-a", *registrations}),
            registrations=registrations,
        )
        uvicorn.run(
            app, host="127.0.0.1", port=8765, proxy_headers=False, access_log=False
        )
    else:
        from .adapters.rclone import Rclone
        from .journal import Journal
        from .local import local_handlers
        from .profiles import private_binding
        from .recovery import Recovery
        from .worker import Worker, rehearsal_handler

        journal = Journal(root / "manager.sqlite")
        identity = private_binding(root)
        recovery = None
        if identity:
            binding, remote = identity
            recovery = Recovery(journal, Rclone(remote, workspace=root, binding=binding))
        handlers = dict(local_handlers(root, registrations), rehearse=rehearsal_handler)
        worker = Worker(journal, handlers, recovery=recovery)
        if args.command == "once":
            worker.run_once()
        else:
            try:
                worker.serve(Event())
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
