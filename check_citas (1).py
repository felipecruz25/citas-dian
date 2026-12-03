"""Revisa si hay citas en agendamiento.dian.gov.co y avisa por correo.

Flujo: Agendar Cita -> Persona Natural -> Videoatención -> Devoluciones.
MODO=debug  : guarda capturas y texto de cada paso (no envía correo).
MODO=normal : envía correo solo si detecta disponibilidad.
"""
import os
import re
import sys
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout

URL = "https://agendamiento.dian.gov.co/"
PASOS = ["Agendar Cita", "Persona Natural", "Videoatención", "Devoluciones"]
MODO = os.getenv("MODO", "debug")
OUT = Path("salida")
OUT.mkdir(exist_ok=True)

# Frases que indican que NO hay cupos (se calibran con la corrida debug).
SIN_CUPO = re.compile(
    r"no (hay|existen|se encontraron)|sin disponibilidad|no disponible|agotad", re.I
)


def enviar_correo(asunto, cuerpo, adjunto=None):
    """Envia notificacion push por ntfy (el tema secreto viene de NTFY_TOPIC)."""
    topic = os.environ["NTFY_TOPIC"]
    req = urllib.request.Request(
        f"https://ntfy.sh/{topic}",
        data=cuerpo.encode("utf-8"),
        headers={"Title": asunto, "Priority": "urgent", "Click": URL, "Tags": "bell"},
        method="POST",
    )
    urllib.request.urlopen(req, timeout=30)


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(locale="es-CO", timezone_id="America/Bogota",
                                  viewport={"width": 1280, "height": 900})
        page = ctx.new_page()
        page.goto(URL, wait_until="networkidle", timeout=90_000)
        page.screenshot(path=OUT / "0_inicio.png")

        for i, paso in enumerate(PASOS, 1):
            try:
                page.get_by_text(paso, exact=False).first.click(timeout=30_000)
                page.wait_for_load_state("networkidle", timeout=30_000)
                page.wait_for_timeout(1500)
            except PWTimeout:
                page.screenshot(path=OUT / f"error_paso{i}.png")
                (OUT / f"error_paso{i}.txt").write_text(page.inner_text("body"))
                print(f"No pude hacer clic en: {paso}")
                if MODO == "normal":
                    enviar_correo("Bot DIAN: fallo un paso",
                                  f"No encontre '{paso}'. Puede que la pagina cambio.")
                browser.close()
                sys.exit(1)
            page.screenshot(path=OUT / f"{i}_{paso.replace(' ', '_')}.png")

        texto = page.inner_text("body")
        (OUT / "final.txt").write_text(texto)
        shot = OUT / "final.png"
        page.screenshot(path=shot, full_page=True)
        browser.close()

    hay_citas = not SIN_CUPO.search(texto)
    print("Disponibilidad detectada:", hay_citas)
    if MODO == "normal" and hay_citas:
        enviar_correo("Posibles citas DIAN disponibles",
                      f"Entra ya: {URL}\n\n{texto[:500]}")


if __name__ == "__main__":
    main()
