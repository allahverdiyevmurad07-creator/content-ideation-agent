"""Standalone failure alert.

Called by run.sh in the final window of the week if the pipeline never
succeeded, so a missed week always pings you instead of failing silently.
"""

import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from output.notifier import send_failure_notification

if __name__ == "__main__":
    reason = sys.argv[1] if len(sys.argv) > 1 else "Weekly run did not complete."
    send_failure_notification(reason=reason)
