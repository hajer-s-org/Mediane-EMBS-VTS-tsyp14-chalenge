"""Explainable-AI layer of the CabinGuard dashboard ("Why this alert?").

Read-only: it loads the same model files as the detectors and never changes a model, a threshold,
a detection rule or a decision. See xai/base.py for the explainer interface and README.md
("Explainability") for what runs live, what is precomputed and what is left out.
"""
