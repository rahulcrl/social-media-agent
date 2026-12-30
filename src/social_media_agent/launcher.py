"""Unified local development launcher for all A2A servers and the Temporal worker."""

import signal
import subprocess
import sys
import time

SERVICES = [
    ("topic-agent", ["uvicorn", "social_media_agent.agents.trending_topic_picker.agent:a2a_app", "--port", "8001"]),
    ("creator-agent", ["uvicorn", "social_media_agent.agents.post_creator.agent:a2a_app", "--port", "8002"]),
    ("social-agent", ["uvicorn", "social_media_agent.agents.social_media_manager.agent:a2a_app", "--port", "8004"]),
    ("orchestrator-agent", ["uvicorn", "social_media_agent.agents.orchestrator.agent:a2a_app", "--port", "8000"]),
    ("temporal-worker", [sys.executable, "-m", "social_media_agent.workflows.worker"]),
]


def main() -> None:
    procs: list[tuple[str, subprocess.Popen[bytes]]] = []
    try:
        for name, cmd in SERVICES:
            print(f"[launcher] starting {name}: {' '.join(cmd)}")
            procs.append((name, subprocess.Popen(cmd)))
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[launcher] shutting down services...")
    finally:
        for name, proc in procs:
            if proc.poll() is None:
                proc.send_signal(signal.SIGTERM)
                proc.wait(timeout=5)
                print(f"[launcher] stopped {name}")


if __name__ == "__main__":
    main()
