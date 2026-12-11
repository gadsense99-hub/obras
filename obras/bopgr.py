"""Proyectos del Boletín Oficial de la Provincia de Granada (Diputación de Granada).

Es el mismo programa que el BOP de Sevilla (sumario HTML por día, código BOP-GRA-AAAA-NNNNNN, texto solo en PDF):
se lee con `bopse` cambiando la web y la provincia.
"""
from __future__ import annotations

from datetime import date

from . import bopse

DIAS_ATRAS = bopse.DIAS_ATRAS


def buscar_todo(dias: int = DIAS_ATRAS, hoy: date | None = None, pausa: float = 0.3) -> list[dict]:
    return bopse.buscar_todo(dias, hoy, pausa, fuente="bopgr")
