"""Bot demo exitoso: hello_bot.

Uso (lo invoca el runner del Bot Agent):
    python main.py --params '{"fecha": "2026-12-20"}'

Comportamiento:
- Lee params JSON de la línea de comandos
- Escribe logs a stdout (INFO) y un warning a stderr (para demostrar job_log)
- Sale con exit_code=0
"""
import argparse
import json
import sys
import time


def main() -> int:
    parser = argparse.ArgumentParser(description="hello_bot — bot demo exitoso")
    parser.add_argument(
        "--params", default="{}",
        help="Parámetros del trabajo como JSON (ej: '{\"fecha\": \"2026-12-20\"}')",
    )
    args = parser.parse_args()

    params = json.loads(args.params)
    fecha = params.get("fecha", "sin fecha")

    print(f"[hello_bot] Iniciando conciliación para {fecha}")
    for paso in ("conectando fuente de datos", "procesando registros", "escribiendo resultado"):
        print(f"[hello_bot] {paso} ...")
        time.sleep(0.3)

    print("[hello_bot] WARN: ningun registro duplicado encontrado (modo demo)", file=sys.stderr)
    print(f"[hello_bot] OK — conciliacion de {fecha} completada")
    return 0


if __name__ == "__main__":
    sys.exit(main())