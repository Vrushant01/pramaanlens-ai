"""CLI script for bootstrapping Administrator or Isolated Demo accounts (no hardcoded production secrets)."""
from __future__ import annotations

import argparse
import getpass
import os
import secrets
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings  # noqa: E402
from app.database import count_users, init_db  # noqa: E402
from app.modules.auth.service import (  # noqa: E402
    bootstrap_accounts_from_env,
    bootstrap_first_admin,
    deactivate_public_demo_account,
    ensure_public_demo_account,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Bootstrap PramaanLens AI user accounts cleanly.")
    parser.add_argument("--admin", action="store_true", help="Create initial Administrator in standard DB.")
    parser.add_argument("--demo", action="store_true", help="Initialize isolated demo accounts (requires VERIDOC_DEMO_MODE=1).")
    parser.add_argument("--public-demo", action="store_true", help="Create/reactivate the restricted public demo visitor account (requires VERIDOC_PUBLIC_DEMO_ENABLED=1).")
    parser.add_argument("--deactivate-public-demo", action="store_true", help="Deactivate the public demo visitor account and revoke its sessions.")
    parser.add_argument("--username", default="admin", help="Initial administrator username (default: admin).")
    parser.add_argument("--full-name", default="System Administrator", help="Initial administrator display name.")
    parser.add_argument("--password", default="", help="Initial administrator password (min 10 chars, letters + digit/symbol).")
    args = parser.parse_args()

    settings = get_settings()
    init_db()

    if args.demo:
        if not settings.DEMO_MODE:
            print("ERROR: --demo requires VERIDOC_DEMO_MODE=1 on an isolated demo database.", file=sys.stderr)
            return 1
        # Generate random ephemeral demo passwords if not explicitly provided via env
        generated: dict[str, str] = {}
        for env_key, uname in (
            ("PRAMAAN_DEMO_ADMIN_PASS", "demo_admin"),
            ("PRAMAAN_DEMO_OFFICER_PASS", "demo_officer"),
            ("PRAMAAN_DEMO_REVIEWER_PASS", "demo_reviewer"),
        ):
            if not os.getenv(env_key):
                pw = f"Demo-{secrets.token_urlsafe(8)}9!"
                os.environ[env_key] = pw
                generated[uname] = pw
            else:
                generated[uname] = os.environ[env_key]

        before = count_users()
        bootstrap_accounts_from_env()
        after = count_users()
        if after > before:
            print("Bootstrapped isolated demo accounts:")
            for uname, pw in generated.items():
                print(f"  {uname} : {pw}")
        else:
            print(f"Isolated demo accounts already initialized ({after} users in demo DB).")
        return 0

    if args.admin:
        if settings.DEMO_MODE:
            print("ERROR: --admin standard bootstrap cannot run inside VERIDOC_DEMO_MODE=1.", file=sys.stderr)
            return 1
        if count_users() > 0:
            print("Administrator bootstrap already completed (users table is non-empty).")
            return 0
        pw = args.password or getpass.getpass("Enter initial administrator password (min 10 chars, letters + digit/symbol): ")
        created = bootstrap_first_admin(args.username, args.full_name, pw, from_web=False)
        print(f"Created initial administrator '{created['username']}' ({created['id']}).")
        return 0

    if args.public_demo:
        if settings.DEMO_MODE:
            print("ERROR: --public-demo cannot run inside VERIDOC_DEMO_MODE=1.", file=sys.stderr)
            return 1
        if not settings.PUBLIC_DEMO_ENABLED:
            print(
                "ERROR: Set VERIDOC_PUBLIC_DEMO_ENABLED=1 before provisioning or reactivating the public demo visitor.",
                file=sys.stderr,
            )
            return 1
        if count_users() == 0:
            print("ERROR: Bootstrap the primary administrator first before adding the public demo visitor.", file=sys.stderr)
            return 1
        demo_user = ensure_public_demo_account()
        print(f"Public demo visitor ready: '{demo_user['username']}' ({demo_user['id']}, role={demo_user['role']}).")
        return 0

    if args.deactivate_public_demo:
        deactivated = deactivate_public_demo_account()
        if deactivated:
            print(f"Deactivated public demo visitor '{deactivated['username']}' ({deactivated['id']}) and revoked sessions.")
        else:
            print("Public demo visitor account not present; nothing to deactivate.")
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
