"""
gesture_geo.py - Reconnaissance du geste à partir du SQUELETTE 3D de la main (MediaPipe).

Pour chaque doigt (index, majeur, annulaire, auriculaire), on compare :
    distance(poignet -> bout du doigt) / distance(poignet -> 2e articulation)
  - doigt tendu   : le bout est bien plus loin que l'articulation -> rapport ~1,3
  - doigt replié  : le bout revient vers la paume                -> rapport < 1
Ce sont des distances en 3D : elles ne changent pas quand la main tourne,
s'éloigne, est vue de profil ou se trouve devant le corps.

    pierre   = 4 doigts repliés
    feuille  = 4 doigts tendus
    ciseaux  = index + majeur tendus, annulaire + auriculaire repliés

Le pouce est ignoré (trop variable d'une personne à l'autre).
"""
import numpy as np

# indices MediaPipe : (articulation PIP, bout du doigt)
FINGERS = {"index": (6, 8), "majeur": (10, 12), "annulaire": (14, 16), "auriculaire": (18, 20)}
WRIST = 0

# Rapport en dessous duquel le doigt est considéré replié / au-dessus duquel il est tendu.
# Entre les deux : transition progressive. Ajustables avec eval_geo.py.
RATIO_FOLDED = 0.85
RATIO_EXTENDED = 1.10


def finger_ratios(world):
    """Rapport distance(poignet, bout) / distance(poignet, PIP) pour chaque doigt."""
    w = world[WRIST]
    return {name: float(np.linalg.norm(world[tip] - w) / (np.linalg.norm(world[pip] - w) + 1e-6))
            for name, (pip, tip) in FINGERS.items()}


def finger_extension(world):
    """0 = replié, 1 = tendu, pour chaque doigt."""
    span = RATIO_EXTENDED - RATIO_FOLDED
    return {k: float(np.clip((r - RATIO_FOLDED) / span, 0.0, 1.0)) for k, r in finger_ratios(world).items()}


def geo_scores(world, class_names):
    """
    Retourne (probas alignées sur class_names, confiance 0..1, extension des doigts).
    La confiance est faible quand la main ne ressemble à aucun des 3 gestes
    (ex. seul l'index tendu, ou doigts à moitié pliés) : le CNN décide alors.
    """
    e = finger_extension(world)
    i, m, r, p = e["index"], e["majeur"], e["annulaire"], e["auriculaire"]
    raw = {
        "paper": i * m * r * p,
        "scissors": i * m * (1 - r) * (1 - p),
        "rock": (1 - i) * (1 - m) * (1 - r) * (1 - p),
    }
    total = sum(raw.values())
    probs = np.array([raw.get(c, 0.0) / (total + 1e-6) for c in class_names], dtype=np.float32)
    return probs, float(min(1.0, total)), e
