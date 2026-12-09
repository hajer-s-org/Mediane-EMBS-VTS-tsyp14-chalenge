"""'About this model' cards: what the explanation can and cannot tell, from the team's XAI study.

Static text (study findings, weaknesses, which methods are not run live and why) plus, when
build_global.py has run on this computer, the global SHAP importance and the rules' re-check.
"""
from .base import NOT_BUILT, NOT_DRIVERS, RULE_PRECISION_NOTE, artifact

CARDS = {
    "Seizure": {
        "title": "Seizure detection (Ghaya)",
        "algorithm": "HistGradientBoosting, 8 features per 5-s block of seat accelerometer + heart rate",
        "explained_as": "exact SHAP on the probability scale (256 coalitions, 50 background blocks, like the study)",
        "weaknesses": [
            "Behaves mainly like a movement-intensity detector: in the study, movement intensity carried about 68% "
            "of the SHAP influence (heart rate 18%, movement rhythm 13%). Strong movement that is not a seizure "
            "(rough road, steering) could trigger it; this has not been tested yet.",
            "Trained on Open Seizure Database wrist-watch recordings (Garmin / PineTime), not on a seat sensor. "
            "The dashboard keeps the car's sensor names, but the training data comes from a wrist.",
            "Two patients (1643 and 39) make up about 68% of the training events.",
            "Probabilities are not calibrated (high log loss): the ranking is good, the value is not an exact probability.",
            "False alarms were only measured on the minutes before each seizure, not on hours of real driving.",
        ],
        "not_live": [
            {"method": "LIME", "why": "Slow, changes from run to run, and its local fidelity is low (R2 0.12-0.28 "
                                      "across the study). It is not run in the dashboard."},
            {"method": "LRP", "why": "LRP needs a neural network. The study applied it to a companion MLP on the raw "
                                     "125 accelerometer values (AUC 0.862 on unseen patients), not to the deployed "
                                     "HistGradientBoosting, so it does not explain the production model."},
        ],
        "precomputed": ["PDP of movement intensity (30 points, 2nd-98th percentile, averaged over 3,000 reference blocks)",
                        "global SHAP importance and family shares (302 blocks, as in the study)",
                        "rules' agreement and coverage on the 15,374 complete blocks"],
        "data": "Open Seizure Database: 522 events from 33 patients, 20,380 blocks of 5 s (15,374 with all 8 features).",
    },
    "seizure_type": {
        "title": "Seizure type (Kenza)",
        "algorithm": "Logistic regression (L2, C = 40.3): median imputer -> StandardScaler -> correlation "
                     "selection (25 of 51 features kept) -> P(Aura)",
        "explained_as": "exact linear SHAP in logit units after the pipeline's own steps (reference = training mean)",
        "weaknesses": [
            "Inputs rebuilt by hand and not verified (code_modeles_v2 is not available).",
            "Known issue: the six '3-8 Hz movement power' inputs are about 28 times larger than in training "
            "(xai/KNOWN_ISSUES.md). On the rebuilt OSDB seizures the model then types 0 of 69 Auras as Aura.",
            "Modest model: AUC 0.633 in the study's run, 0.713 in the official nested validation; 63 Aura events.",
            "Weak regularisation (C = 40.3): near-twin features get opposite weights (movement power mean -7.6 vs "
            "movement variability mean +3.6, correlated 0.999). Read mean and median power features together.",
            "LIME disagreed with SHAP on the study's case (59.1% Aura vs 0.17%).",
        ],
        "not_live": [{"method": "Counterfactual", "why": "The study used the nearest real Aura profile from the "
                                                         "training table, which is not available here."}],
        "precomputed": ["coefficients (from the model file)"],
        "data": "469 seizures from 31 patients (63 Aura, 406 Tonic-Clonic / Other), Open Seizure Database.",
    },
}


def card(model):
    c = dict(CARDS.get(model, {"title": model, "weaknesses": [], "not_live": [], "precomputed": []}))
    c["data_limits"] = NOT_DRIVERS
    c["rule_note"] = RULE_PRECISION_NOTE
    key = {"Seizure": "seizure", "Cardiac": "cardiac", "Stroke": "stroke"}.get(model, model)
    g = artifact(key, "global_shap.json")
    c["global"] = g if g else {"note": NOT_BUILT}
    return c
