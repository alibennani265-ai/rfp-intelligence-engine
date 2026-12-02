"""Moteur d'analyse de dossiers d'appels d'offres (RAG hybride cité)."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("rfp-intelligence-engine")
except PackageNotFoundError:  # code lancé sans installation du paquet
    __version__ = "0.0.0"
