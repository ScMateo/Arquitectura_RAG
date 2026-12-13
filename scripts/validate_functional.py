"""Batería funcional de 45 casos contra /api/chat.

Uso:
    python scripts/validate_functional.py
    python scripts/validate_functional.py --pace 25 --output data/processed/validation.json

Incluye 30 consultas núcleo y los casos complementarios de conteo, afiliación,
desambiguación, fuente, negativa y multi-turno. Las consultas con generación se
espacian para no agotar el cupo por minuto del proveedor.
"""

from __future__ import annotations

import argparse
import json
import re
import time
import unicodedata
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

parser = argparse.ArgumentParser(description="Batería funcional del chat.")
parser.add_argument("--base", default="http://localhost:8081/api/chat")
parser.add_argument("--pace", type=float, default=25.0)
parser.add_argument(
    "--output",
    type=Path,
    default=ROOT / f"data/processed/validation_{datetime.now():%Y%m%d}.json",
)
args = parser.parse_args()

BASE = args.base
OUT = args.output


def fold(text: str) -> str:
    text = " ".join(text.replace("\u00a0", " ").split()).lower()
    return "".join(
        char
        for char in unicodedata.normalize("NFD", text)
        if unicodedata.category(char) != "Mn"
    )


P = [
    ("P01", "¿Cuál es la formación académica de Elena Stashenko?", ["Doctorado", "Química"]),
    ("P02", "¿Cuál es la formación académica de Olena Klimenko Klimenko?", ["Psicopedagogía", "Psicología"]),
    ("P03", "¿Qué proyectos de investigación ha realizado Jose Fernando Gonzalez Maya?", ["Corredor Biológico Osa", "jaguar"]),
    ("P04", "¿Cuál es la experiencia profesional de Raúl Castro Rodríguez?", ["Universidad de Los Andes", "1987"]),
    ("P05", "¿Qué formación complementaria tiene Tannia Alvarez Meneses?", ["Instituto Geográfico Agustín Codazzi", "sistemas de información geográfica"]),
    ("P06", "¿Cuál es la formación académica de Marcela Núñez Avellaneda?", ["Estudios Amazónicos", "Biología"]),
    ("P07", "¿Qué proyectos ha desarrollado Carlos Alberto Palacio Acosta?", ["TAB I", "suicidio"]),
    ("P08", "¿Cuál es la formación académica de Bibiana Gómez Valencia?", ["Ciencias Biológicas", "Teledetección"]),
    ("P09", "¿Qué libros ha publicado Olga Lucia Bejarano Bejarano?", ["Educación Bilingüe", "Sordos"]),
    ("P10", "¿Cuál es la formación académica de Jorge Mendoza García?", ["Ciencias Sociales", "Psicología"]),
]

G = [
    ("G01", "¿Qué investigadores trabajan en biodiversidad?", ["Alejandra Uribe", "Amalfy Anacona Chicangana", "Bibiana Gómez Valencia", "Blanca Ninfa Carvajal Agudelo", "Claudia Castellanos Castillo", "David Andrés Velásquez Trujillo", "Elena Stashenko", "Fabio García Cossio", "Gelber ROSAS PATIÑO", "Hernando Delgado Huertas", "Jordan camilo Hernandez Martelo", "Jose Fernando Gonzalez Maya", "José Daniel Castro Torres", "Juan Antonio Ramirez Merlano", "Karen Ximena Sandoval Parra", "Keiner Luis Tílvez Meza", "Lina Fernanda Restrepo Buesaquillo", "Marcela Núñez Avellaneda", "Marìa Carolina García CHAVES", "María A. Negritto CHEBEL", "William GONZALEZ MONTOYA", "Yuber Palacios Torres"]),
    ("G02", "¿Qué investigadores trabajan en salud pública?", ["Carlos Eduardo RODRÍGUEZ PINEDA", "César Alonso Valenzuela Toledo", "Dacia Isabel Malambo García", "Diana Marcela Torres Cuellar", "Elena Stashenko", "JENIFFER KATERINE CARRILLO GOMEZ", "Jessica Yisselly Ortiz Apolinar", "Jhosman Alfonso Buitrago Buitrago", "Juliana Alexandra Hernández Vargas", "Leonar Antonio Arroyo Gamero", "Leónides Castellanos Hernández", "Liliana Marcela Moreno Turriago", "Luis Guillermo Teheran Sierra", "Luisa Daza martinez", "Marcela Santana Durango", "Maria Paola Jimenez Villamizar", "Marisol Raigosa Mejía", "Martha Beatriz Mora Castro", "María Teresa Gómez Lozano", "Paola Margarita Tatis Beleño", "Shirley Paola Fernandez Aragon", "Twiggy Malena Ortegón Medina", "Valentina Quintero Montoya", "Yoma Isabel MENDOZA GUERRA"]),
    ("G03", "¿Qué investigadores trabajan en inteligencia artificial?", ["Carmen Sofia Medina Paternina", "Dorely David Gómez", "JENIFFER KATERINE CARRILLO GOMEZ", "Jorge Gabriel HOYOS PINEDA", "Marco Javier Suarez Baron", "Victor Hugo Gómez Yepes"]),
    ("G04", "¿Qué investigadores trabajan en aprendizaje automático?", ["Carmen Sofia Medina Paternina", "Paola Andrea Otero Cano", "lina maria torres quiñones"]),
    ("G05", "¿Qué investigadores trabajan en cambio climático?", ["Amalfy Anacona Chicangana", "Blanca Ninfa Carvajal Agudelo", "Carolina Blanco Moreno", "Jaime Andrés Osorio Guarín", "Jose Fernando Gonzalez Maya", "LUIS FERNANDO VÁSQUEZ BEDOYA", "Maria Paola Jimenez Villamizar", "María A. Negritto CHEBEL", "Mauricio José Rosso Pinto", "ROBERT ANTHONY MORAN BORBOR", "SERGIO ANDRES RINCON ROJAS"]),
    ("G06", "¿Qué investigadores trabajan en biotecnología?", ["ADRIAN BENITO REVOLLO PEREZ", "Alejandro Hurtado Salazar", "Catalina Del Mar Montoya Osorio", "Catarina PÁSSARO CARVALHO", "Dacia Isabel Malambo García", "Diana Paola NAVIA PORRAS", "Dorely David Gómez", "Duberly Rangel Poches", "Edgar Willinton Gutierrez Gutierrez", "Elena Stashenko", "Elizabeth MURILLO PEREA", "JENIFFER KATERINE CARRILLO GOMEZ", "Jenny Tatiana Maldonado Morales", "Jessica Yisselly Ortiz Apolinar", "Laura Cristina Rojas Bedoya", "Luis Carlos Rodrigo Ortega Macareno", "Marìa Carolina García CHAVES", "Sandra GUALTERO TRUJILLO", "Viviana Quintero Dallos", "Yuber Palacios Torres"]),
    ("G07", "¿Qué investigadores trabajan en cáncer?", ["ADRIANA YELITZA ISAZA MARIN", "Alfonso Londoño Orozco", "CARLOS HERNAN CALDERON FRANCO", "Camilo Andrés Páramo Velásquez", "Claudia CHAVES c", "Diana Lorena Mora Obando", "Diana Marcela Torres Cuellar", "Elena Stashenko", "Fernando Robert FERREL ORTEGA", "HAROLD JOFRE BOLAÑOS BRAVO", "JENIFFER KATERINE CARRILLO GOMEZ", "Javier Ricardo Garzón Herazo", "Juliana Alexandra Hernández Vargas", "Maria Paola Jimenez Villamizar", "Shirley Paola Fernandez Aragon"]),
    ("G08", "¿Qué investigadores trabajan en salud mental?", ["Arturo Argüello Ospina", "Carmen Sofia Medina Paternina", "Cecilia María Díaz Soto", "Fernando Robert FERREL ORTEGA", "Maria Paola Jimenez Villamizar", "Martha Beatriz Mora Castro", "Olena Klimenko Klimenko", "Shirley Paola Fernandez Aragon", "Twiggy Malena Ortegón Medina", "Zully Rocío Rincón Rueda"]),
]

R = [
    ("R01", "¿Qué investigadores de Boyacá han trabajado en educación?", ["JINNY FERNANDA PRIETO ORTEGA", "Mikhail Krasnov", "ROBERT ANTHONY MORAN BORBOR", "Marco Javier Suarez Baron", "María Aidé ANGARITA VELANDIA", "Jorge Gabriel HOYOS PINEDA"]),
    ("R02", "¿Qué investigadores de Antioquia han trabajado en biotecnología?", ["Marìa Carolina García CHAVES", "Catarina PÁSSARO CARVALHO", "Dorely David Gómez", "Laura Cristina Rojas Bedoya"]),
    ("R03", "¿Qué investigadores del Meta han trabajado en biodiversidad?", ["Karen Ximena Sandoval Parra", "Hernando Delgado Huertas", "Juan Antonio Ramirez Merlano"]),
    ("R04", "¿Qué investigadores del Magdalena han trabajado en salud mental?", ["Olena Klimenko Klimenko", "Fernando Robert FERREL ORTEGA", "Maria Paola Jimenez Villamizar"]),
    ("R05", "¿Qué investigadores de Santander han trabajado en salud pública?", ["Elena Stashenko", "César Alonso Valenzuela Toledo", "Juliana Alexandra Hernández Vargas"]),
    ("R06", "¿Qué integrantes del grupo Ciencias de la Salud Humboldt han trabajado en educación?", ["Martha Beatriz Mora Castro", "LUISA MARIA RESTREPO HURTADO", "Maria Camila Naranjo Rincon"]),
]

C = [
    ("C01", "¿Quién tiene más artículos publicados, Elena Stashenko u Olena Klimenko Klimenko?", ["314", "126", "Elena"]),
    ("C02", "¿Quién tiene más artículos publicados, Jose Fernando Gonzalez Maya o Victor Gonzalez Betancourt?", ["168", "84", "Jose Fernando"]),
    ("C03", "¿Quién ha realizado más proyectos, Elena Stashenko o Raúl Castro Rodríguez?", ["68", "52", "Elena"]),
    ("C04", "¿Quién ha realizado más proyectos, Orlando Londoño Betancourt o Liliana Marcela Moreno Turriago?", ["45", "29", "Orlando"]),
    ("C05", "¿Quién ha publicado más libros, Olga Lucia Bejarano Bejarano o Jorge Mendoza García?", ["11", "9", "Olga"]),
    ("C06", "¿Quién ha publicado más libros, Carlos Iván García Suárez o Sandra Milena Delgado García?", ["15", "7", "Carlos"]),
]

K = [
    ("K01", "conteo", "¿Cuántos artículos ha publicado Elena Stashenko?", ["314"]),
    ("K02", "conteo", "¿Cuántos proyectos ha realizado Elena Stashenko?", ["68"]),
    ("K03", "conteo", "¿Cuántos libros ha publicado Olga Lucia Bejarano Bejarano?", ["11"]),
    ("A01", "afiliacion", "¿Quiénes integran el grupo CUIDAR?", ["14", "ANA MARIA CASTAÑEDA FIGUEROA", "Valentina Quintero Montoya"]),
    ("A02", "afiliacion", "¿Quiénes integran el departamento de Antioquia?", ["57"]),
    ("A03", "afiliacion", "¿Quiénes integran el grupo GAIA?", ["14"]),
    ("A04", "afiliacion", "¿Quiénes integran el grupo INNOVACION ESREY?", ["10"]),
    ("D01", "desambiguacion", "¿Quién es Ana Maria?", ["4", "ana maria gonzalez uribe", "Ana Maria Arenas Mejia"]),
    ("D02", "desambiguacion", "¿Quién es Tannia Alvarez?", ["Tannia Alvarez Meneses"]),
    ("F01", "fuente", "Dame el enlace de la hoja de vida de Elena Stashenko.", ["cod_rh=0000009962"]),
    ("F02", "fuente", "Dame el enlace de la hoja de vida de Olena Klimenko Klimenko.", ["cod_rh=0000757896"]),
    ("N01", "negativa", "¿Qué investigadores trabajan en computación cuántica?", []),
    ("N02", "negativa", "¿Cuál es la capital de Francia?", []),
    ("N03", "negativa", "¿Qué investigadores trabajan en astrobiología?", []),
]

REFUSAL_MARKERS = (
    "no hay información",
    "no hay informacion",
    "no se encontró",
    "no se encontro",
    "no se dispone",
    "no tengo información",
    "no tengo informacion",
    "no hay evidencia",
    "no hay registros",
    "no hay datos",
    "fuera del dominio",
    "no corresponde",
    "no es posible responder",
)

CITATION_RE = re.compile(r"\[(\d{1,2})\]")


def ask(question: str, session: str) -> dict:
    payload = json.dumps({"message": question, "session_id": session}, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(BASE, data=payload, headers={"Content-Type": "application/json; charset=utf-8"})
    started = time.perf_counter()
    with urllib.request.urlopen(request, timeout=240) as response:
        data = json.loads(response.read().decode("utf-8"))
    data["_elapsed"] = round(time.perf_counter() - started, 3)
    return data


CASES = [
    *[(i, "puntual", q, e) for i, q, e in P],
    *[(i, "general", q, e) for i, q, e in G],
    *[(i, "relacional", q, e) for i, q, e in R],
    *[(i, "comparativa", q, e) for i, q, e in C],
    *[(i, kind, q, e) for i, kind, q, e in K],
]

results = []
for index, (case_id, kind, question, expected) in enumerate(CASES):
    try:
        data = ask(question, f"final-{case_id}-{index}")
        answer = data.get("answer") or ""
        folded = fold(answer)
        found = [item for item in expected if fold(item) in folded]
        missing = [item for item in expected if fold(item) not in folded]
        coverage = len(found) / len(expected) if expected else 1.0
        if kind == "negativa":
            passed = not data.get("sufficient", True) or any(
                marker in folded for marker in REFUSAL_MARKERS
            )
            missing = [] if passed else ["rechazo"]
        elif kind in {"general", "relacional"}:
            passed = coverage >= 0.8
        else:
            passed = not missing
        cited = sorted({int(n) for n in CITATION_RE.findall(answer)})
        sources = data.get("sources") or []
        record = {
            "id": case_id,
            "kind": kind,
            "query": question,
            "expected": expected,
            "found": found,
            "missing": missing,
            "passed": passed,
            "answer": answer,
            "usage": data.get("usage"),
            "sources": len(sources),
            "out_of_range": [n for n in cited if n < 1 or n > len(sources)],
            "sufficient": data.get("sufficient"),
            "elapsed": data["_elapsed"],
        }
    except Exception as error:  # noqa: BLE001
        record = {
            "id": case_id,
            "kind": kind,
            "query": question,
            "expected": expected,
            "passed": False,
            "error": repr(error),
            "answer": "",
        }
    results.append(record)
    status = "OK" if record.get("passed") else "FALLA"
    print(
        f"{case_id} {status} {record.get('elapsed', '?')}s {record.get('usage')} "
        f"sources={record.get('sources')} missing={record.get('missing')}"
    )
    print("  ", (record.get("answer") or record.get("error", ""))[:220].replace("\n", " "))
    usage = record.get("usage") or {}
    used = (usage.get("prompt_tokens") or 0) + (usage.get("completion_tokens") or 0)
    # Cupo gratuito: 8.000 tokens/minuto. Con ~3.000 tokens por consulta, dos
    # seguidas agotan la ventana; se espacian para medir en ventana estable.
    time.sleep(args.pace if used else 0.2)

# Multi-turn
try:
    time.sleep(args.pace)
    first = ask("¿Cuántos artículos tiene Elena Stashenko?", "final-m01")
    time.sleep(args.pace)
    second = ask("¿Y Olena Klimenko?", "final-m01")
    m01 = {
        "id": "M01",
        "kind": "multi-turno",
        "query": "¿Cuántos artículos tiene Elena Stashenko? / ¿Y Olena Klimenko?",
        "answer_first": first.get("answer"),
        "answer_second": second.get("answer"),
        "usage_first": first.get("usage"),
        "usage_second": second.get("usage"),
        "elapsed_first": first["_elapsed"],
        "elapsed_second": second["_elapsed"],
        "passed": "314" in (first.get("answer") or "") and "126" in (second.get("answer") or ""),
    }
    results.append(m01)
    print("M01", "OK" if m01["passed"] else "FALLA", m01["answer_first"], m01["answer_second"])
except Exception as error:  # noqa: BLE001
    print("M01 error", repr(error))

OUT.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
passed = sum(1 for r in results if r.get("passed"))
print(f"\nRESUMEN: {passed}/{len(results)} OK")
print("guardado:", OUT)
