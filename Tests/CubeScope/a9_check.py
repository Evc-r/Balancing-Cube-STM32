"""Input-only bench trace. No pulse or DC drive commands."""
import time

from motor_meter import a9_summary, a9_trace, exchange
from sensor_session import Stream


def run():
    stream = Stream()
    stream.open()
    try:
        port = stream.port
        port.timeout = 0.15
        print(f"STM32 on {port.port}.   {exchange(port, 'CHECK')}")
        samples = a9_trace(port)
        print("A9 input samples        start   0.1 ms   ~1 ms   ~5 ms   ~50 ms")
        for phase, bits in zip(("Idle", "Weak pull-down", "Released", "Weak pull-up", "Final idle"), samples):
            print(f"{phase:<22}" + "".join(f"{b:8}" for b in bits))
        print("GPIO input mode, pull settings and final reads verified.")
        print(a9_summary(samples))
        print("Optional DC voltage measurement. Black probe on GND, red probe on A9.")
        if input("Press Enter to hold the weak pull-down for 15 s, or Q to exit. ").strip():
            return
        exchange(port, "A9 DOWN", "A9 DOWN 15000")
        print("Weak pull-down active. Read A9 now.", flush=True)
        end = time.monotonic() + 17
        while time.monotonic() < end:
            line = port.readline(160)
            if line in (b"METER A9 END 1\n", b"METER A9 END 0\n"):
                print("Pull-down released. Last loaded reading was", "HIGH" if line.endswith(b"1\n") else "LOW")
                print("After release,", a9_summary(a9_trace(port)))
                return
        raise OSError("No release confirmation. Disconnect USB.")
    finally:
        try:
            exchange(stream.port, "STOP", "OFF")
        finally:
            stream.close()


if __name__ == "__main__":
    print("USB only. Disconnect the battery, all motors and other serial tools before use.")
    try:
        run()
    except (OSError, KeyboardInterrupt, EOFError) as exc:
        raise SystemExit(f"A9 check interrupted. {exc}")
