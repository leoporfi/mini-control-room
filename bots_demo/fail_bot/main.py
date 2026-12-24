"""Bot demo de fallo: fail_bot.

Uso (lo invoca el runner del Bot Agent):
    python main.py --params '{"modo": "fail"}'       # falla rápido (exit_code=1)
    python main.py --params '{"modo": "timeout"}'    # cuelga (demostración de timeout)
    python main.py                                    # por defecto: fail

Comportamiento:
- modo "fail": escribe error a stderr y sale con exit_code=1
- modo "timeout": duerme indefinidamente (el runner lo mata por timeout)
"""
import argparse
import json
import sys
import time


def main() -> int:
    parser = argparse.ArgumentParser(description="fail_bot — bot demo de fallo/timeout")
    parser.add_argument("--params", default='{"modo": "fail"}')
    args = parser.parse_args()

    params = json.loads(args.params)
    modo = params.get("modo", "fail")

    if modo == "timeout":
        print("[fail_bot] Simulando proceso colgado (no terminará solo) ...")
        while True:
            time.sleep(1)  # el runner lo matará por timeout
        return 2  # inalcanzable; el kill decide

    print("[fail_bot] Iniciando trabajo que fallará ...")
    time.sleep(0.2)
    print("[fail_bot] ERROR: no se pudo conectar a la fuente de datos (demo)", file=sys.stderr)
    print("[fail_bot] FAILED — saliendo con exit_code=1")
    return 1


if __name__ == "__main__":
    sys.exit(main())