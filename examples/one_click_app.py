"""Launch an instance with a one-click app and store its admin password the one time it is shown.

    export PANTECH_API_KEY=PAN_...
    python examples/one_click_app.py wordpress blog-1 sshk_... owner@example.com [--password-file app-password.txt]

The password is returned once and deleted as it is returned: it is written to --password-file
(readable by you alone), never printed. Change it inside the app afterwards. An AI app's key
cannot read it.
"""

from __future__ import annotations

import argparse
import os
import sys

import pantech


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("app", help="an app slug from client.catalog.list_apps(), e.g. wordpress")
    parser.add_argument("name", help="the instance's name")
    parser.add_argument("ssh_key_id", help="one of your SSH keys, sshk_...")
    parser.add_argument("admin_email", help="the app administrator's email address")
    parser.add_argument("--password-file", default="app-password.txt", help="where to write the admin login")
    args = parser.parse_args()

    with pantech.Pantech() as client:
        try:
            app = client.catalog.get_app(args.app)
            print(f"{app['name']}: needs at least the {app['min_plan_slug']} plan")

            order = client.instances.create(
                name=args.name,
                plan_slug=app["min_plan_slug"],
                ssh_key_id=args.ssh_key_id,
                app_slug=app["slug"],
                app_settings={"admin_email": args.admin_email} if app["admin_email_required"] else {},
            )
            done = client.instances.wait_for_order(order["order_id"])
            instance_id = done["instance_id"]
            if instance_id is None:
                print("The order finished without an instance.", file=sys.stderr)
                return 1

            installed = client.instances.app.get(instance_id)
            print(f"Installing (about {installed['install_minutes']} minutes); it will answer at {installed['url']}")

            if installed["password_available"]:
                creds = client.instances.app.reveal_credentials(instance_id)
                fd = os.open(args.password_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    f.write(f"{creds['username']}\n{creds['password']}\n")
                print(f"Admin login written to {args.password_file}. Change the password in the app.")
            elif installed["admin_mode"] == "first_visitor":
                print("Open the admin page now and create your account; it answers only your address.")
                print(f'Then open it to everyone: client.instances.app.open_admin("{instance_id}")')
        except pantech.ValidationError as err:
            for field in err.errors:
                print(f"{field['field']} {field['code']}: {field['message']}", file=sys.stderr)
            return 1
        except pantech.APIError as err:
            print(f"{err.status} {err.code}: {err.detail}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
