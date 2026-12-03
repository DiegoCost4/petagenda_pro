"""Regra única de validade para todos os modelos e ciclos de pacote."""
from datetime import timedelta


VALIDADE_DIAS = 30


def vencimento(inicio):
    """Data de vencimento contratual: início mais 30 dias corridos."""
    return inicio + timedelta(days=VALIDADE_DIAS)
