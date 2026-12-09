#!/usr/bin/env python3
"""Genera tokens personales para el servidor MCP y sus hashes.

No se conecta a ningún lado: solo imprime por terminal.

Uso:
    python generate_tokens.py 1:santi 2:hermano 3:mama
    python generate_tokens.py 1:santi --scopes read,write --start-id 4

Cada argumento posicional tiene el formato  user_id:nombre
  - user_id: el id del usuario en tu tabla de usuarios
  - nombre:  una etiqueta para reconocer la llave (ej.: "santi-claude")

Salida:
  1. TOKENS: lo que le entregás a cada persona. Es secreto y se muestra
     UNA sola vez; si se pierde, hay que generar otro.
  2. FILAS PARA EL SPREADSHEET: solo contienen el hash, nunca el token.
     Están separadas por tabuladores, así que se pegan directo en las
     celdas.

Columnas de la pestaña `api_tokens`:
    id | user_id | token_hash | name | scopes | created_at | is_active

El servidor debe calcular el hash del token recibido exactamente así:
    hashlib.sha256(token.encode("utf-8")).hexdigest()
"""

import argparse
import hashlib
import secrets
import sys
from datetime import datetime, timezone

TOKEN_PREFIX = "mp_"  # facilita reconocer el token si se filtra en un log
TOKEN_BYTES = 32  # 256 bits de aleatoriedad


def generate_token() -> str:
    return TOKEN_PREFIX + secrets.token_urlsafe(TOKEN_BYTES)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def parse_entry(raw: str) -> tuple[str, str]:
    user_id, sep, name = raw.partition(":")
    user_id, name = user_id.strip(), name.strip()
    if not sep or not user_id or not name:
        raise argparse.ArgumentTypeError(
            f"'{raw}' no tiene el formato user_id:nombre (ej.: 1:santi)"
        )
    if any(c in raw for c in "\t\n\r"):
        raise argparse.ArgumentTypeError(f"'{raw}' contiene caracteres no permitidos")
    return user_id, name


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Genera tokens personales para el MCP y sus hashes."
    )
    parser.add_argument(
        "entries",
        nargs="+",
        type=parse_entry,
        metavar="user_id:nombre",
        help="uno por token a generar, ej.: 1:santi 2:hermano 3:mama",
    )
    parser.add_argument(
        "--scopes",
        default="read",
        help="permisos de los tokens, separados por coma (por defecto: read)",
    )
    parser.add_argument(
        "--start-id",
        type=int,
        default=1,
        help="id de la primera fila de la tabla api_tokens (por defecto: 1)",
    )
    args = parser.parse_args()

    if "\t" in args.scopes or "\n" in args.scopes:
        parser.error("--scopes contiene caracteres no permitidos")

    created_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    generated = []
    for offset, (user_id, name) in enumerate(args.entries):
        token = generate_token()
        generated.append(
            {
                "id": args.start_id + offset,
                "user_id": user_id,
                "name": name,
                "token": token,
                "token_hash": hash_token(token),
            }
        )

    print("=" * 70)
    print("TOKENS (secretos): entregá cada uno a su dueño y no los guardes acá")
    print("Se muestran una sola vez. No quedan guardados en ningún lado.")
    print("=" * 70)
    for g in generated:
        print(f"\n[{g['name']}] (user_id {g['user_id']})")
        print(g["token"])

    print()
    print("=" * 70)
    print("FILAS PARA EL SPREADSHEET (solo hashes; pegalas en la pestaña api_tokens)")
    print("id\tuser_id\ttoken_hash\tname\tscopes\tcreated_at\tis_active")
    print("=" * 70)
    for g in generated:
        print(
            "\t".join(
                [
                    str(g["id"]),
                    g["user_id"],
                    g["token_hash"],
                    g["name"],
                    args.scopes,
                    created_at,
                    "TRUE",
                ]
            )
        )

    print()
    print("Cuando termines, limpiá la terminal (comando `clear`) para que los")
    print("tokens no queden a la vista ni en el historial de la pantalla.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
