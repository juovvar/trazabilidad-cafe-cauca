"""Comprueba que las capturas del README sean deterministas. Solo para uso local.

    python -m herramientas.comprobar_capturas

Corre dos veces el generador (`pruebas_e2e/capturas_readme.py`), cada vez en
una carpeta temporal (variable `CARPETA_CAPTURAS`), así que nunca escribe en
`documentacion/capturas/`. Compara el SHA-256 de cada PNG entre las dos
corridas y, además, informa cuáles difieren de las del repositorio (esas se
regeneran con `python -m pytest pruebas_e2e/capturas_readme.py`).

Necesita MongoDB local, como las demás pruebas del navegador. Sale con 0 si
las dos corridas dan los mismos bytes y con 1 si alguna captura cambia entre
corridas o si falla el generador.
"""

import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
CAPTURAS_REPO = RAIZ / "documentacion" / "capturas"
GENERADOR = "pruebas_e2e/capturas_readme.py"


def _hashes(carpeta):
    return {png.name: hashlib.sha256(png.read_bytes()).hexdigest() for png in sorted(Path(carpeta).glob("*.png"))}


def _generar(carpeta):
    """Corre el generador hacia `carpeta`. Devuelve True si pytest terminó bien."""
    entorno = {**os.environ, "CARPETA_CAPTURAS": str(carpeta)}
    # Comando fijo (este intérprete, pytest y el generador del repositorio), sin entrada externa.
    resultado = subprocess.run([sys.executable, "-m", "pytest", GENERADOR, "-q"], cwd=RAIZ, env=entorno)  # noqa: S603 - ver arriba
    return resultado.returncode == 0


def main():
    with tempfile.TemporaryDirectory() as primera, tempfile.TemporaryDirectory() as segunda:
        for numero, carpeta in ((1, primera), (2, segunda)):
            print(f"Corrida {numero} del generador…", flush=True)
            if not _generar(carpeta):
                print("El generador falló (¿MongoDB local responde?).")
                return 1
        uno, dos = _hashes(primera), _hashes(segunda)

    if not uno:
        print("El generador no escribió ninguna captura.")
        return 1

    inestables = sorted(n for n in uno.keys() | dos.keys() if uno.get(n) != dos.get(n))
    repo = _hashes(CAPTURAS_REPO)
    distintas_del_repo = sorted(n for n in uno if repo.get(n) != uno[n])

    print()
    for nombre in sorted(uno):
        estado = "INESTABLE" if nombre in inestables else "estable"
        repositorio = "distinta del repo" if nombre in distintas_del_repo else "igual al repo"
        print(f"{nombre}: {estado}, {repositorio}  {uno[nombre][:12]}")

    if distintas_del_repo:
        print(f"\nDifieren del repositorio: {', '.join(distintas_del_repo)}. Regenera y revísalas antes del commit.")
    if inestables:
        print(f"\nCambian entre corridas: {', '.join(inestables)}.")
        return 1
    print(f"\nLas {len(uno)} capturas dieron los mismos bytes en las dos corridas.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
