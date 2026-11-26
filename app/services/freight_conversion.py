"""Convierte un escenario de transporte en líneas de un escenario de costo.

El comparador de transporte y los escenarios de costo no deben vivir como dos
mundos separados: el primero estima un desembolso y el segundo permite comparar
ese desembolso con otras alternativas de la operación. Este módulo solo traduce
los valores ya calculados a conceptos de costo existentes; no vuelve a estimar
fletes ni consulta tarifas.
"""

from __future__ import annotations

from decimal import Decimal

from app.constants import CALC_FIXED, CALC_PERCENTAGE

DESCRIPTION_PREFIX = "Convertido desde el comparador de transporte"


def _fixed(code: str, label: str, amount) -> dict:
    return {
        "concept_code": code,
        "description": label,
        "calculation_type": CALC_FIXED,
        "rate": Decimal(str(amount or "0")),
        "quantity": Decimal("1"),
        "base_amount": Decimal("0"),
    }


def _percentage(code: str, label: str, rate, base) -> dict:
    return {
        "concept_code": code,
        "description": label,
        "calculation_type": CALC_PERCENTAGE,
        "rate": Decimal(str(rate or "0")),
        "quantity": Decimal("1"),
        "base_amount": Decimal(str(base or "0")),
    }


def build_cost_lines(result: dict, inputs: dict) -> list[dict]:
    """Traduce el resultado del comparador a líneas de costo, omitiendo ceros."""
    mode = result.get("mode", "AIR")
    freight_code = "FLETE_AER" if mode == "AIR" else "FLETE_MAR"
    freight_label = "Flete aéreo" if mode == "AIR" else "Flete marítimo"

    candidates = [
        _fixed("PRODUCTO", "Valor de productos (FOB)", result.get("merchandise")),
        _fixed("CARGOS_ORIGEN", "Gastos en origen y recargos", result.get("origin_charges")),
        _fixed(freight_code, freight_label, result.get("freight")),
        _fixed("SEGURO", "Seguro de carga", result.get("insurance")),
        _percentage(
            "ARANCEL", "Arancel ad valorem", inputs.get("duty_pct"), result.get("cif")
        ),
        _percentage(
            "FODINFA", "FODINFA", inputs.get("fodinfa_pct"), result.get("cif")
        ),
        _percentage(
            "IVA", "IVA de importación", inputs.get("vat_pct"), result.get("vat_base")
        ),
        _fixed("ICE", "ICE", result.get("ice")),
        _fixed("ISD", "ISD", result.get("isd")),
        _fixed("CARGOS_DESTINO", "Cargos en destino", result.get("destination_charges")),
        _fixed("AGENTE_ADUANA", "Agente de aduana", result.get("broker")),
        _fixed("TRANSPORTE_INTERNO", "Transporte interno", result.get("delivery")),
        _fixed("OTROS", "Otros gastos", result.get("other")),
    ]
    return [line for line in candidates if line["rate"] > 0]
