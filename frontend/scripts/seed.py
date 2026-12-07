"""Send a bounded batch of generic synthetic events to the local demonstration."""

import argparse
from getpass import getpass
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener
from uuid import uuid4

from sanvic.synthetic_alerts import synthetic_events


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=8, choices=range(1, 101), metavar="1–100")
    args = parser.parse_args()
    token = getpass("Token local de ingesta: ").strip()
    opener = build_opener(ProxyHandler({}))
    source = f"synthetic-{uuid4().hex}"
    sent = 0
    try:
        for event in synthetic_events(args.count, session_id=source, scenario_id="sanvic-demo", uncertain_every=3):
            request = Request(
                "http://127.0.0.1:8000/api/v1/events", event,
                {"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            )
            with opener.open(request, timeout=8) as response:
                if response.status != 201:
                    parser.exit(1, f"Alta no confirmada; se admitieron {sent} eventos anteriores.\n")
                sent += 1
    except HTTPError as error:
        parser.exit(1, f"HTTP {error.code}; se admitieron {sent} eventos anteriores.\n")
    except (URLError, TimeoutError):
        parser.exit(1, f"No se confirmó la última alta; se admitieron {sent} eventos anteriores.\n")
    print(f"{sent} eventos sintéticos admitidos.")


if __name__ == "__main__":
    main()
