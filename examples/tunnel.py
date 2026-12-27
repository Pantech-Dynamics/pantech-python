"""Give a service on your own machine a public HTTPS address with Pantech Tunnel.

    export PANTECH_API_KEY=PAN_...
    python examples/tunnel.py myapp --port 3000 [--credential-file tunnel-credential.txt]

Why: the service gets a public URL without opening a port on your router or firewall; the
pantech-tunnel client connects out to Pantech and traffic comes back through that connection.

The credential's secret is shown only once: it is written to --credential-file (readable by you
alone), never printed. Tunnels are a preview, enabled per organization: until then this fails
with TUNNELS_NOT_ENABLED.
"""

from __future__ import annotations

import argparse
import os
import sys

import pantech


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("name", help="the tunnel's name: the public address is https://<name>.pfargotunnel.com")
    parser.add_argument("--port", type=int, default=3000, help="the local port your service listens on")
    parser.add_argument("--credential-file", default="tunnel-credential.txt", help="where to write the secret")
    args = parser.parse_args()

    with pantech.Pantech() as client:
        try:
            tunnel = next((t for t in client.tunnels.list_all() if t["name"] == args.name), None)
            if tunnel is None:
                tunnel = client.tunnels.create(name=args.name, description=f"Local port {args.port}")
            print(f"Tunnel {tunnel['name']}: {tunnel['url']} ({tunnel['status']})")

            # Sent once and never retried: the API never sends a secret twice.
            credential = client.tunnels.credentials.create(name=f"{args.name}-machine")
            secret = credential["secret"]
            if secret is None:
                print("No secret in the answer; create the credential again.", file=sys.stderr)
                return 1
            fd = os.open(args.credential_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(secret)
            print(f"Credential {credential['id']}: secret written to {args.credential_file}")

            # The secret goes in on standard input, never as an argument, so it
            # stays out of shell history and the process list.
            print("\nOn the machine that runs the service:")
            print(f"  pantech-tunnel login --credential - < {args.credential_file}")
            print(f"  pantech-tunnel http {args.port} --name {tunnel['name']}")

            summary = client.tunnels.get_summary()
            used = f"{summary['tunnels']} of {summary['max_tunnels']} tunnels"
            print(f"\nThis month: {used}, {summary['data_bytes']} bytes carried.")
        except pantech.APIError as err:
            if err.code == "TUNNELS_NOT_ENABLED":
                print(
                    "Pantech Tunnel is not enabled for your organization yet. Ask support to turn it on.",
                    file=sys.stderr,
                )
            elif err.code == "TUNNEL_NAME_TAKEN":
                print(f"The name {args.name} is taken. Choose another one.", file=sys.stderr)
            else:
                print(f"{err.status} {err.code}: {err.detail}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
