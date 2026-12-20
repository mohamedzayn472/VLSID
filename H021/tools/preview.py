"""Synthetic dashboard rehearsal without a TCP feed, bench key or replay file."""
import secrets
import time
from threading import Thread
from h021_demo_harness import ROOT, AuthenticatedReceiverState, build_tsa2_frame
from h021_authenticated_receiver import make_http_server


def main():
    key = secrets.token_bytes(32)
    state = AuthenticatedReceiverState(key)
    server = make_http_server("127.0.0.1", 8091, state, ROOT / "host/h021_authenticated_dashboard.html", preview=True)

    def feed():
        seq = 0
        while True:
            seq += 1
            frame = build_tsa2_frame(key, 1, 2, seq, a1=1380 - 20 * (seq % 7))
            state.process_frame(frame)
            state.process_frame(frame)
            time.sleep(2.75)

    Thread(target=feed, daemon=True).start()
    print("Synthetic duplicate preview at http://127.0.0.1:8091/", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
